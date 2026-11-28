import httpx
import pytest

from conftest import BASE_URL, TIMEOUT, auth, create_transfer, new_key


@pytest.mark.parametrize("payload", [
    {"username": "a", "email": "t1@example.com", "password": "matkhau123"},
    {"username": "hople_user", "email": "khongphaiemail", "password": "matkhau123"},
    {"username": "hople_user", "email": "t2@example.com", "password": "123"},
    {"username": "ten co dau cach", "email": "t3@example.com", "password": "matkhau123"},
])
def test_register_rejects_invalid_data(payload):
    res = httpx.post(f"{BASE_URL}/api/auth/register", json=payload, timeout=TIMEOUT)
    assert res.status_code == 422
    assert res.json()["details"]


def test_register_duplicate_email(alice):
    res = httpx.post(
        f"{BASE_URL}/api/auth/register",
        json={"username": "khac_" + alice["username"], "email": alice["email"], "password": "matkhau123"},
        timeout=TIMEOUT,
    )
    assert res.status_code == 409


@pytest.mark.parametrize("amount", [0, -100, 0.5, "abc", 2_000_000_000])
def test_transfer_rejects_invalid_amount(alice, bob, amount):
    res = httpx.post(
        f"{BASE_URL}/api/transfers",
        json={"sender_wallet_id": alice["wallet_id"], "receiver_wallet_id": bob["wallet_id"], "amount": amount},
        headers={**auth(alice["token"]), "Idempotency-Key": new_key()},
        timeout=TIMEOUT,
    )
    assert res.status_code == 422


def test_transfer_to_self_rejected(alice):
    assert create_transfer(alice, alice["wallet_id"], 1000).status_code == 422


def test_transfer_requires_idempotency_key(alice, bob):
    res = httpx.post(
        f"{BASE_URL}/api/transfers",
        json={"sender_wallet_id": alice["wallet_id"], "receiver_wallet_id": bob["wallet_id"], "amount": 1000},
        headers=auth(alice["token"]),
        timeout=TIMEOUT,
    )
    assert res.status_code == 422


def test_receiver_not_found(alice):
    assert create_transfer(alice, 99_999_999, 1000).status_code == 404


def test_insufficient_balance(alice, bob):
    res = create_transfer(alice, bob["wallet_id"], 1_000_001)
    assert res.status_code == 400
    assert "không đủ" in res.json()["error"]


def test_confirm_rejects_malformed_otp(alice, bob):
    tx_id = create_transfer(alice, bob["wallet_id"], 1000).json()["transaction_id"]
    res = httpx.post(
        f"{BASE_URL}/api/transfers/{tx_id}/confirm",
        json={"code": "12ab"},
        headers=auth(alice["token"]),
        timeout=TIMEOUT,
    )
    assert res.status_code == 422
