#!/usr/bin/env python3
"""
MCP server for Claude Desktop that:
 - exposes MCP tools via FastMCP (STDIO transport)
 - runs a Flask HTTP endpoint to receive logs (saved in-memory)
 - talks to Splunk REST API / HEC via requests

Usage:
  python server.py

Env vars (examples):
  export SPLUNK_HEC_URL="http://splunk:8088/services/collector"
  export SPLUNK_HEC_TOKEN="..."
  export SPLUNK_API_URL="https://localhost:8089"
  export SPLUNK_USERNAME="admin"
  export SPLUNK_PASSWORD="ChangeMe123!"
  export SPLUNK_VERIFY="false"
  export FLASK_PORT=3000
"""

import os
import sys
import time
import threading
from typing import List, Dict, Any, Optional

import requests
from flask import Flask, request, jsonify

from mcp.server.fastmcp import FastMCP

# ----- Configuration (env-friendly) -----
SPLUNK_HEC_URL = os.environ.get("SPLUNK_HEC_URL", "http://localhost:8088/services/collector")
SPLUNK_HEC_TOKEN = os.environ.get("SPLUNK_HEC_TOKEN", "")
SPLUNK_API_URL = os.environ.get("SPLUNK_API_URL", "https://localhost:8089")
SPLUNK_USERNAME = os.environ.get("SPLUNK_USERNAME", "admin")
SPLUNK_PASSWORD = os.environ.get("SPLUNK_PASSWORD", "ChangeMe123!")
SPLUNK_VERIFY = os.environ.get("SPLUNK_VERIFY", "false").lower() in ("1", "true", "yes")
FLASK_PORT = int(os.environ.get("FLASK_PORT", "3000"))

LOG_BUFFER_CAP = int(os.environ.get("LOG_BUFFER_CAP", "200"))
log_buffer: List[Dict[str, Any]] = []

# ----- Flask app (receives HTTP posts from Splunk simulators) -----
app = Flask("splunk_receiver")


@app.route("/ingest", methods=["POST"])
def ingest():
    """
    Receive JSON logs (e.g., HEC-like payload {"event": {...}} or raw JSON).
    Stored in-memory into log_buffer (FIFO capped).
    """
    try:
        data = request.get_json(force=True)
    except Exception as e:
        return jsonify({"error": "invalid json", "detail": str(e)}), 400

    event = data.get("event") if isinstance(data, dict) and "event" in data else data
    entry = {"received_at": time.time(), "payload": event}
    log_buffer.append(entry)
    if len(log_buffer) > LOG_BUFFER_CAP:
        del log_buffer[0 : len(log_buffer) - LOG_BUFFER_CAP]
    return jsonify({"status": "ok", "stored": len(log_buffer)}), 200


def _run_flask_silent():
    """
    Start Flask but suppress its startup stdout lines to avoid polluting MCP STDOUT.
    Keep logging level minimal.
    """
    import logging
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    logging.getLogger("flask").setLevel(logging.ERROR)

    old_stdout = sys.stdout
    try:
        with open(os.devnull, "w") as devnull:
            sys.stdout = devnull
            app.run(host="0.0.0.0", port=FLASK_PORT, debug=False, use_reloader=False)
    finally:
        sys.stdout = old_stdout


# ----- MCP server (FastMCP) -----
mcp = FastMCP(name="splunk-mcp", description="MCP bridge to Splunk (HEC + REST)")

@mcp.tool()
def ping() -> Dict[str, str]:
    """Healthcheck ping."""
    return {"status": "ok", "version": "1.0"}

@mcp.tool()
def get_latest_logs(limit: Optional[int] = 10) -> Dict[str, Any]:
    """Return last `limit` logs received via /ingest."""
    try:
        lmt = int(limit) if limit is not None else 10
    except Exception:
        lmt = 10
    return {"count": len(log_buffer), "latest": list(log_buffer[-lmt:])}

@mcp.tool()
def send_event_to_hec(event: Dict[str, Any]) -> Dict[str, Any]:
    """
    Send an event (dict) to Splunk HEC.
    Returns Splunk response or error.
    """
    if not SPLUNK_HEC_TOKEN:
        return {"status": "error", "error": "SPLUNK_HEC_TOKEN not set"}

    headers = {"Authorization": f"Splunk {SPLUNK_HEC_TOKEN}", "Content-Type": "application/json"}
    payload = {"event": event}
    try:
        resp = requests.post(SPLUNK_HEC_URL, headers=headers, json=payload, verify=SPLUNK_VERIFY, timeout=15)
        try:
            body = resp.json()
        except Exception:
            body = resp.text
        return {"status_code": resp.status_code, "body": body}
    except Exception as e:
        return {"status": "error", "error": str(e)}
