# Hệ Thống Đặt Phòng Họp Nội Bộ

![Python](https://img.shields.io/badge/Python-3.11+-blue?logo=python) ![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green?logo=fastapi) ![Next.js](https://img.shields.io/badge/Next.js-14-black?logo=next.js) ![TypeScript](https://img.shields.io/badge/TypeScript-5-blue?logo=typescript) ![SQLite](https://img.shields.io/badge/SQLite-3-lightblue?logo=sqlite) ![Docker](https://img.shields.io/badge/Docker-Compose-blue?logo=docker)

## Giới thiệu

Hệ thống đặt phòng họp nội bộ dành cho doanh nghiệp, hỗ trợ:

- Xem lịch phòng họp theo ngày/tuần
- Đặt phòng, hủy phòng với xác thực JWT
- Phân quyền Admin / User thường
- Thông báo Microsoft Teams qua Incoming Webhook
- Tự động tạo link Teams meeting (qua Microsoft Graph API — tùy chọn)
- MCP Server để tích hợp với AI agent

**Tech stack:** FastAPI · SQLAlchemy · SQLite/PostgreSQL · Next.js 14 App Router · Tailwind CSS · Docker Compose

---

## Yêu cầu hệ thống

| Thành phần | Phiên bản tối thiểu |
|------------|---------------------|
| Python | 3.11+ |
| Node.js | 20+ |
| Docker & Docker Compose | 24+ (nếu dùng Docker) |

---

## Cài đặt và chạy local

### Cách 1: Dùng Docker Compose (khuyến nghị)

```bash
cp .env.example .env
# Chỉnh sửa .env nếu cần
docker-compose up --build
```

Truy cập: http://localhost:3000

### Cách 2: Chạy thủ công

#### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp ../.env.example .env  # chỉnh sửa nếu cần
python seed.py  # tạo data mẫu
uvicorn main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

#### Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local  # hoặc tạo .env.local
npm run dev
```

Truy cập: http://localhost:3000

---

## Tài khoản mặc định

| Email | Password | Vai trò |
|-------|----------|---------|
| admin@tcbs.com.vn | 123 | Admin |
| user@tcbs.com.vn | 123 | User thường |
| huett3@tcbs.com.vn | 123 | User thường |
| hangbtt2@tcbs.com.vn | 123 | User thường |

---

## Chạy tests

```bash
cd backend
pytest tests/ -v
```

---

## MCP Server

Hệ thống có **2 chế độ** cho MCP:

### Chế độ 1: stdio (local, dành cho test)
```bash
cd backend
python mcp_server.py
```

### Chế độ 2: HTTP + OAuth 2.0 (deploy lên server nội bộ) ✅ Khuyến nghị
```bash
# Chạy riêng (port 8002)
cd backend
MCP_PUBLIC_URL=https://mcp.company.internal uvicorn mcp_http_server:app --host 0.0.0.0 --port 8002

# Hoặc qua Docker Compose (đã có sẵn trong docker-compose.yml)
docker-compose up mcp
```

**Biến môi trường cần set:**
```env
MCP_PUBLIC_URL=https://mcp.company.internal   # URL public của MCP server
MCP_PORT=8002
```

**Các endpoint:**
| Endpoint | Mô tả |
|----------|-------|
| `POST /mcp` | MCP Streamable HTTP (main endpoint) |
| `GET /.well-known/oauth-authorization-server` | OAuth 2.0 Discovery |
| `GET /authorize` | Bắt đầu OAuth flow (redirect về login page) |
| `POST /token` | Đổi authorization code → access token |
| `POST /register` | Dynamic client registration |
| `GET/POST /oauth/login` | Login form cho người dùng |

**Kết nối từ Claude Desktop:**
```json
{
  "mcpServers": {
    "meeting-rooms": {
      "url": "https://mcp.company.internal/mcp",
      "type": "http"
    }
  }
}
```
Lần đầu kết nối, Claude Desktop sẽ mở trình duyệt → user đăng nhập bằng email/password công ty.

**OAuth flow chi tiết:**
1. Client (Claude Desktop) gọi `GET /.well-known/oauth-authorization-server` để discover endpoints
2. Client đăng ký tại `POST /register` (dynamic client registration — tự động)
3. Client redirect user đến `GET /authorize?code_challenge=...` → server redirect về `/oauth/login`
4. User nhập email + password → server tạo authorization code, redirect về callback của client
5. Client đổi code lấy JWT tại `POST /token` (PKCE S256 verification)
6. Client dùng Bearer JWT cho mọi request tới `POST /mcp`

Tools có sẵn:

| Tool | Mô tả |
|------|-------|
| `list_rooms` | Liệt kê phòng họp, filter theo location (HCM/QT/TDH), capacity, projector, camera |
| `check_availability` | Kiểm tra phòng trống theo khung giờ |
| `create_booking` | Đặt phòng |
| `list_my_bookings` | Xem danh sách đặt phòng của mình |

---

## Cách lấy Teams Webhook URL

1. Vào Microsoft Teams → chọn channel muốn nhận thông báo
2. Click "..." (More options) → "Connectors" hoặc dùng "Workflows"
3. Tìm "Incoming Webhook" → Add → Configure
4. Đặt tên, upload icon (tùy chọn) → Create
5. Copy URL vừa được tạo
6. Dán vào `TEAMS_WEBHOOK_URL` trong file `.env`
7. Restart backend

> **Lưu ý:** Microsoft đang chuyển sang dùng Power Automate Workflows thay cho Incoming Webhooks. Nếu Incoming Webhook không có sẵn, dùng Power Automate → chọn template **"Post to a channel when a webhook request is received"**.

---

## Cấu hình Microsoft Graph API (tự động tạo Teams meeting)

Tính năng này cho phép tự động tạo link Teams meeting khi đặt phòng.

1. Đăng nhập [Azure Portal](https://portal.azure.com)
2. Vào **App registrations** → **New registration**
   - Name: `Meeting Room Booking`
   - Account types: Single tenant
3. Vào **API permissions** → **Add a permission** → **Microsoft Graph** → **Application permissions**:
   - Thêm `OnlineMeetings.ReadWrite.All`
   - Click **Grant admin consent**
4. Vào **Certificates & secrets** → **New client secret** → Copy giá trị
5. Điền vào `.env`:

```env
ENABLE_AUTO_TEAMS_MEETING=true
AZURE_TENANT_ID=<Directory (tenant) ID>
AZURE_CLIENT_ID=<Application (client) ID>
AZURE_CLIENT_SECRET=<Secret value>
```

6. Restart backend

---

## Cấu trúc thư mục

```
meeting-room-booking/
├── backend/
│   ├── services/          # Business logic (share với MCP)
│   │   ├── booking_service.py
│   │   ├── teams_notify.py
│   │   └── teams_meeting.py
│   ├── routers/           # FastAPI route handlers
│   ├── templates/         # Jinja2 templates (Teams card)
│   ├── migrations/        # Alembic migrations
│   ├── tests/             # Pytest
│   ├── models.py          # SQLAlchemy models
│   ├── schemas.py         # Pydantic schemas
│   ├── auth.py            # JWT + AuthProvider
│   ├── main.py            # FastAPI app
│   ├── mcp_server.py      # MCP stdio server
│   └── seed.py            # Seed data
├── frontend/
│   └── src/
│       ├── app/           # Next.js App Router pages
│       ├── components/    # React components
│       ├── lib/           # API client, auth utils
│       └── types/         # TypeScript interfaces
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Nâng cấp lên PostgreSQL

Chỉ cần đổi `DATABASE_URL` trong `.env`:

```env
DATABASE_URL=postgresql://user:password@localhost:5432/meeting_rooms
```

Chạy lại migration:

```bash
cd backend
alembic upgrade head
```

---

## Troubleshooting

| Vấn đề | Cách xử lý |
|--------|------------|
| **Port 8000/3000 đã dùng** | Đổi port trong `docker-compose.yml` |
| **Teams notification không gửi được** | Kiểm tra `TEAMS_WEBHOOK_URL`, xem log backend |
| **Lỗi CORS** | Thêm URL frontend vào `CORS_ORIGINS` trong `.env` |
| **Database migration lỗi** | Xóa file `.db` và chạy lại `python seed.py` |
| **Container không start được** | Chạy `docker-compose logs` để xem chi tiết lỗi |
# meetingroom
