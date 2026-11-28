import httpx

from conftest import BASE_URL, TIMEOUT, WALLET_URL, auth, confirm, create_transfer, transaction_otp


def test_login_wrong_password():
    res = httpx.post(f"{BASE_URL}/api/auth/token", data={"username": "an", "password": "sai"}, timeout=TIMEOUT)
    assert res.status_code == 401


def test_protected_endpoints_require_token():
    for path in ("/api/users/me", "/api/wallets/me", "/api/transactions"):
        assert httpx.get(f"{BASE_URL}{path}", timeout=TIMEOUT).status_code == 401


def test_tampered_token_rejected(alice):
    header, payload, signature = alice["token"].split(".")
    forged = f"{header}.{payload}.{signature[::-1]}"
    res = httpx.get(f"{BASE_URL}/api/wallets/me", headers=auth(forged), timeout=TIMEOUT)
    assert res.status_code == 401


def test_cannot_spend_from_other_wallet(alice, bob):
    forged = dict(alice, wallet_id=bob["wallet_id"])
    res = create_transfer(forged, alice["wallet_id"], 1000)
    assert res.status_code == 403


def test_cannot_confirm_other_users_transaction(alice, bob):
    tx_id = create_transfer(alice, bob["wallet_id"], 1000).json()["transaction_id"]
    code = transaction_otp(alice, tx_id)
    assert confirm(bob, tx_id, code).status_code == 403


def test_lookup_other_wallet_hides_balance(alice, bob):
    data = httpx.get(f"{BASE_URL}/api/wallets/{bob['wallet_id']}", headers=auth(alice["token"]), timeout=TIMEOUT).json()
    assert data == {"id": bob["wallet_id"], "username": bob["username"]}


def test_user_cannot_call_admin_api(alice):
    for path in ("/api/admin/users", "/api/admin/wallets", "/api/admin/ledger", "/api/admin/transactions"):
        assert httpx.get(f"{BASE_URL}{path}", headers=auth(alice["token"]), timeout=TIMEOUT).status_code == 403


def test_internal_api_hidden_by_gateway(alice):
    res = httpx.get(f"{BASE_URL}/api/internal/transactions/count", params={"wallet_id": 1}, headers=auth(alice["token"]), timeout=TIMEOUT)
    assert res.status_code == 404


def test_internal_api_requires_key_when_called_directly(alice):
    res = httpx.post(
        f"{WALLET_URL}/api/internal/transfer-execute",
        json={"sender_wallet_id": 1, "receiver_wallet_id": alice["wallet_id"], "amount": 1, "transaction_id": 999999, "timestamp": "2026-01-01 00:00:00"},
        headers=auth(alice["token"]),
        timeout=TIMEOUT,
    )
    assert res.status_code == 403
