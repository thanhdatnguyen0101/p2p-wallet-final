import asyncio

import httpx

from conftest import BASE_URL, TIMEOUT, auth, create_transfer, new_key


def test_same_key_returns_same_transaction(alice, bob):
    key = new_key()
    first = create_transfer(alice, bob["wallet_id"], 5000, key)
    second = create_transfer(alice, bob["wallet_id"], 5000, key)
    assert first.status_code == second.status_code == 201
    assert first.json()["transaction_id"] == second.json()["transaction_id"]
    assert second.headers.get("Idempotent-Replayed") == "true"
    txs = httpx.get(f"{BASE_URL}/api/transactions", headers=auth(alice["token"]), timeout=TIMEOUT).json()
    assert len(txs) == 1


def test_same_key_different_body_conflicts(alice, bob):
    key = new_key()
    assert create_transfer(alice, bob["wallet_id"], 5000, key).status_code == 201
    res = create_transfer(alice, bob["wallet_id"], 9000, key)
    assert res.status_code == 409


def test_concurrent_requests_with_same_key_create_one_transaction(alice, bob):
    key = new_key()

    async def fire():
        async with httpx.AsyncClient(timeout=TIMEOUT) as client:
            return await asyncio.gather(*(
                client.post(
                    f"{BASE_URL}/api/transfers",
                    json={"sender_wallet_id": alice["wallet_id"], "receiver_wallet_id": bob["wallet_id"], "amount": 7000},
                    headers={**auth(alice["token"]), "Idempotency-Key": key},
                )
                for _ in range(5)
            ))

    responses = asyncio.run(fire())
    assert all(r.status_code in (201, 409) for r in responses)
    created_ids = {r.json()["transaction_id"] for r in responses if r.status_code == 201}
    assert len(created_ids) == 1
    txs = httpx.get(f"{BASE_URL}/api/transactions", headers=auth(alice["token"]), timeout=TIMEOUT).json()
    assert len(txs) == 1
