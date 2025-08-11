# MCP Splunk Integration for IoT Security Monitoring

## 📋 Tổng quan

Dự án này triển khai một hệ thống giám sát bảo mật IoT sử dụng Splunk Enterprise kết hợp với Model Context Protocol (MCP) để phân tích và phát hiện các hành vi bất thường từ thiết bị IoT. Hệ thống cho phép Claude Desktop tương tác trực tiếp với Splunk thông qua MCP server.


## 🎥 Thực nghiệm

[![Demo Video](https://img.shields.io/badge/Watch-Demo-blue)](src/Demo-mcp-splunk.mp4)


<video src="src/Demo-mcp-splunk.mp4" controls></video>

## 🏗️ Kiến trúc Hệ Thống

```mermaid
graph TB
    subgraph "Docker Environment"
        subgraph "Splunk Container"
            SPLUNK[Splunk Enterprise]
            HEC[HEC Endpoint :8088]
            REST[REST API :8089]
            WEB[Web UI :8000]
        end
        
        subgraph "IoT Simulator Container"
            SIM[sim_iot.py<br/>Python Script]
        end
    end
    
    subgraph "Host Machine"
        subgraph "MCP Server"
            MCP[MCP FastMCP Server<br/>server.py]
            FLASK[Flask HTTP Server<br/>:3000/ingest]
            BUFFER[In-Memory Log Buffer]
            
            subgraph "MCP Tools"
                T1[ping]
                T2[get_latest_logs]
                T3[send_event_to_hec]
                T4[query_splunk]
                T5[export_splunk_search]
                T6[search_splunk_source]
            end
        end
        
        CLAUDE[Claude Desktop<br/>AI Assistant]
    end
    
    SIM -->|"Failed Login Events<br/>via HTTPS"| HEC
    HEC -->|Store| SPLUNK
    
    CLAUDE <-->|"JSON-RPC<br/>STDIO Transport"| MCP
    MCP -->|"Send Events"| HEC
    MCP <-->|"Search/Query"| REST
    
    FLASK -->|Store| BUFFER
    T2 -->|Read| BUFFER
```

## 🚀 Các Thành Phần Chính

### 1. **Splunk Container**
- **Splunk Enterprise**: Nền tảng phân tích log và SIEM
- **Ports**:
  - `8000`: Web UI để truy cập giao diện Splunk
  - `8088`: HTTP Event Collector (HEC) nhận log từ IoT devices
  - `8089`: REST API cho các tương tác lập trình
- **Credentials**: 
  - Username: `admin`
  - Password: `ChangeMe123!`

### 2. **IoT Simulator** (`app/sim_iot.py`)
- Mô phỏng camera IoT bị tấn công brute-force
- Gửi các sự kiện đăng nhập thất bại liên tục
- Thông tin sự kiện:
  - Device ID: `cam-001`
  - Event type: `login_attempt`
  - Attacker IPs: `192.168.1.101`, `192.168.1.102`
  - Success: `False` (luôn thất bại - mô phỏng tấn công)

### 3. **MCP Server** (`mcp-server/server.py`)
Cung cấp bridge giữa Claude Desktop và Splunk với các công cụ:

#### MCP Tools:
- **`ping()`**: Kiểm tra trạng thái server
- **`get_latest_logs(limit)`**: Lấy N log gần nhất từ buffer
- **`send_event_to_hec(event)`**: Gửi event đến Splunk HEC
- **`query_splunk(search, earliest, latest, max_results)`**: Thực hiện Splunk search
- **`export_splunk_search(search, earliest, latest, max_results)`**: Export kết quả search
- **`search_splunk_source(source, earliest, latest, max_results)`**: Tìm kiếm theo source

#### Flask HTTP Server:
- Endpoint: `http://localhost:3000/ingest`
- Nhận và lưu log vào in-memory buffer (giới hạn 200 entries)

## 📦 Cài đặt

### Yêu Cầu Hệ Thống
- Docker & Docker Compose
- Python 3.11+
- Claude Desktop

### Bước 1: Clone repository
```bash
git clone <repository-url>
cd mcp-splunk
```

### Bước 2: Cài đặt dependencies
```bash
pip install -r requirements.txt
```

### Bước 3: Khởi động Splunk và IoT Simulator
```bash
docker-compose up -d
```

### Bước 4: Cấu hình Claude Desktop
Sao chép hoặc merge nội dung `mcp-server/claude_desktop_config.json` vào file cấu hình Claude Desktop của bạn.

### Bước 5: Khởi động MCP Server
```bash
python mcp-server/server.py
```

## 🔧 Cấu hình

### Biến Môi Trường (`.env`):
```bash
# File .env
SPLUNK_HEC_URL="http://localhost:8088/services/collector"
SPLUNK_HEC_TOKEN="your-token-here"
SPLUNK_API_URL="https://localhost:8089"
SPLUNK_USERNAME="admin"
SPLUNK_PASSWORD="ChangeMe123!"
SPLUNK_VERIFY="false"  # Chỉ tắt SSL verify cho development
FLASK_PORT=3000
LOG_BUFFER_CAP=200
```

## 🎯 Các Use Cases Chính

### 1. Phát hiện tấn công Brute-Force
- Simulator gửi liên tục các failed login attempts
- Splunk thu thập và lưu trữ các sự kiện
- Sử dụng MCP tools để query và phân tích pattern tấn công

### 2. Monitoring Real-time
- Claude Desktop có thể query Splunk real-time thông qua MCP
- Phân tích xu hướng và anomaly detection
- Tạo alert rules dựa trên pattern

### 3. Incident Response
- Tìm kiếm nhanh các sự kiện liên quan
- Export data cho forensics
- Tự động hóa response actions

## 📊 Ví Dụ Splunk Queries

### Tìm tất cả failed login attempts:
```splunk
source="http:iot-logs" success=false
```

### Thống kê theo IP attacker:
```splunk
source="http:iot-logs" | stats count by source_ip
```

### Timeline của các cuộc tấn công:
```splunk
source="http:iot-logs" | timechart count by source_ip
```

## 🔒 Khuyến Nghị Bảo Mật

### 1. **Bảo Mật Credentials**
- **KHÔNG BAO GIỜ** commit file `.env` lên repository
- Sử dụng secrets management tools (HashiCorp Vault, AWS Secrets Manager)
- Thay đổi mật khẩu mặc định của Splunk ngay sau khi cài đặt
- Sử dụng strong passwords (tối thiểu 12 ký tự, bao gồm chữ hoa, chữ thường, số và ký tự đặc biệt)

### 2. **Network Security**
- Chỉ expose các ports cần thiết
- Sử dụng firewall rules để giới hạn truy cập
- Enable SSL/TLS cho tất cả các kết nối trong production:
  ```bash
  SPLUNK_VERIFY="true"  # Enable SSL verification in production
  ```
- Sử dụng VPN hoặc private network cho internal communications

### 3. **Các Thực hành Tốt nhất về Bảo mật Splunk**
- Bật ghi nhật ký kiểm tra trong Splunk
- Cấu hình kiểm soát truy cập dựa trên vai trò (RBAC)
- Định kỳ xem xét và luân chuyển mã thông báo HEC
- Giám sát các hoạt động tìm kiếm đáng ngờ
- Thiết lập cảnh báo cho các nỗ lực truy cập trái phép

### 4. **Bảo mật Container**
- Sử dụng ảnh Splunk chính thức
- Định kỳ cập nhật ảnh Docker với các bản vá bảo mật
- Chạy container với người dùng không phải root khi có thể
- Giới hạn tài nguyên container (CPU, bộ nhớ)
- Quét ảnh để tìm lỗ hổng:
```bash
docker scan splunk/splunk:latest
```

### 5. **Bảo vệ Dữ liệu**
- Mã hóa dữ liệu nhạy cảm khi lưu trữ và truyền tải
- Triển khai các chính sách lưu giữ dữ liệu
- Sao lưu dữ liệu Splunk thường xuyên
- Che giấu thông tin nhạy cảm trong nhật ký (PII, mật khẩu)

### 6. **Giám sát & Cảnh báo**
- Thiết lập cảnh báo cho các cuộc tấn công brute-force:
```splunk
source="http:iot-logs" success=false
| số liệu thống kê theo source_ip
| where count > 10
```
- Giám sát các mẫu đăng nhập bất thường
- Theo dõi hoạt động của người dùng có đặc quyền
- Cảnh báo về thay đổi cấu hình

### 7. **Phát triển so với Sản xuất**
- **Môi trường Phát triển:**
- Có thể tắt xác minh SSL cho thử nghiệm
- Sử dụng chứng chỉ tự ký
- Chỉ mạng cục bộ

- **Môi trường Sản xuất:**
- LUÔN bật xác minh SSL/TLS
- Sử dụng chứng chỉ SSL hợp lệ
- Triển khai phân đoạn mạng
- Kích hoạt tất cả các tính năng bảo mật

### 8. **Kế hoạch Ứng phó Sự cố**
- Ghi lại các quy trình ứng phó
- Diễn tập bảo mật thường xuyên
- Duy trì nhật ký sự cố
- Chuẩn bị sẵn các quy trình khôi phục

## 🛠️ Khắc phục sự cố

### Splunk không khởi động:
- Kiểm tra Docker logs: `docker logs splunk`
- Đảm bảo đủ RAM (tối thiểu 4GB)
- Khả năng tương thích nền tảng: Thêm `platform: linux/amd64` nếu sử dụng Apple Silicon

### MCP Server không kết thúc nối:
- Xác minh thông tin đăng nhập Splunk
- Kiểm tra kết nối mạng
- Đảm bảo các cổng không bị chặn bởi tường lửa

### IoT Simulator không gửi được nhật ký:
- Chờ Splunk khởi động hoàn toàn (có thể mất 1-2 phút)
- Kiểm tra cấu hình token HEC
- Xác minh khả năng truy cập điểm cuối HEC


## 📝 License

MIT License - See LICENSE file for details


## 📚 Tài Liệu Tham Khảo

### Official Documentation
- [Splunk Enterprise Documentation](https://docs.splunk.com)
- [Splunk Security Essentials](https://docs.splunk.com/Documentation/ES/latest)
- [MCP Protocol Specification](https://modelcontextprotocol.io)
- [Claude Desktop Integration Guide](https://claude.ai/docs)

### API References
- [Splunk REST API Reference](https://docs.splunk.com/Documentation/Splunk/latest/RESTREF/RESTprolog)
- [Splunk Search Reference](https://docs.splunk.com/Documentation/Splunk/latest/SearchReference)
- [HTTP Event Collector (HEC) Documentation](https://docs.splunk.com/Documentation/Splunk/latest/Data/UsetheHTTPEventCollector)

### Security Resources
- [OWASP IoT Security Project](https://owasp.org/www-project-internet-of-things/)
- [NIST Cybersecurity Framework](https://www.nist.gov/cyberframework)
- [Splunk Security Best Practices](https://docs.splunk.com/Documentation/Splunk/latest/Security/Securitybestpractices)


![warning](https://img.shields.io/badge/⚠️%20WARNING-For%20Research%20Only-orange)

> ⚠️ **CẢNH BÁO**  
> Dự án này **chỉ dành cho mục đích nghiên cứu và học tập**.  
> Tuyệt đối **không sử dụng** cho bất kỳ hoạt động trái pháp luật hoặc tấn công hệ thống mà bạn không được phép.  
> Tác giả **không chịu trách nhiệm** cho mọi hành vi vi phạm pháp luật gây ra bởi việc sử dụng mã nguồn này.
