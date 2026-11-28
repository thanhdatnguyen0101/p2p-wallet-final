# PHẦN MỞ RỘNG – CONTACT SERVICE VÀ HELLO API

Thư mục này tách riêng khỏi hệ thống chính. Hệ thống P2P Wallet Transfer (6 container, 36 kiểm thử) chạy và kiểm thử bình thường mà không cần thư mục này. Nội dung ở đây dùng để luyện và trả lời khi được yêu cầu viết thêm service sau buổi demo.

```text
mo_rong/
├── README.md                     hướng dẫn này
├── docker-compose.mo-rong.yml    gắn Contact Service vào stack Docker đang có
├── hello_api/main.py             Phần A – FastAPI độc lập hiện trên Swagger
├── contact_service/              Phần B – service mở rộng dùng chung JWT, gọi Wallet/User Service
├── tests/test_contacts.py        3 kiểm thử cho Contact Service
└── screenshots/                  ảnh Swagger của hai ví dụ
```

## Chạy nhanh

Mọi lệnh đứng ở thư mục gốc `p2p-wallet-final`.

**Hello API** (không cần Docker):

```powershell
uvicorn mo_rong.hello_api.main:app --reload --port 8100
```

Mở http://localhost:8100/docs.

**Contact Service** chạy cùng hệ thống chính trong Docker:

```powershell
docker compose -f docker-compose.yml -f mo_rong/docker-compose.mo-rong.yml up --build -d
docker compose -f docker-compose.yml -f mo_rong/docker-compose.mo-rong.yml ps
```

Phải thấy 7 container, thêm `contact-service`. Mở http://localhost:8005/docs, bấm **Authorize** (`an` / `123456`), gọi `POST /api/contacts` với `{"wallet_id": 2, "nickname": "Bình"}` → `201`.

Kiểm thử:

```powershell
pytest mo_rong/tests -v
```

Kết quả mong đợi: `3 passed`. Lệnh `pytest -v` của hệ thống chính chỉ chạy thư mục `tests/` (cấu hình trong `pytest.ini`), nên không bị ảnh hưởng.

Tắt toàn bộ, kể cả Contact Service:

```powershell
docker compose -f docker-compose.yml -f mo_rong/docker-compose.mo-rong.yml down
```

> Nếu chỉ chạy `docker compose up` như bình thường thì Contact Service không được khởi động.

---

# HƯỚNG DẪN TỰ VIẾT SERVICE FASTAPI MỞ RỘNG

Thầy có thể yêu cầu viết thêm một service ngay khi vấn đáp, ví dụ "viết một API FastAPI và cho nó hiện trên Swagger UI". Tài liệu này chia làm 2 phần:

* **Phần A – Viết nhanh một FastAPI độc lập hiện trên Swagger** (khoảng 10–15 phút). Mã mẫu: `mo_rong/hello_api/main.py`.
* **Phần B – Viết service mở rộng gắn vào hệ thống P2P Wallet Transfer** (dùng JWT, gọi service khác, có CSDL riêng, chạy trong Docker, có test). Mã mẫu: `mo_rong/contact_service/`.

Mọi kiến thức đều lấy từ tài liệu môn học https://fastapi-docs.duonghuuphuc.com. Tên bài được ghi trong ngoặc ở từng bước.

---

## PHẦN A – VIẾT NHANH MỘT FASTAPI HIỆN TRÊN SWAGGER

### A1. Tạo môi trường và cài đặt (Unit 4, Appendix D)

```powershell
mkdir hello_api
cd hello_api
python -m venv .venv
.venv\Scripts\activate
pip install fastapi uvicorn
```

### A2. Hello World (Unit 5)

Tạo file `main.py`:

```python
from fastapi import FastAPI

app = FastAPI(title="Hello API")


@app.get("/")
def hello():
    return {"message": "Hello World!"}
```

Chạy:

```powershell
uvicorn main:app --reload --port 8100
```

Mở **http://localhost:8100/docs**. Swagger UI hiện endpoint `GET /`; bấm **Try it out → Execute** để gọi thử. Trang http://localhost:8100/redoc là dạng tài liệu ReDoc.

> **Vì sao tự hiện trên Swagger?** FastAPI đọc các decorator (`@app.get`, `@app.post`…), type hint và Pydantic model để sinh ra file đặc tả OpenAPI tại `/openapi.json`. Swagger UI ở `/docs` chỉ hiển thị file đó, nên không phải viết tài liệu riêng.

### A3. Mở rộng từng bước

