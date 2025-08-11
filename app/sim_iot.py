import requests
import json
import time
import random

SPLUNK_HEC_URL = "https://splunk:8088/services/collector"
SPLUNK_HEC_TOKEN = "f7a7b712-296b-468b-8c7c-2890ed314c42"  # Thay bằng token của bạn

headers = {
    "Authorization": f"Splunk {SPLUNK_HEC_TOKEN}"
}

attacker_ips = ["192.168.1.101", "192.168.1.102"]

while True:
    event = {
        "device_id": "cam-001",
        "event_type": "login_attempt",
        "username": "admin",
        "success": False,
        "source_ip": random.choice(attacker_ips),
        "timestamp": time.time()
    }
    payload = {"event": event}
    
    for _ in range(10):
        try:
            r = requests.post(SPLUNK_HEC_URL, headers=headers, data=json.dumps(payload), verify=False, timeout=5)
            print(r.status_code, r.text)
            break
        except requests.exceptions.ConnectionError:
            print("HEC chưa sẵn sàng, thử lại...")
            time.sleep(5)


    
