import sqlite3
from typing import List, Optional

from fastapi import HTTPException

from ..common.db import Database

db = Database("wallet_service.db", "wallet_service.sql")
WALLET_SELECT = "SELECT id, user_id, balance, currency FROM wallets"
LEDGER_SELECT = "SELECT id, wallet_id, transaction_id, type, amount, balance_after, created_at FROM ledger"


def fetch_all_wallets() -> List[dict]:
    with db.read() as conn:
        return [dict(r) for r in conn.execute(WALLET_SELECT + " ORDER BY id").fetchall()]


def fetch_wallet(wallet_id: int) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(WALLET_SELECT + " WHERE id = ?", (wallet_id,)).fetchone()
    return dict(row) if row else None


def fetch_wallet_by_user(user_id: int) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(WALLET_SELECT + " WHERE user_id = ?", (user_id,)).fetchone()
    return dict(row) if row else None


def fetch_ledger(wallet_id: Optional[int] = None, transaction_id: Optional[int] = None) -> List[dict]:
    sql, params = LEDGER_SELECT, []
    if wallet_id is not None:
        sql += " WHERE wallet_id = ?"
        params.append(wallet_id)
    elif transaction_id is not None:
        sql += " WHERE transaction_id = ?"
        params.append(transaction_id)
    with db.read() as conn:
        return [dict(r) for r in conn.execute(sql + " ORDER BY id", params).fetchall()]


def create_wallet(user_id: int, initial_balance: int) -> dict:
    try:
        with db.write() as conn:
            cur = conn.execute(
                "INSERT INTO wallets (user_id, balance, currency) VALUES (?, ?, 'VND')", (user_id, initial_balance)
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail=f"Người dùng #{user_id} đã có ví")
    return fetch_wallet(cur.lastrowid)


def delete_wallet_by_user(user_id: int) -> None:
    with db.write() as conn:
        wallet = conn.execute("SELECT id, balance FROM wallets WHERE user_id = ?", (user_id,)).fetchone()
        if not wallet:
            raise HTTPException(status_code=404, detail="Người dùng chưa có ví")
        if wallet["balance"] > 0:
            raise HTTPException(status_code=409, detail=f"Không thể xoá: ví vẫn còn số dư {wallet['balance']:,} VND")
        if conn.execute("SELECT 1 FROM ledger WHERE wallet_id = ? LIMIT 1", (wallet["id"],)).fetchone():
            raise HTTPException(status_code=409, detail="Không thể xoá: ví đã có bút toán trong sổ cái")
        conn.execute("DELETE FROM wallets WHERE id = ?", (wallet["id"],))


def execute_transfer(sender_id: int, receiver_id: int, amount: int, tx_id: int, stamp: str) -> dict:
    with db.write() as conn:
        existing = conn.execute(
            "SELECT wallet_id, type, balance_after FROM ledger WHERE transaction_id = ?", (tx_id,)
        ).fetchall()
        if existing:
            after = {r["type"]: r["balance_after"] for r in existing}
            return {
                "status": "SUCCESS",
                "already_applied": True,
                "sender_balance_after": after.get("DEBIT", 0),
                "receiver_balance_after": after.get("CREDIT", 0),
            }
        sender = conn.execute("SELECT balance FROM wallets WHERE id = ?", (sender_id,)).fetchone()
        receiver = conn.execute("SELECT balance FROM wallets WHERE id = ?", (receiver_id,)).fetchone()
        if not sender or not receiver:
            raise HTTPException(status_code=404, detail="Ví không tồn tại")
        if sender["balance"] < amount:
            raise HTTPException(status_code=400, detail="Số dư không đủ")
        sender_after = sender["balance"] - amount
        receiver_after = receiver["balance"] + amount
        conn.execute("UPDATE wallets SET balance = ? WHERE id = ?", (sender_after, sender_id))
        conn.execute("UPDATE wallets SET balance = ? WHERE id = ?", (receiver_after, receiver_id))
        conn.executemany(
            "INSERT INTO ledger (wallet_id, transaction_id, type, amount, balance_after, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            [
                (sender_id, tx_id, "DEBIT", amount, sender_after, stamp),
                (receiver_id, tx_id, "CREDIT", amount, receiver_after, stamp),
            ],
        )
    return {
        "status": "SUCCESS",
        "already_applied": False,
        "sender_balance_after": sender_after,
        "receiver_balance_after": receiver_after,
    }