Bảng dưới là thứ tự nên viết khi bị yêu cầu mở rộng. Mỗi bước thêm vài dòng, lưu file là Swagger tự cập nhật (nhờ `--reload`).

| Bước | Thêm gì | Ví dụ trong `mo_rong/hello_api/main.py` | Bài |
| :---: | :--- | :--- | :--- |
| 1 | Path parameter | `@app.get("/hello/{name}")` | Unit 6 |
| 2 | Query parameter | `lang: str = Query("vi", pattern="^(vi\|en)$")` | Unit 7, 9 |
| 3 | Validation cho path | `product_id: int = Path(..., gt=0)` | Unit 10 |
| 4 | Request body bằng Pydantic | `class ProductIn(BaseModel)` + `def create_product(product: ProductIn)` | Unit 2, 8 |
| 5 | Ràng buộc từng trường | `price: int = Field(..., gt=0)` | Unit 2 |
| 6 | Enum, list, model lồng nhau | `category: Category`, `tags: List[Tag]` | Unit 12, 13 |
| 7 | Nhiều loại tham số cùng lúc | `PUT /products/{product_id}` nhận path + body | Unit 11 |
| 8 | Đọc header | `user_agent: Optional[str] = Header(None)` | Unit 15 |
| 9 | Định dạng dữ liệu trả về | `response_model=ProductOut`, `List[ProductOut]` | Unit 16, 17 |
| 10 | Mã trạng thái, báo lỗi | `status_code=201`, `raise HTTPException(status_code=404, ...)` | Unit 5–17 |
| 11 | Nhóm endpoint trên Swagger | `tags=["Products"]` | – |

Chạy bản đầy đủ có sẵn trong dự án (đứng ở thư mục gốc `p2p-wallet-final`):

```powershell
uvicorn mo_rong.hello_api.main:app --reload --port 8100
```

Ảnh Swagger: `mo_rong/screenshots/11_swagger_hello_api.png`.

### A4. Mẫu CRUD tối thiểu để viết lại từ trí nhớ

```python
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Path, Query, status
from pydantic import BaseModel, Field

app = FastAPI(title="Book API")


class BookIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=100)
    author: str = Field(..., min_length=1)
    price: int = Field(..., gt=0)


class BookOut(BookIn):
    id: int


books: Dict[int, dict] = {}


@app.get("/books", response_model=List[BookOut], tags=["Books"])
def list_books(author: Optional[str] = None, limit: int = Query(10, ge=1, le=100)):
    items = [b for b in books.values() if author is None or b["author"] == author]
    return items[:limit]


@app.get("/books/{book_id}", response_model=BookOut, tags=["Books"])
def get_book(book_id: int = Path(..., gt=0)):
    if book_id not in books:
        raise HTTPException(status_code=404, detail="Book not found")
    return books[book_id]


@app.post("/books", response_model=BookOut, status_code=status.HTTP_201_CREATED, tags=["Books"])
def create_book(book: BookIn):
    book_id = max(books, default=0) + 1
    books[book_id] = {"id": book_id, **book.model_dump()}
    return books[book_id]


@app.put("/books/{book_id}", response_model=BookOut, tags=["Books"])
def update_book(book: BookIn, book_id: int = Path(..., gt=0)):
    if book_id not in books:
        raise HTTPException(status_code=404, detail="Book not found")
    books[book_id] = {"id": book_id, **book.model_dump()}
    return books[book_id]


@app.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["Books"])
def delete_book(book_id: int = Path(..., gt=0)):
    if books.pop(book_id, None) is None:
        raise HTTPException(status_code=404, detail="Book not found")
```

### A5. Những điểm thầy hay hỏi

| Câu hỏi | Trả lời ngắn |
| :--- | :--- |
| Gửi sai kiểu dữ liệu thì sao? | Pydantic tự kiểm tra, FastAPI trả `422` kèm vị trí trường lỗi, hàm xử lý không được gọi |
| `response_model` để làm gì? | Lọc và kiểm tra dữ liệu trả về; ví dụ không bao giờ trả `hashed_password` ra ngoài |
| Khác nhau giữa path và query parameter? | Path nằm trong đường dẫn, dùng để xác định tài nguyên (`/books/3`); query sau dấu `?`, dùng để lọc, phân trang (`?limit=5`) |
| `def` và `async def` khác gì? | `async def` chạy trên event loop, hợp với việc chờ I/O như gọi service khác; `def` được FastAPI đưa vào threadpool (Unit 3) |
| Vì sao trả `201` khi tạo mới, `204` khi xoá? | Đúng ngữ nghĩa HTTP: 201 Created, 204 No Content |

