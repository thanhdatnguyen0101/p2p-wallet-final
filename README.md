# P2P Wallet Pro – Đồ án cuối kỳ (Kiến trúc Hướng Dịch Vụ – 504070)

> Hướng dẫn kiểm thử chi tiết: [HUONG_DAN_TEST.md](HUONG_DAN_TEST.md). Phần mở rộng (Contact Service, Hello API) tách riêng trong thư mục [mo_rong/](mo_rong/README.md).

Nhóm 9: Nguyễn Phan Nhân (52400143), Nguyễn Thành Đạt (52400007).

Hệ thống ví điện tử chuyển tiền P2P theo kiến trúc **microservices**. Đây là bản phát triển tiếp từ đồ án giữa kỳ (thư mục `p2p-wallet`). Mọi kỹ thuật mới đều lấy từ tài liệu môn học **CS504070 – FastAPI Tutorials** (https://fastapi-docs.duonghuuphuc.com).

![Kiến trúc](docs/diagrams/architecture.png)

## 1. Các service

| Service | Cổng (host) | Trách nhiệm | CSDL riêng |
| :--- | :---: | :--- | :--- |
| API Gateway | 8000 | Điểm vào duy nhất, định tuyến, sinh `X-Request-ID`, chặn `/api/internal/*`, `/health` tổng hợp, phục vụ giao diện | – |
| User Service (Auth) | 8001 | Đăng ký, cấp JWT RS256, băm mật khẩu Argon2, quên mật khẩu, quản trị người dùng | `data/user_service/` |
| Wallet Service | 8002 | Số dư ví, sổ cái kép DEBIT/CREDIT, giao dịch `BEGIN IMMEDIATE` | `data/wallet_service/` |
| Notification Service | 8003 | Sinh/xác thực OTP, gửi email qua nhà cung cấp, nhận webhook, WebSocket thông báo realtime | `data/notification_service/` |
| Transfer Service | 8004 | Điều phối chuyển tiền 2 bước, Idempotency-Key, khoá trạng thái, đối soát định kỳ | `data/transfer_service/` |
| MockMail | 9000 | Nhà cung cấp email bên thứ ba giả lập; hộp thư xem OTP tại `/inbox` | (bộ nhớ) |

## 2. Yêu cầu rubric ↔ giải pháp ↔ bài trong tài liệu

| Yêu cầu | Giải pháp trong dự án | Nguồn kiến thức |
| :--- | :--- | :--- |
| Phân rã microservices, giao tiếp với nhau | 5 service FastAPI + Gateway, gọi nhau bằng `httpx` có timeout, ánh xạ lỗi 503/502/400 | Unit 19 |
| Xác thực, phân quyền | JWT **RS256**: chỉ User Service giữ private key, các service khác tự xác thực bằng public key (không gọi Auth mỗi request). `OAuth2PasswordBearer`, `OAuth2PasswordRequestForm`, claim `role`, dependency `get_current_admin_user` trả 403 | Unit 18, Appendix C |
| Băm mật khẩu | `pwdlib[argon2]` – `PasswordHash.recommended()` | Unit 18 |
| Validation, error handling | Pydantic model, `Field`, `Path`, `Query`, `Header`, `EmailStr`, `response_model`; lỗi trả JSON thống nhất | Unit 2, 8–17 |
| OTP / email | OTP 6 số, băm SHA-256, hạn 5 phút, tối đa 5 lần sai (429). Gửi qua nhà cung cấp email bên thứ ba có `X-API-Key`, `Idempotency-Key`, ánh xạ lỗi 401→502, 429→503, 5xx→502, webhook `/webhooks/email-status` | Unit 20 |
| Tác vụ nền, sự kiện | `BackgroundTasks` gửi email, sự kiện `startup`/`shutdown` khởi tạo CSDL và vòng đối soát, **WebSocket** báo nhận tiền tức thì | Appendix B |
| Concurrency | Khoá trạng thái `PENDING → PROCESSING` nguyên tử, `BEGIN IMMEDIATE` khi ghi sổ, `UNIQUE(transaction_id, type)` trong ledger. Kiểm thử đồng thời bằng `asyncio.gather` | Unit 3 (+ SQLite từ giữa kỳ) |
| Idempotency | Header `Idempotency-Key` bắt buộc khi tạo giao dịch: gửi lại trả đúng kết quả cũ (`Idempotent-Replayed: true`), khác nội dung → 409, gửi đồng thời → chỉ 1 giao dịch | Unit 20 |
| Transaction consistency | Đăng ký có giao dịch bù trừ (xoá user nếu tạo ví lỗi); giao dịch kẹt `PROCESSING` được đối soát với sổ cái của Wallet | Unit 19 (xử lý lỗi) |
| API documentation | Swagger UI `/docs` ở mọi service, có nút Authorize | Unit 5, 18 |
| Containerize, triển khai | Dockerfile `python:3.13-slim` cho từng service, `docker-compose.yml`, biến môi trường, volume dữ liệu riêng | Unit 21 |
| Automated testing | 36 test `pytest` + `httpx` gọi hệ thống thật qua Gateway: E2E, validation, bảo mật, idempotency, concurrency | Unit 22 |
| Logging / tracing | `X-Request-ID` do Gateway sinh, truyền qua mọi service, in trong log; xem bằng `docker compose logs -f` | Unit 15, Unit 22 |
| Microservices Architecture Diagram | `docs/diagrams/architecture.png` | – |

**Phần không có bài riêng trong tài liệu:** Tài liệu không có bài về CSDL hay API Gateway. Nhóm giữ SQLite với `BEGIN IMMEDIATE` từ đồ án giữa kỳ. Gateway được tự xây bằng chính kỹ thuật `httpx` của Unit 19 và `asyncio.gather` của Unit 3.

## 3. Chạy bằng Docker Compose (Unit 21)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   |  source .venv/bin/activate  (macOS)
pip install -r requirements.txt
python scripts/generate_keys.py   # tạo keys/private_key.pem, keys/public_key.pem
python reset_db.py                # dữ liệu mẫu (tuỳ chọn)
docker compose up --build
```

Có thể tạo khoá bằng OpenSSL như Appendix C:

```bash
openssl genpkey -algorithm RSA -out keys/private_key.pem -pkeyopt rsa_keygen_bits:2048
openssl rsa -pubout -in keys/private_key.pem -out keys/public_key.pem
```

Nếu báo lỗi `port is already allocated`, cổng đó đang bị chương trình khác dùng (ví dụ `run_local.py` chưa tắt). Tắt chương trình đó, hoặc đổi cổng trong file `.env` (ví dụ `MAIL_PORT=9100`) rồi chạy lại. Khi chạy test, đặt biến môi trường tương ứng, ví dụ `MAIL_URL=http://localhost:9100`.

Lệnh hữu ích: `docker compose ps`, `docker compose logs -f`, `docker compose stop notification-service`, `docker compose down`.

## 4. Chạy không dùng Docker

```bash
pip install -r requirements.txt
python run_local.py      # tự tạo khoá + dữ liệu mẫu nếu chưa có, chạy 6 service
```

* Web: http://localhost:8000 – Admin: http://localhost:8000/admin
* Hộp thư OTP: http://localhost:9000/inbox
* Swagger: http://localhost:8000/docs, :8001/docs, :8002/docs, :8003/docs, :8004/docs, :9000/docs
* Tài khoản mẫu: `an`, `binh`, `chi` / `123456` – `admin` / `Admin@123`

## 5. Kiểm thử tự động (Unit 22)

Khởi động hệ thống (Docker hoặc `run_local.py`), sau đó chạy:

```bash
pytest -v
```

| File | Nội dung |
| :--- | :--- |
| `test_e2e_transfer.py` | Luồng chuyển tiền đầy đủ (OTP lấy từ hộp thư MockMail), biên nhận email cho người nhận, webhook DELIVERED, sai OTP 5 lần bị khoá, xác nhận 2 lần, quên mật khẩu |
| `test_validation.py` | Dữ liệu sai định dạng (422), trùng email (409), ví không tồn tại (404), không đủ số dư (400), thiếu Idempotency-Key |
| `test_security.py` | Thiếu token, token bị sửa chữ ký, dùng ví/giao dịch của người khác (403), user gọi API admin, API nội bộ bị Gateway ẩn và yêu cầu khoá |
| `test_idempotency.py` | Gửi lại cùng khoá, khoá dùng cho nội dung khác, 5 yêu cầu đồng thời cùng khoá |
| `test_concurrency.py` | **TH1:** 3 giao dịch 600.000đ từ ví 1.000.000đ xác nhận đồng thời → đúng 1 thành công, số dư không âm. **TH2:** bấm xác nhận 5 lần đồng thời → trừ tiền đúng 1 lần, sổ cái 2 bút toán. **TH3:** 5 người cùng chuyển cho 1 người → không mất cập nhật |

Kiểm thử lỗi một phần (thủ công, như Unit 22): `docker compose stop notification-service` → tạo giao dịch trả 503 và giao dịch tự chuyển `FAILED`, các chức năng khác vẫn chạy, `/health` báo `degraded`.

## 6. Kịch bản demo vấn đáp

1. `docker compose up --build`, mở `/health` của Gateway: 5 service `up`.
2. Mở 2 trình duyệt: đăng nhập `an` và `binh`. `an` chuyển 150.000đ cho ví #2, mở `http://localhost:9000/inbox` lấy OTP, xác nhận → `binh` nhận thông báo tức thì qua WebSocket.
3. Trang Admin: giao dịch mới sinh đúng 2 bút toán DEBIT/CREDIT.
4. Chạy `pytest -v` để chứng minh 2 tình huống concurrency và idempotency.
5. `docker compose logs -f` và tìm theo một `X-Request-ID` để thấy yêu cầu đi qua các service.
6. `docker compose stop notification-service` để demo chịu lỗi, rồi `docker compose start notification-service`.
7. Admin gọi `POST /api/admin/reconcile` để giải thích cơ chế đối soát giao dịch kẹt.

## 7. Cấu trúc thư mục

```text
p2p-wallet-final/
├── services/
│   ├── common/                config, db, security (JWT RS256), http_client, logging_utils, app
│   ├── gateway/               API Gateway + Dockerfile
│   ├── user_service/          Auth: auth.py (JWT, pwdlib), router, model, database
│   ├── wallet_service/
│   ├── transfer_service/
│   ├── notification_service/  OTP, email provider client, WebSocket
│   └── mail_provider/         MockMail (bên thứ ba giả lập)
├── database/                  schema SQL của từng service
├── frontend/                  index.html, admin.html, app.js, style.css
├── tests/                     pytest + httpx
├── scripts/generate_keys.py
├── docs/diagrams, docs/screenshots
├── mo_rong/                   phần mở rộng tách riêng: Contact Service, Hello API, test và hướng dẫn
├── docker-compose.yml
├── reset_db.py, run_local.py, requirements.txt, .env.example
```

## 8. Hạn chế còn lại

* JWT không thu hồi được trước khi hết hạn (120 phút). Đổi mật khẩu chưa vô hiệu hoá token cũ.
* WebSocket nằm ở Notification Service (cổng 8003), không đi qua Gateway.
* MockMail lưu thư trong bộ nhớ, khởi động lại là mất. SQLite chưa phù hợp để chạy nhiều bản sao (replica) cho mỗi service.
