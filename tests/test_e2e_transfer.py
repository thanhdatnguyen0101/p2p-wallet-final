import time

import httpx

from conftest import BASE_URL, TIMEOUT, auth, balance, confirm, create_transfer, find_otp, transaction_otp, wait_email


def test_gateway_health_reports_all_services():
    res = httpx.get(f"{BASE_URL}/health", timeout=TIMEOUT)
    assert res.status_code == 200
    names = {s["service"] for s in res.json()["services"]}
    assert names == {"user-service", "wallet-service", "transfer-service", "notification-service", "mock-mail"}


def test_full_transfer_flow(alice, bob, admin_token):
    res = create_transfer(alice, bob["wallet_id"], 200_000)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] == "PENDING"
    assert "demo_otp" not in body
    assert res.headers.get("X-Request-ID")
    tx_id = body["transaction_id"]
    assert balance(alice) == 1_000_000

    code = transaction_otp(alice, tx_id)
    res = confirm(alice, tx_id, code)
    assert res.status_code == 200, res.text
    assert res.json() == {"transaction_id": tx_id, "status": "SUCCESS", "sender_balance_after": 800_000}
    assert balance(alice) == 800_000
    assert balance(bob) == 1_200_000

    ledger = httpx.get(f"{BASE_URL}/api/admin/ledger", headers=auth(admin_token), timeout=TIMEOUT).json()
    entries = [e for e in ledger if e["transaction_id"] == tx_id]
    assert sorted(e["type"] for e in entries) == ["CREDIT", "DEBIT"]
    assert all(e["amount"] == 200_000 for e in entries)

    receipt = wait_email(bob["email"], "Bạn vừa nhận 200,000 VND")
    assert alice["username"] in receipt["content"]
    tx = httpx.get(f"{BASE_URL}/api/transactions/{tx_id}", headers=auth(bob["token"]), timeout=TIMEOUT).json()
    assert tx["status"] == "SUCCESS"


def test_email_status_updated_by_webhook(alice, bob, admin_token):
    tx_id = create_transfer(alice, bob["wallet_id"], 1_000).json()["transaction_id"]
    transaction_otp(alice, tx_id)
    deadline = time.time() + 5
    status = None
    while time.time() < deadline:
        logs = httpx.get(f"{BASE_URL}/api/admin/email-logs", params={"limit": 100}, headers=auth(admin_token), timeout=TIMEOUT).json()
        match = [l for l in logs if f"giao dịch #{tx_id}" in l["subject"]]
        status = match[0]["status"] if match else None
        if status == "DELIVERED":
            break
        time.sleep(0.2)
    assert status == "DELIVERED"


def test_wrong_otp_keeps_balance_then_locks(alice, bob):
    tx_id = create_transfer(alice, bob["wallet_id"], 50_000).json()["transaction_id"]
    transaction_otp(alice, tx_id)
    for remaining in (4, 3, 2, 1):
        res = confirm(alice, tx_id, "000000")
        assert res.status_code == 400
        assert f"còn {remaining} lần thử" in res.json()["error"]
    res = confirm(alice, tx_id, "000000")
    assert res.status_code == 429
    tx = httpx.get(f"{BASE_URL}/api/transactions/{tx_id}", headers=auth(alice["token"]), timeout=TIMEOUT).json()
    assert tx["status"] == "FAILED"
    assert balance(alice) == 1_000_000


def test_confirm_twice_is_rejected(alice, bob):
    tx_id = create_transfer(alice, bob["wallet_id"], 10_000).json()["transaction_id"]
    code = transaction_otp(alice, tx_id)
    assert confirm(alice, tx_id, code).status_code == 200
    again = confirm(alice, tx_id, code)
    assert again.status_code == 409
    assert balance(alice) == 990_000


def test_forgot_password_flow(alice):
    res = httpx.post(f"{BASE_URL}/api/auth/forgot-password", json={"email": alice["email"]}, timeout=TIMEOUT)
    assert res.status_code == 200
    code = find_otp(alice["email"], "khôi phục mật khẩu")
    res = httpx.post(
        f"{BASE_URL}/api/auth/reset-password",
        json={"email": alice["email"], "otp_code": code, "new_password": "matkhaumoi1"},
        timeout=TIMEOUT,
    )
    assert res.status_code == 200
    old = httpx.post(f"{BASE_URL}/api/auth/token", data={"username": alice["username"], "password": "matkhau123"}, timeout=TIMEOUT)
    assert old.status_code == 401
    new = httpx.post(f"{BASE_URL}/api/auth/token", data={"username": alice["username"], "password": "matkhaumoi1"}, timeout=TIMEOUT)
    assert new.status_code == 200