**Lỗi hay gặp:** quên `--reload` nên sửa code không thấy thay đổi; chạy `uvicorn main:app` sai thư mục (lỗi `Could not import module "main"`); trùng cổng (đổi `--port`); thiếu `from pydantic import BaseModel`.

---

## PHẦN B – VIẾT SERVICE MỞ RỘNG GẮN VÀO HỆ THỐNG

Ví dụ đã làm sẵn: **Contact Service** – danh bạ người nhận. Người dùng lưu các ví hay chuyển tiền kèm biệt danh.

| Đặc điểm | Cách làm |
| :--- | :--- |
| CSDL riêng | `data/contact_service/contact_service.db` (Database per Service) |
| Xác thực | Dùng lại `get_current_user`: tự kiểm tra JWT bằng public key, không cần gọi User Service (Unit 18, Appendix C) |
| Gọi service khác | Kiểm tra ví có tồn tại qua Wallet Service; lấy tên chủ ví qua User Service, gọi song song bằng `asyncio.gather` (Unit 19, Unit 3) |
| Truy cập | Gọi thẳng `http://localhost:8005/api/contacts`; muốn đi qua Gateway xem mục B8 |
| Docker | Có Dockerfile riêng, khai báo trong `mo_rong/docker-compose.mo-rong.yml` (Unit 21) |
| Test | `mo_rong/tests/test_contacts.py` (Unit 22) |

### B1. Cấu trúc thư mục

```text
mo_rong/contact_service/
├── __init__.py            file rỗng
├── __main__.py            chạy bằng python -m mo_rong.contact_service
├── main.py                tạo app
├── router.py              các endpoint
├── model.py               Pydantic model
├── database.py            truy cập CSDL
├── contact_service.sql    schema CSDL
├── requirements.txt
└── Dockerfile
```

Cách nhanh nhất: copy thư mục `mo_rong/contact_service` thành tên mới (ví dụ `voucher_service`), đổi tên bên trong rồi sửa logic.

### B2. Schema CSDL – `contact_service.sql`

```sql
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id INTEGER NOT NULL,
    wallet_id INTEGER NOT NULL,
    nickname TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (owner_user_id, wallet_id)
);
```

`owner_user_id` và `wallet_id` chỉ là ID tham chiếu sang service khác, **không** dùng khoá ngoại xuyên CSDL.

### B3. Pydantic model – `model.py` (Unit 2, 8, 16)

```python
class ContactCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    wallet_id: int = Field(..., gt=0, examples=[2])
    nickname: str = Field(..., min_length=1, max_length=50)


class Contact(BaseModel):
    id: int
    wallet_id: int
    nickname: str
    wallet_owner: Optional[str] = None
    created_at: str
```

### B4. Truy cập dữ liệu – `database.py`

```python
db = Database("contact_service.db", os.path.join(os.path.dirname(os.path.abspath(__file__)), "contact_service.sql"))


def insert_contact(owner_id: int, wallet_id: int, nickname: str) -> dict:
    try:
        with db.write() as conn:
            cur = conn.execute(
                "INSERT INTO contacts (owner_user_id, wallet_id, nickname, created_at) VALUES (?, ?, ?, ?)",
                (owner_id, wallet_id, nickname, now_text()),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Ví này đã có trong danh bạ của bạn")
    return get_contact(owner_id, cur.lastrowid)
```

`Database` (trong `services/common/db.py`) tự tạo file CSDL theo tên service. Service trong hệ thống chính đọc schema ở thư mục `database/`; vì phần mở rộng để file `.sql` ngay trong thư mục của nó nên truyền đường dẫn tuyệt đối. `db.write()` mở giao dịch `BEGIN IMMEDIATE`.

### B5. Endpoint – `router.py`

```python
router = APIRouter()


async def lookup_wallet(wallet_id: int) -> dict:
    status_code, data = await call_service("GET", f"{WALLET_SERVICE_URL}/api/wallets/{wallet_id}", internal=True)
    if status_code == 404:
        raise HTTPException(status_code=404, detail=f"Ví #{wallet_id} không tồn tại")
    if status_code != 200:
        raise HTTPException(status_code=503, detail="Wallet Service hiện không khả dụng")
    return data


@router.get("/health", tags=["Health"])
async def health():
    return {"service": "contact-service", "status": "ok"}


@router.post("/api/contacts", response_model=Contact, status_code=201, tags=["Danh bạ"])
async def add_contact(payload: ContactCreate, user: CurrentUser = Depends(get_current_user)):
    wallet = await lookup_wallet(payload.wallet_id)
    if wallet["user_id"] == user.id:
        raise HTTPException(status_code=400, detail="Không thể thêm ví của chính mình vào danh bạ")
    return await run_in_threadpool(repo.insert_contact, user.id, payload.wallet_id, payload.nickname)
```

