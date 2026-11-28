# HƯỚNG DẪN KIỂM THỬ – P2P WALLET PRO (CUỐI KỲ)

Tài liệu này hướng dẫn kiểm thử toàn bộ dự án cuối kỳ. **Toàn bộ hệ thống bắt buộc chạy bằng Docker Compose** (Unit 21). Không dùng `run_local.py` khi kiểm thử hoặc demo.

Máy thật chỉ dùng Python cho 3 việc: tạo khoá JWT, nạp dữ liệu mẫu vào thư mục `data/` (đã mount vào container), và chạy `pytest` gọi vào hệ thống Docker qua cổng đã publish (đúng cách làm của Unit 22).

Có 4 cách kiểm thử: sức khoẻ hệ thống, test tự động, test thủ công trên Swagger và giao diện, demo chịu lỗi. Cuối tài liệu có checklist cho buổi vấn đáp và bảng xử lý sự cố.

---

## 0. Chuẩn bị

| Thành phần | Yêu cầu |
| :--- | :--- |
| Docker | Docker Desktop đã cài và **đang chạy** (biểu tượng cá voi màu xanh). Kiểm tra: `docker version`, `docker compose version` |
| Python | 3.10 trở lên trên máy thật, chỉ để tạo khoá, nạp dữ liệu mẫu và chạy `pytest` |
| Thư viện cho test | `pip install -r requirements.txt` (cài một lần, nên dùng virtual environment) |
| Cổng trống | 8000–8004 và 9000. Phải tắt `run_local.py` hoặc mọi chương trình khác đang dùng các cổng này |

Các container và cổng publish ra máy thật (bên trong container đều chạy cổng 8000):

| Container (service trong compose) | Cổng máy thật | Swagger |
| :--- | :---: | :--- |
| `gateway` – API Gateway (web + API) | 8000 | http://localhost:8000/docs |
| `user-service` – Auth | 8001 | http://localhost:8001/docs |
| `wallet-service` | 8002 | http://localhost:8002/docs |
| `notification-service` | 8003 | http://localhost:8003/docs |
| `transfer-service` | 8004 | http://localhost:8004/docs |
| `mock-mail` – hộp thư OTP | 9000 | http://localhost:9000/inbox |

