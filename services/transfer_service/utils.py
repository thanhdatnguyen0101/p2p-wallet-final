import json
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from ..common.config import OTP_TTL_MINUTES, now_text
from ..common.db import Database

db = Database("transfer_service.db", "transfer_service.sql")
TX_COLUMNS = (
    "id, sender_wallet_id, receiver_wallet_id, sender_user_id, receiver_user_id, amount, status,"
    " failure_reason, created_at, updated_at"
)


def ago(seconds: int) -> str:
    return (datetime.strptime(now_text(), "%Y-%m-%d %H:%M:%S") - timedelta(seconds=seconds)).strftime("%Y-%m-%d %H:%M:%S")


def create_pending(sender_wallet_id: int, receiver_wallet_id: int, sender_user_id: int, receiver_user_id: int, amount: int) -> dict:
    stamp = now_text()
    with db.write() as conn:
        cur = conn.execute(
            "INSERT INTO transactions (sender_wallet_id, receiver_wallet_id, sender_user_id, receiver_user_id, amount,"
            " status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)",
            (sender_wallet_id, receiver_wallet_id, sender_user_id, receiver_user_id, amount, stamp, stamp),
        )
    return get_transaction(cur.lastrowid)


def get_transaction(tx_id: int) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(f"SELECT {TX_COLUMNS} FROM transactions WHERE id = ?", (tx_id,)).fetchone()
    return dict(row) if row else None


def list_transactions(user_id: Optional[int] = None, limit: int = 100) -> List[dict]:
    sql, params = f"SELECT {TX_COLUMNS} FROM transactions", []
    if user_id is not None:
        sql += " WHERE sender_user_id = ? OR receiver_user_id = ?"
        params += [user_id, user_id]
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with db.read() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


def count_for_wallet(wallet_id: int) -> int:
    with db.read() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS c FROM transactions WHERE sender_wallet_id = ? OR receiver_wallet_id = ?",
            (wallet_id, wallet_id),
        ).fetchone()["c"]


def set_status(tx_id: int, new_status: str, only_if: str, reason: Optional[str] = None) -> bool:
    with db.write() as conn:
        cur = conn.execute(
            "UPDATE transactions SET status = ?, failure_reason = COALESCE(?, failure_reason), updated_at = ?"
            " WHERE id = ? AND status = ?",
            (new_status, reason, now_text(), tx_id, only_if),
        )
    return cur.rowcount == 1


def is_expired(tx: dict) -> bool:
    return tx["created_at"] < ago(OTP_TTL_MINUTES * 60)


def expire_pending() -> int:
    with db.write() as conn:
        cur = conn.execute(
            "UPDATE transactions SET status = 'FAILED', failure_reason = 'OTP hết hạn', updated_at = ?"
            " WHERE status = 'PENDING' AND created_at < ?",
            (now_text(), ago(OTP_TTL_MINUTES * 60)),
        )
    return cur.rowcount


def stale_processing(older_than_seconds: int) -> List[dict]:
    with db.read() as conn:
        rows = conn.execute(
            f"SELECT {TX_COLUMNS} FROM transactions WHERE status = 'PROCESSING' AND updated_at < ?",
            (ago(older_than_seconds),),
        ).fetchall()
    return [dict(r) for r in rows]


def begin_idempotent(user_id: int, key: str, endpoint: str, request_hash: str) -> Tuple[str, Optional[Tuple[int, dict]]]:
    with db.write() as conn:
        row = conn.execute(
            "SELECT endpoint, request_hash, status_code, response_body FROM idempotency_keys"
            " WHERE user_id = ? AND idempotency_key = ?",
            (user_id, key),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO idempotency_keys (user_id, idempotency_key, endpoint, request_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, key, endpoint, request_hash, now_text()),
            )
            return "new", None
    if row["endpoint"] != endpoint or row["request_hash"] != request_hash:
        return "conflict", None
    if row["status_code"] is None:
        return "in_progress", None
    return "replay", (row["status_code"], json.loads(row["response_body"]))


def finish_idempotent(user_id: int, key: str, status_code: int, body: dict) -> None:
    with db.write() as conn:
        conn.execute(
            "UPDATE idempotency_keys SET status_code = ?, response_body = ? WHERE user_id = ? AND idempotency_key = ?",
            (status_code, json.dumps(body, ensure_ascii=False), user_id, key),
        )


def release_idempotent(user_id: int, key: str) -> None:
    with db.write() as conn:
        conn.execute("DELETE FROM idempotency_keys WHERE user_id = ? AND idempotency_key = ? AND status_code IS NULL", (user_id, key))
