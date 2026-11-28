import os
import re
import time
import uuid

import httpx
import pytest

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
MAIL_URL = os.getenv("MAIL_URL", "http://localhost:9000")
WALLET_URL = os.getenv("WALLET_URL", "http://localhost:8002")
TIMEOUT = 10.0


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def new_key() -> str:
    return str(uuid.uuid4())


def login(username: str, password: str) -> str:
    res = httpx.post(f"{BASE_URL}/api/auth/token", data={"username": username, "password": password}, timeout=TIMEOUT)
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def register_user(balance_check: bool = True) -> dict:
    suffix = uuid.uuid4().hex[:8]
    user = {"username": f"t_{suffix}", "email": f"t_{suffix}@example.com", "password": "matkhau123"}
    res = httpx.post(f"{BASE_URL}/api/auth/register", json=user, timeout=TIMEOUT)
    assert res.status_code == 201, res.text
    user["token"] = login(user["username"], user["password"])
    wallet = httpx.get(f"{BASE_URL}/api/wallets/me", headers=auth(user["token"]), timeout=TIMEOUT).json()
    user["wallet_id"] = wallet["id"]
    user["id"] = wallet["user_id"]
    if balance_check:
        assert wallet["balance"] == 1_000_000
    return user


def balance(user: dict) -> int:
    return httpx.get(f"{BASE_URL}/api/wallets/me", headers=auth(user["token"]), timeout=TIMEOUT).json()["balance"]


def wait_email(email: str, subject_contains: str, wait: float = 5.0) -> dict:
    deadline = time.time() + wait
    while time.time() < deadline:
        messages = httpx.get(f"{MAIL_URL}/api/messages", params={"to": email, "limit": 50}, timeout=TIMEOUT).json()
        for m in messages:
            if subject_contains in m["subject"]:
                return m
        time.sleep(0.2)
    raise AssertionError(f"Không thấy email chứa '{subject_contains}' gửi tới {email}")


def find_otp(email: str, subject_contains: str, wait: float = 5.0) -> str:
    return re.search(r"\[(\d{6})\]", wait_email(email, subject_contains, wait)["subject"]).group(1)


def create_transfer(sender: dict, receiver_wallet_id: int, amount: int, key: str = None) -> httpx.Response:
    return httpx.post(
        f"{BASE_URL}/api/transfers",
        json={"sender_wallet_id": sender["wallet_id"], "receiver_wallet_id": receiver_wallet_id, "amount": amount},
        headers={**auth(sender["token"]), "Idempotency-Key": key or new_key()},
        timeout=TIMEOUT,
    )


def transaction_otp(sender: dict, tx_id: int) -> str:
    return find_otp(sender["email"], f"giao dịch #{tx_id}")


def confirm(sender: dict, tx_id: int, code: str) -> httpx.Response:
    return httpx.post(
        f"{BASE_URL}/api/transfers/{tx_id}/confirm",
        json={"code": code},
        headers={**auth(sender["token"]), "Idempotency-Key": new_key()},
        timeout=TIMEOUT,
    )


@pytest.fixture(scope="session")
def admin_token() -> str:
    return login("admin", "Admin@123")


@pytest.fixture(scope="session", autouse=True)
def stack_is_up():
    try:
        res = httpx.get(f"{BASE_URL}/health", timeout=5.0)
    except httpx.RequestError:
        pytest.exit(f"Không kết nối được Gateway tại {BASE_URL}. Hãy chạy 'docker compose up --build' hoặc 'python run_local.py' trước.")
    assert res.json()["overall"] == "ok", res.text


@pytest.fixture
def alice() -> dict:
    return register_user()


@pytest.fixture
def bob() -> dict:
    return register_user()