Tài khoản mẫu (sau khi chạy `python reset_db.py`): `an`, `binh`, `chi` / `123456` (ví #1, #2, #3), `admin` / `Admin@123`.

---

## 1. Khởi động hệ thống bằng Docker Compose

Mở PowerShell tại thư mục `p2p-wallet-final`:

```powershell
python scripts/generate_keys.py
python reset_db.py
docker compose up --build -d
```

| Lệnh | Ý nghĩa |
| :--- | :--- |
| `python scripts/generate_keys.py` | Tạo `keys/private_key.pem` (chỉ mount vào `user-service`) và `keys/public_key.pem` (mount vào các service còn lại). Chỉ cần chạy lần đầu |
| `python reset_db.py` | Tạo dữ liệu mẫu trong `data/<tên_service>/`, thư mục này được mount vào từng container (mỗi service một CSDL) |
| `docker compose up --build -d` | Build image từ Dockerfile của từng service rồi chạy nền 6 container |

**Kiểm tra container:**

```powershell
docker compose ps
```

Phải thấy đủ 6 container ở trạng thái `running`: `gateway`, `user-service`, `wallet-service`, `notification-service`, `transfer-service`, `mock-mail`.

**Kiểm tra sức khoẻ:** mở http://localhost:8000/health. Gateway gọi song song `/health` của các service bên trong mạng Docker (gọi nhau bằng tên service, ví dụ `http://wallet-service:8000`). Kết quả đúng:

```json
{"gateway": "ok", "overall": "ok", "services": [ ... 5 service đều "up" ... ]}
```

Nếu `overall` là `degraded`, xem service nào `down` rồi đọc mục 8.

**Nạp lại dữ liệu mẫu khi hệ thống đang chạy:**

```powershell
docker compose stop
python reset_db.py
docker compose start
```

**Sau khi sửa code** phải build lại image thì container mới nhận thay đổi:

```powershell
docker compose up --build -d
```

---

## 2. Chạy test tự động (pytest + httpx – Unit 22)

Test chạy trên máy thật và gọi vào hệ thống **đang chạy trong Docker** qua Gateway (cổng 8000), hộp thư MockMail (9000) và Wallet Service (8002, để kiểm tra API nội bộ bị chặn). Mỗi test tự đăng ký tài khoản mới nên không làm hỏng dữ liệu mẫu và chạy lại được nhiều lần.

Trước khi chạy, phải chắc `docker compose ps` đủ 6 container và `/health` là `ok`. Nếu không, `pytest` sẽ dừng ngay với thông báo chưa kết nối được Gateway.

```powershell
pytest -v
```

Kết quả mong đợi: **`36 passed`**.

Chạy riêng từng nhóm:

```powershell
pytest tests/test_concurrency.py -v
pytest tests/test_idempotency.py -v
pytest tests/test_security.py -v
pytest -k "full_transfer" -v
```

| File | Nội dung kiểm thử | Số test |
| :--- | :--- | :---: |
| `test_e2e_transfer.py` | `/health` đủ 5 service; chuyển tiền đầy đủ (OTP lấy từ MockMail), sổ cái DEBIT/CREDIT, email biên nhận cho người nhận; webhook cập nhật DELIVERED; sai OTP 4 lần còn lượt, lần 5 bị khoá (429); xác nhận lại bị chặn (409); quên mật khẩu | 6 |
| `test_validation.py` | Đăng ký sai định dạng (422); trùng email (409); số tiền 0, âm, 0.5, chữ, quá lớn (422); tự chuyển cho mình (422); thiếu Idempotency-Key (422); ví không tồn tại (404); không đủ số dư (400); OTP sai định dạng (422) | 15 |
| `test_security.py` | Sai mật khẩu (401); thiếu token (401); token bị sửa chữ ký (401); dùng ví người khác (403); xác nhận giao dịch người khác (403); tra ví người khác chỉ thấy tên; user gọi API admin (403); API nội bộ bị Gateway ẩn (404) và gọi thẳng thiếu khoá (403) | 9 |
| `test_idempotency.py` | Gửi lại cùng Idempotency-Key trả cùng giao dịch; cùng khoá khác nội dung (409); 5 request đồng thời cùng khoá chỉ tạo 1 giao dịch | 3 |
| `test_concurrency.py` | **TH1** chống chi vượt số dư; **TH2** bấm xác nhận nhiều lần cùng lúc; **TH3** nhiều người cùng chuyển cho 1 người | 3 |

**Nếu đã đổi cổng publish** trong `.env` (ví dụ `MAIL_PORT=9100`), khai báo trước khi chạy test:

```powershell
$env:MAIL_URL="http://localhost:9100"
$env:BASE_URL="http://localhost:8000"
$env:WALLET_URL="http://localhost:8002"
pytest -v
```

### Giải thích 2 tình huống concurrency (dùng khi vấn đáp)

| | TH1 – Chi vượt số dư | TH2 – Xác nhận trùng (double click) |
| :--- | :--- | :--- |
| Kịch bản | Ví có 1.000.000đ tạo 3 giao dịch 600.000đ, xác nhận cả 3 **cùng lúc** bằng `asyncio.gather` | 1 giao dịch 300.000đ, gửi 5 request xác nhận **cùng lúc** với cùng OTP |
| Kết quả đúng | Mã trả về `[200, 400, 400]`; số dư còn 400.000đ; 1 giao dịch SUCCESS, 2 FAILED | Mã trả về `[200, 409, 409, 409, 409]`; tiền chỉ bị trừ 1 lần; sổ cái đúng 2 bút toán |
| Cơ chế bảo vệ | Wallet Service ghi sổ trong `BEGIN IMMEDIATE`: kiểm tra số dư và trừ tiền là một thao tác nguyên tử | Transfer Service chuyển trạng thái `PENDING → PROCESSING` bằng một câu `UPDATE ... WHERE status='PENDING'`, chỉ 1 request thắng; thêm `UNIQUE(transaction_id, type)` ở sổ cái |

---

## 3. Test thủ công trên Swagger UI

### 3.1. Lấy token (Authorize)

1. Mở Swagger của container cần test, ví dụ http://localhost:8004/docs (`transfer-service`).
2. Bấm nút **Authorize** (góc phải).
3. Nhập `username` = `an`, `password` = `123456`, bỏ trống client_id/secret → **Authorize** → **Close**.
4. Từ giờ các API có biểu tượng ổ khoá sẽ tự gửi `Authorization: Bearer <token>`.

> Token do container `user-service` ký bằng private key. Các container khác chỉ được mount public key và tự kiểm tra chữ ký, nên Authorize ở Swagger nào cũng dùng được.

Có thể lấy token bằng PowerShell:

```powershell
$t = (Invoke-RestMethod -Method Post http://localhost:8000/api/auth/token -Body @{username="an";password="123456"}).access_token
```

### 3.2. Kịch bản chuyển tiền đầy đủ (Transfer Service – :8004/docs)

| Bước | Thao tác | Kết quả mong đợi |
| :---: | :--- | :--- |
| 1 | `POST /api/transfers`, header `Idempotency-Key` = một chuỗi bất kỳ (ví dụ `demo-0001`), body `{"sender_wallet_id": 1, "receiver_wallet_id": 2, "amount": 100000}` | `201`, `status: "PENDING"`, có `transaction_id`, **không** có OTP trong response |
| 2 | Execute lại y hệt bước 1 (cùng Idempotency-Key) | `201`, **cùng** `transaction_id`, header `idempotent-replayed: true` |
| 3 | Đổi `amount` thành 200000, giữ nguyên Idempotency-Key | `409` – khoá đã dùng cho yêu cầu khác |
| 4 | Mở http://localhost:9000/inbox, tìm email “Mã xác thực giao dịch #…” | Thấy mã OTP 6 số |
| 5 | `POST /api/transfers/{tx_id}/confirm`, body `{"code": "000000"}` | `400` – “Mã OTP không đúng, còn 4 lần thử” |
| 6 | Confirm với mã đúng | `200`, `status: "SUCCESS"`, `sender_balance_after` giảm 100.000 |
| 7 | Confirm lại lần nữa | `409` – giao dịch đã hoàn tất |
| 8 | `GET /api/transactions` | Giao dịch vừa làm có `status: SUCCESS` |

### 3.3. Kiểm tra phân quyền

| Thao tác | Kết quả mong đợi |
| :--- | :--- |
| Đăng nhập `binh`, `POST /api/transfers` với `sender_wallet_id: 1` (ví của an) | `403` |
| Đăng nhập `an`, `GET :8002/api/wallets/2` | Chỉ thấy `id` và `username`, không thấy số dư |
| Đăng nhập `an`, `GET :8002/api/admin/wallets` | `403` |
| Gọi `GET http://localhost:8000/api/internal/transactions/count?wallet_id=1` | `404` – Gateway ẩn API nội bộ |
| Ở `:8002/docs` gọi `POST /api/internal/transfer-execute` không có `x-api-key` | `403` |
| Gọi bất kỳ API có ổ khoá khi chưa Authorize | `401` |

### 3.4. Quên mật khẩu (User Service – :8001/docs)

1. `POST /api/auth/forgot-password` với `{"email": "chi@example.com"}` → `200`, response **không** chứa OTP.
2. Lấy mã trong http://localhost:9000/inbox (email “Mã khôi phục mật khẩu”).
3. `POST /api/auth/reset-password` với email, `otp_code`, `new_password` → `200`.
4. Đăng nhập bằng mật khẩu cũ → `401`; mật khẩu mới → `200`.

### 3.5. Quản trị (đăng nhập `admin`)

| API | Mục đích |
| :--- | :--- |
| `GET :8000/api/admin/users`, `/api/admin/wallets`, `/api/admin/transactions`, `/api/admin/ledger` | Xem toàn bộ dữ liệu qua Gateway |
| `GET :8000/api/admin/email-logs` | Nhật ký gửi email, trạng thái `SENT` → `DELIVERED` (cập nhật bởi webhook) |
| `POST :8000/api/admin/reconcile` | Chạy đối soát ngay (mặc định tự chạy mỗi 30 giây) |

---

## 4. Test qua giao diện web

1. Mở http://localhost:8000 trong trình duyệt thường, đăng nhập `binh`.
2. Mở cửa sổ ẩn danh, đăng nhập `an`.
3. Ở cửa sổ `an`: nhập ví nhận `2`, bấm **Kiểm tra** (hiện tên `binh`), nhập 150.000, tạo giao dịch.
4. Trong cửa sổ OTP, bấm link **Mở hộp thư MockMail**, lấy mã và nhập.
5. Kết quả: `an` thấy “Giao dịch thanh toán thành công”, số dư giảm. Cửa sổ `binh` **tự hiện thông báo** “Bạn vừa nhận 150.000 VND từ an” (WebSocket), số dư tăng mà không cần tải lại trang.
6. Mở http://localhost:8000/admin, đăng nhập `admin`: giao dịch mới có đúng 2 bút toán DEBIT/CREDIT trong sổ cái.

---

## 5. Test khả năng chịu lỗi trên Docker (Unit 22 – failure testing)

Mỗi kịch bản: dừng một container, thử chức năng, xem `/health`, rồi bật lại.

| Kịch bản | Lệnh | Kết quả mong đợi |
| :--- | :--- | :--- |
| Tắt Notification | `docker compose stop notification-service` | Tạo giao dịch trả `503`, giao dịch tự chuyển `FAILED` (lý do “Không tạo được OTP”), tiền không bị trừ. Đăng nhập, xem ví, xem lịch sử vẫn chạy. `/health` báo `notification-service: down`, `overall: degraded` |
| Tắt Wallet rồi đăng ký | `docker compose stop wallet-service`, sau đó `POST /api/auth/register` | `503` “Không tạo được ví nên đã huỷ tạo tài khoản”; tài khoản **không** còn trong CSDL (giao dịch bù trừ) |
| Tắt User Service | `docker compose stop user-service` | Đăng nhập lỗi `503`, nhưng người **đã có token** vẫn xem ví, chuyển tiền được vì các container khác tự xác thực JWT bằng public key |
| Tắt MockMail | `docker compose stop mock-mail` | Giao dịch vẫn tạo được; `GET /api/admin/email-logs` ghi `FAILED` với lý do “Email provider is unavailable” |
| Khôi phục | `docker compose start <tên-service>` | `/health` trở lại `ok` |

Kiểm tra trạng thái container trong lúc demo:

```powershell
docker compose ps
```

**Demo đối soát giao dịch kẹt** (mô phỏng `transfer-service` sập giữa chừng). Script sửa trực tiếp file CSDL trong `data/transfer_service/`, file này đang được mount vào container:

```powershell
python scripts/simulate_stuck_transaction.py 1
```

Sau đó admin gọi `POST http://localhost:8000/api/admin/reconcile` → `{"checked": 1, "resolved_success": 1, ...}`, vì giao dịch #1 đã có trong sổ cái của `wallet-service` nên được chuyển về `SUCCESS`. Nếu không gọi, vòng đối soát chạy nền trong container cũng tự xử lý sau tối đa 30 giây (xem `docker compose logs -f transfer-service`).

**Demo khởi động lại không mất dữ liệu:**

```powershell
docker compose restart
```

Đăng nhập lại: số dư và lịch sử giao dịch vẫn còn, vì CSDL nằm trong `data/` trên máy thật (bind mount), không nằm trong container. Riêng hộp thư MockMail lưu trong bộ nhớ nên sẽ trống sau khi khởi động lại.

---

## 6. Xem log và truy vết (X-Request-ID)

```powershell
docker compose logs -f
docker compose logs -f gateway transfer-service wallet-service
docker compose logs --tail 50 notification-service
```

Mỗi response đều có header `X-Request-ID`, ví dụ `X-Request-ID: 4f2a...`. Tìm mã này trong log sẽ thấy cùng một yêu cầu đi qua nhiều container:

```text
gateway-1               | INFO [api-gateway] [req=4f2a...] POST /api/transfers -> transfer-service 201 (35 ms)
transfer-service-1      | INFO [transfer-service] [req=4f2a...] Tạo GD #12: ví #1 -> ví #2, 100000 VND
notification-service-1  | INFO [notification-service] [req=4f2a...] Sinh OTP #20 (TRANSACTION)
```

Lọc theo mã trong PowerShell:

```powershell
docker compose logs | Select-String "4f2a"
```

---

## 7. Checklist khi vấn đáp

| # | Yêu cầu rubric | Cách chứng minh | ✓ |
| :---: | :--- | :--- | :---: |
| 1 | Sản phẩm chạy được trên Docker | `docker compose up --build -d`, `docker compose ps` đủ 6 container, `/health` = `ok` | ☐ |
| 2 | Microservices giao tiếp với nhau | Sơ đồ `docs/diagrams/architecture.png`, `docker compose logs` theo `X-Request-ID` | ☐ |
| 3 | Đăng nhập, phân quyền | Swagger Authorize, test 403/401 ở mục 3.3 | ☐ |
| 4 | OTP / email | Mục 3.2 bước 4–6, hộp thư MockMail | ☐ |
| 5 | Transaction / concurrency | `pytest tests/test_concurrency.py -v` + giải thích bảng ở mục 2 | ☐ |
| 6 | Idempotency | Mục 3.2 bước 2–3, `pytest tests/test_idempotency.py -v` | ☐ |
| 7 | API documentation | Swagger 6 trang `/docs` | ☐ |
| 8 | Automated testing | `pytest -v` → 36 passed | ☐ |
| 9 | Deployment Docker | Dockerfile từng service, `docker-compose.yml`, `docker compose restart` không mất dữ liệu | ☐ |
| 10 | Chịu lỗi | Mục 5: `docker compose stop` từng service | ☐ |

---

## 8. Xử lý sự cố

| Hiện tượng | Nguyên nhân | Cách xử lý |
| :--- | :--- | :--- |
| `docker compose` báo không kết nối được Docker daemon | Docker Desktop chưa chạy | Mở Docker Desktop, đợi trạng thái “Engine running” |
| `Bind for 0.0.0.0:9000 failed: port is already allocated` | Cổng đang bị chương trình khác dùng (thường là `run_local.py` chưa tắt hoặc container cũ) | `netstat -ano \| findstr :9000` để tìm tiến trình và tắt nó, hoặc đặt `MAIL_PORT=9100` trong `.env` rồi `docker compose up -d` |
| `/health` báo một service `down` | Container chưa chạy hoặc bị lỗi khi khởi động | `docker compose ps -a`, `docker compose logs <tên>`, rồi `docker compose up -d <tên>` |
| `user-service` thoát ngay khi khởi động | Chưa tạo khoá, nên Docker đã tự tạo **thư mục** `keys/public_key.pem` | `docker compose down`, xoá thư mục đó, chạy `python scripts/generate_keys.py`, rồi `docker compose up -d` |
| Sửa code nhưng hệ thống không thay đổi | Container vẫn dùng image cũ | `docker compose up --build -d` |
| Mọi API báo `401` sau khi tạo lại khoá | Token cũ ký bằng khoá cũ | Đăng nhập lại để lấy token mới |
| `pytest` dừng ngay với thông báo không kết nối được Gateway | Container chưa chạy hoặc `/health` chưa `ok` | `docker compose ps`, mở `/health` trước khi chạy test |
| Không thấy email OTP | `mock-mail` chưa chạy, hoặc vừa khởi động lại nên hộp thư trống | `docker compose ps mock-mail`, tạo giao dịch mới để có OTP mới |
| Dữ liệu lộn xộn sau khi test nhiều | Test tạo nhiều tài khoản `t_xxxx` | `docker compose stop`, `python reset_db.py`, `docker compose start` |

## 9. Dọn dẹp sau khi demo

```powershell
docker compose down
```

Lệnh này dừng và xoá 6 container cùng mạng nội bộ. Dữ liệu trong `data/` vẫn giữ lại. Muốn xoá cả image đã build: `docker compose down --rmi local`.