@mcp.tool()
def query_splunk(search: str, earliest: Optional[str] = None, latest: Optional[str] = None, max_results: int = 100) -> Dict[str, Any]:
    """
    Run a Splunk search via REST API, wait for completion, fetch results.
    """
    if not search:
        return {"status": "error", "error": "search must be provided"}

    search_str = search
    if not search_str.strip().lower().startswith("search "):
        search_str = f"search {search_str}"

    # Step 1: Create search job
    jobs_url = f"{SPLUNK_API_URL.rstrip('/')}/services/search/jobs"
    payload = {
        "search": search_str,
        "exec_mode": "normal",
        "output_mode": "json"
    }
    if earliest:
        payload["earliest_time"] = earliest
    if latest:
        payload["latest_time"] = latest

    try:
        resp = requests.post(jobs_url, auth=(SPLUNK_USERNAME, SPLUNK_PASSWORD),
                             data=payload, verify=SPLUNK_VERIFY, timeout=30)
        resp.raise_for_status()
        sid = resp.json().get("sid")
        if not sid:
            return {"status": "error", "error": f"No SID returned: {resp.text}"}
    except Exception as e:
        return {"status": "error", "error": f"Failed to create search job: {e}"}

    # Step 2: Wait for job to finish
    job_status_url = f"{SPLUNK_API_URL.rstrip('/')}/services/search/jobs/{sid}"
    timeout = time.time() + 60
    while time.time() < timeout:
        st = requests.get(job_status_url, auth=(SPLUNK_USERNAME, SPLUNK_PASSWORD),
                          params={"output_mode": "json"}, verify=SPLUNK_VERIFY, timeout=30)
        st.raise_for_status()
        try:
            content = st.json()
        except ValueError:
            return {"status": "error", "error": f"Invalid status response: {st.text}"}
        dispatch_state = content.get("entry", [{}])[0].get("content", {}).get("dispatchState")
        if dispatch_state == "DONE":
            break
        time.sleep(1)
    else:
        return {"status": "error", "error": "Search job timed out"}

    # Step 3: Fetch results
    results_url = f"{SPLUNK_API_URL.rstrip('/')}/services/search/jobs/{sid}/results"
    try:
        res = requests.get(results_url, auth=(SPLUNK_USERNAME, SPLUNK_PASSWORD),
                           params={"output_mode": "json", "count": str(max_results)},
                           verify=SPLUNK_VERIFY, timeout=30)
        res.raise_for_status()
        try:
            data = res.json()
        except ValueError:
            # Fallback: return raw text for debugging
            return {"status": "error", "error": "Non-JSON response", "raw": res.text}

        return {"status": "ok", "sid": sid, "results": data.get("results", [])}

    except Exception as e:
        return {"status": "error", "error": f"Error fetching results: {e}"}

@mcp.tool()
def export_splunk_search(search: str, earliest: Optional[str] = None, latest: Optional[str] = None, max_results: int = 100) -> Dict[str, Any]:
    """
    Run a Splunk search using the export endpoint (stream results without creating a job).
    """
    if not search:
        return {"status": "error", "error": "search must be provided"}

    search_str = search
    if not search_str.strip().lower().startswith("search "):
        search_str = f"search {search_str}"

    export_url = f"{SPLUNK_API_URL.rstrip('/')}/services/search/jobs/export"
    payload = {
        "search": search_str,
        "output_mode": "json",
        "count": str(max_results)
    }
    if earliest:
        payload["earliest_time"] = earliest
    if latest:
        payload["latest_time"] = latest

    try:
        resp = requests.post(export_url, auth=(SPLUNK_USERNAME, SPLUNK_PASSWORD),
                             data=payload, verify=SPLUNK_VERIFY, timeout=60, stream=True)
        resp.raise_for_status()

        results = []
        for line in resp.iter_lines():
            if not line:
                continue
            try:
                obj = json.loads(line)
                if "result" in obj:
                    results.append(obj["result"])
            except ValueError:
                # Nếu có dòng không phải JSON, bỏ qua hoặc log
                continue

        return {"status": "ok", "results": results}

    except Exception as e:
        return {"status": "error", "error": f"Export search failed: {e}"}

# ----- NEW: search_splunk_source tool -----
@mcp.tool()
def search_splunk_source(
    source: str = "http:iot-logs",
    earliest: str = "-24h@h",
    latest: str = "now",
    max_results: int = 100
) -> Dict[str, Any]:
    """
    Search Splunk logs by `source` (default: http:iot-logs).
    Equivalent to Splunk Web's query: source="http:iot-logs"
    Returns JSON results (or error).
    """
    if not source:
        return {"status": "error", "error": "source must be provided"}

    search_str = f'search source="{source}"'
    url = f"{SPLUNK_API_URL.rstrip('/')}/services/search/jobs"
    data = {
        "search": search_str,
        "exec_mode": "blocking",
        "output_mode": "json",
        "count": str(max_results),
        "earliest_time": earliest,
        "latest_time": latest
    }

    try:
        resp = requests.post(url, auth=(SPLUNK_USERNAME, SPLUNK_PASSWORD), data=data, verify=SPLUNK_VERIFY, timeout=120)
        resp.raise_for_status()
        try:
            return {"status": "ok", "result": resp.json()}
        except Exception:
            return {"status": "ok", "result": resp.text}
    except Exception as e:
        return {"status": "error", "error": str(e)}

# ----- Helper to run Flask in background -----
def start_flask_background():
    t = threading.Thread(target=_run_flask_silent, daemon=True)
    t.start()
    # give the server a moment to start
    time.sleep(0.5)

# ----- Entrypoint -----
def main():
    start_flask_background()
    # Run MCP server (stdio transport) - blocks and listens for JSON-RPC from Claude
    mcp.run()

if __name__ == "__main__":
    main()