Ba thành phần dùng lại từ `services/common` (import tuyệt đối `from services.common...` vì service nằm ngoài thư mục `services/`):

| Thành phần | Tác dụng |
| :--- | :--- |
| `Depends(get_current_user)` | Bắt buộc có Bearer token, giải mã JWT bằng public key, trả về `user.id`, `user.username`, `user.role`. Thiếu hoặc sai token → 401. Nút **Authorize** tự xuất hiện trên Swagger |
| `Depends(get_current_admin_user)` | Như trên nhưng chỉ cho `role = admin`, còn lại 403 |
| `call_service(..., internal=True)` | Gọi service khác bằng `httpx` kèm `X-API-Key` và `X-Request-ID`, tự trả 503 khi service đích không phản hồi |

### B6. Tạo app – `main.py`

```python
from services.common.app import create_app
from services.common.logging_utils import setup_logging
from .database import db
from .router import router

logger = setup_logging("contact-service")

app = create_app(
    title="Contact Service (mở rộng)",
    description="Danh bạ người nhận.",
    logger=logger,
    routers=[router],
    on_startup=db.ensure_schema,
)
```

`create_app` đã có sẵn CORS, xử lý lỗi thống nhất, log kèm `X-Request-ID` và sự kiện startup tạo bảng (Appendix B).

`__main__.py` chỉ cần copy từ service khác và đổi cổng mặc định (ở đây `8005`).

### B7. Chạy cùng hệ thống bằng Docker

Không sửa `docker-compose.yml` của hệ thống chính. Service mới được khai báo trong file compose riêng `mo_rong/docker-compose.mo-rong.yml`, Docker Compose gộp hai file khi chạy bằng nhiều cờ `-f`. Đường dẫn trong file thứ hai tính từ thư mục của file thứ nhất (thư mục gốc dự án).

```yaml
services:

  contact-service:
    build:
      context: .
      dockerfile: mo_rong/contact_service/Dockerfile
    ports:
      - "${CONTACT_PORT:-8005}:8000"
    environment:
      APP_ENV: docker
      DATA_DIR: /app/data
      KEYS_DIR: /app/keys
      INTERNAL_API_KEY: ${INTERNAL_API_KEY:-dev-internal-key-change-me}
      USER_SERVICE_URL: http://user-service:8000
      WALLET_SERVICE_URL: http://wallet-service:8000
      PUBLIC_GATEWAY_URL: http://localhost:${GATEWAY_PORT:-8000}
    volumes:
      - ./data/contact_service:/app/data/contact_service
      - ./keys/public_key.pem:/app/keys/public_key.pem:ro
    depends_on:
      - wallet-service
      - user-service
```

Dockerfile (Unit 21):

```dockerfile
FROM python:3.13-slim
WORKDIR /app
COPY mo_rong/contact_service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/__init__.py services/__init__.py
COPY services/common services/common
COPY mo_rong/__init__.py mo_rong/__init__.py
COPY mo_rong/contact_service mo_rong/contact_service
CMD ["uvicorn", "mo_rong.contact_service.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

Chạy và kiểm tra:

```powershell
docker compose -f docker-compose.yml -f mo_rong/docker-compose.mo-rong.yml up --build -d
```

1. http://localhost:8005/health trả `{"service": "contact-service", "status": "ok"}`.
2. http://localhost:8005/docs → **Authorize** (`an` / `123456`) → `POST /api/contacts` với `{"wallet_id": 2, "nickname": "Bình"}` → `201`, có `wallet_owner: "binh"`.
3. `POST` lại cùng `wallet_id` → `409`; `wallet_id: 1` (ví của chính `an`) → `400`; `wallet_id: 999` → `404`.
4. `PUT /api/contacts/{id}` đổi biệt danh → `200`; `DELETE` → `204`.
5. `pytest mo_rong/tests -v` → `3 passed`.

Ảnh Swagger: `mo_rong/screenshots/12_swagger_contact_service.png`.

Chạy không dùng Docker: bật hệ thống chính bằng `python run_local.py`, mở thêm một cửa sổ terminal và chạy `python -m mo_rong.contact_service` (cổng 8005).

### B8. Đưa service qua API Gateway (khi được yêu cầu)

Mặc định Contact Service được gọi thẳng ở cổng 8005. Nếu thầy yêu cầu đi qua Gateway, sửa 3 chỗ trong hệ thống chính:

| # | File | Thêm |
| :---: | :--- | :--- |
| 1 | `services/common/config.py` | `CONTACT_SERVICE_URL = os.getenv("CONTACT_SERVICE_URL", "http://127.0.0.1:8005")` |
| 2 | `services/gateway/main.py` | Import `CONTACT_SERVICE_URL`; trong `SERVICES`: `"contact-service": CONTACT_SERVICE_URL`; trong `ROUTES`: `("/api/contacts", "contact-service")` |
| 3 | `mo_rong/docker-compose.mo-rong.yml` | Thêm khối cho gateway để truyền biến môi trường (bên dưới) |

```yaml
  gateway:
    environment:
      CONTACT_SERVICE_URL: http://contact-service:8000
    depends_on:
      - contact-service
