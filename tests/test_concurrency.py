import asyncio

import httpx

from conftest import BASE_URL, TIMEOUT, auth, balance, create_transfer, new_key, register_user, transaction_otp


async def confirm_all(requests):
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        return await asyncio.gather(*(
            client.post(
                f"{BASE_URL}/api/transfers/{tx_id}/confirm",
                json={"code": code},
                headers={**auth(user["token"]), "Idempotency-Key": new_key()},
            )
            for user, tx_id, code in requests
        ))


def test_case1_concurrent_transfers_cannot_overdraw(alice, bob):
    tx_ids = [create_transfer(alice, bob["wallet_id"], 600_000).json()["transaction_id"] for _ in range(3)]
    requests = [(alice, tx_id, transaction_otp(alice, tx_id)) for tx_id in tx_ids]

    responses = asyncio.run(confirm_all(requests))

    codes = sorted(r.status_code for r in responses)
    assert codes == [200, 400, 400], [r.text for r in responses]
    assert balance(alice) == 400_000
    assert balance(bob) == 1_600_000
    statuses = {
        httpx.get(f"{BASE_URL}/api/transactions/{t}", headers=auth(alice["token"]), timeout=TIMEOUT).json()["status"]
        for t in tx_ids
    }
    assert statuses == {"SUCCESS", "FAILED"}


def test_case2_double_submit_confirm_executes_once(alice, bob, admin_token):
    tx_id = create_transfer(alice, bob["wallet_id"], 300_000).json()["transaction_id"]
    code = transaction_otp(alice, tx_id)

    responses = asyncio.run(confirm_all([(alice, tx_id, code)] * 5))

    codes = sorted(r.status_code for r in responses)
    assert codes == [200, 409, 409, 409, 409], [r.text for r in responses]
    assert balance(alice) == 700_000
    assert balance(bob) == 1_300_000
    ledger = httpx.get(f"{BASE_URL}/api/admin/ledger", headers=auth(admin_token), timeout=TIMEOUT).json()
    assert len([e for e in ledger if e["transaction_id"] == tx_id]) == 2


def test_case3_many_senders_to_one_receiver_no_lost_update(bob):
    senders = [register_user() for _ in range(5)]
    requests = []
    for sender in senders:
        tx_id = create_transfer(sender, bob["wallet_id"], 100_000).json()["transaction_id"]
        requests.append((sender, tx_id, transaction_otp(sender, tx_id)))

    responses = asyncio.run(confirm_all(requests))

    assert all(r.status_code == 200 for r in responses), [r.text for r in responses]
    assert balance(bob) == 1_500_000
    assert all(balance(s) == 900_000 for s in senders)
