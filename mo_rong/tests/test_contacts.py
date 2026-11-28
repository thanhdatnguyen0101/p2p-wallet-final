import os
import uuid

import httpx
import pytest

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
CONTACT_URL = os.getenv("CONTACT_URL", "http://localhost:8005")
TIMEOUT = 10.0


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def register_user() -> dict:
    suffix = uuid.uuid4().hex[:8]
    user = {"username": f"c_{suffix}", "email": f"c_{suffix}@example.com", "password": "matkhau123"}
    res = httpx.post(f"{BASE_URL}/api/auth/register", json=user, timeout=TIMEOUT)
    assert res.status_code == 201, res.text
    res = httpx.post(
        f"{BASE_URL}/api/auth/token",
        data={"username": user["username"], "password": user["password"]},
        timeout=TIMEOUT,
    )
    assert res.status_code == 200, res.text
    user["token"] = res.json()["access_token"]
    wallet = httpx.get(f"{BASE_URL}/api/wallets/me", headers=auth(user["token"]), timeout=TIMEOUT).json()
    user["wallet_id"] = wallet["id"]
    return user


@pytest.fixture(scope="module", autouse=True)
def contact_service_running():
    try:
        res = httpx.get(f"{CONTACT_URL}/health", timeout=TIMEOUT)
    except httpx.HTTPError:
        pytest.exit(f"Không kết nối được Contact Service tại {CONTACT_URL}. Xem mục Chạy nhanh trong mo_rong/README.md.")
    assert res.status_code == 200


@pytest.fixture
def alice() -> dict:
    return register_user()


@pytest.fixture
def bob() -> dict:
    return register_user()


def add(user: dict, wallet_id: int, nickname: str) -> httpx.Response:
    return httpx.post(
        f"{CONTACT_URL}/api/contacts",
        json={"wallet_id": wallet_id, "nickname": nickname},
        headers=auth(user["token"]),
        timeout=TIMEOUT,
    )


def list_contacts(user: dict) -> list:
    return httpx.get(f"{CONTACT_URL}/api/contacts", headers=auth(user["token"]), timeout=TIMEOUT).json()


def test_contact_crud(alice, bob):
    res = add(alice, bob["wallet_id"], "  Bob bạn thân  ")
    assert res.status_code == 201, res.text
    contact = res.json()
    assert contact["nickname"] == "Bob bạn thân"
    assert contact["wallet_owner"] == bob["username"]
    assert [c["wallet_id"] for c in list_contacts(alice)] == [bob["wallet_id"]]

    res = httpx.put(
        f"{CONTACT_URL}/api/contacts/{contact['id']}",
        json={"nickname": "Bob"},
        headers=auth(alice["token"]),
        timeout=TIMEOUT,
    )
    assert res.status_code == 200 and res.json()["nickname"] == "Bob"

    res = httpx.delete(f"{CONTACT_URL}/api/contacts/{contact['id']}", headers=auth(alice["token"]), timeout=TIMEOUT)
    assert res.status_code == 204
    assert list_contacts(alice) == []


def test_contact_rules(alice, bob):
    assert add(alice, alice["wallet_id"], "Tôi").status_code == 400
    assert add(alice, 99_999_999, "Không có").status_code == 404
    assert add(alice, bob["wallet_id"], "").status_code == 422
    assert add(alice, bob["wallet_id"], "Bob").status_code == 201
    assert add(alice, bob["wallet_id"], "Bob lần 2").status_code == 409


def test_contacts_are_private(alice, bob):
    contact_id = add(alice, bob["wallet_id"], "Bob").json()["id"]
    assert list_contacts(bob) == []
    res = httpx.delete(f"{CONTACT_URL}/api/contacts/{contact_id}", headers=auth(bob["token"]), timeout=TIMEOUT)
    assert res.status_code == 404
    assert httpx.get(f"{CONTACT_URL}/api/contacts", timeout=TIMEOUT).status_code == 401