```

Build lại bằng lệnh ở B7, sau đó `GET http://localhost:8000/api/contacts` hoạt động và http://localhost:8000/health có thêm `contact-service: up`. Khi đó kiểm thử `/health` của hệ thống chính (`test_gateway_health_reports_all_services`) sẽ thấy thêm một service, cần bổ sung `"contact-service"` vào tập tên mong đợi.

### B9. Viết test cho service mới (Unit 22)

```python
def test_contact_rules(alice, bob):
    assert add(alice, alice["wallet_id"], "Tôi").status_code == 400
    assert add(alice, 99_999_999, "Không có").status_code == 404
    assert add(alice, bob["wallet_id"], "").status_code == 422
    assert add(alice, bob["wallet_id"], "Bob").status_code == 201
    assert add(alice, bob["wallet_id"], "Bob lần 2").status_code == 409
```

Fixture `alice`, `bob` định nghĩa ngay trong `mo_rong/tests/test_contacts.py`: mỗi fixture đăng ký một tài khoản mới qua Gateway (có sẵn ví 1.000.000đ) và lấy token. Hàm `add` gọi thẳng Contact Service tại `CONTACT_URL` (mặc định `http://localhost:8005`).

---

## PHẦN C – GỢI Ý NẾU THẦY GIAO ĐỀ MỞ RỘNG KHÁC

Cách làm giống Phần B, chỉ đổi bảng dữ liệu và endpoint:

| Đề | Bảng chính | Endpoint gợi ý | Gọi service nào |
| :--- | :--- | :--- | :--- |
| **Voucher / khuyến mãi** | `vouchers(code, discount, max_uses, used, expires_at)` | Admin `POST /api/admin/vouchers`; user `POST /api/vouchers/{code}/redeem` | Wallet (cộng tiền vào ví qua API nội bộ mới) |
| **Thống kê / báo cáo** | Không cần bảng | `GET /api/reports/me?from=&to=` (tổng chi, tổng nhận), admin `GET /api/admin/reports/daily` | Transfer, Wallet (`asyncio.gather` gọi song song) |
| **Hạn mức chuyển tiền** | `limits(user_id, daily_limit)` | `GET/PUT /api/limits/me`; Transfer gọi `GET /api/internal/limits/{user_id}` trước khi tạo giao dịch | Được Transfer gọi |
| **Yêu cầu nhận tiền (request money)** | `money_requests(from_user, to_user, amount, status)` | `POST /api/money-requests`, `POST /api/money-requests/{id}/accept` | Wallet, Notification (gửi thông báo) |
| **Tỷ giá ngoại tệ** | `rates(currency, rate, updated_at)` | `GET /api/rates`, `GET /api/rates/convert?amount=&to=USD` | Không cần (service độc lập) |

Thứ tự làm khi bị giới hạn thời gian:

1. Viết `model.py` và `router.py` với dữ liệu lưu trong `dict` (như Phần A), chạy được trên Swagger trước.
2. Thêm `Depends(get_current_user)` để có đăng nhập.
3. Thay `dict` bằng `Database` và file `.sql`.
4. Thêm lời gọi sang service khác bằng `call_service`.
5. Khai báo trong file compose mở rộng; nếu được yêu cầu thì đăng ký vào Gateway (B8).
6. Viết test.
