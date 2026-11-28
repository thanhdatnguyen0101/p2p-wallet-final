import os
import sqlite3
from typing import List, Optional

from fastapi import HTTPException

from services.common.config import now_text
from services.common.db import Database

db = Database("contact_service.db", os.path.join(os.path.dirname(os.path.abspath(__file__)), "contact_service.sql"))


def list_contacts(owner_id: int) -> List[dict]:
    with db.read() as conn:
        rows = conn.execute(
            "SELECT id, wallet_id, nickname, created_at FROM contacts WHERE owner_user_id = ? ORDER BY nickname",
            (owner_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_contact(owner_id: int, contact_id: int) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(
            "SELECT id, wallet_id, nickname, created_at FROM contacts WHERE id = ? AND owner_user_id = ?",
            (contact_id, owner_id),
        ).fetchone()
    return dict(row) if row else None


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


def update_nickname(owner_id: int, contact_id: int, nickname: str) -> Optional[dict]:
    with db.write() as conn:
        cur = conn.execute(
            "UPDATE contacts SET nickname = ? WHERE id = ? AND owner_user_id = ?",
            (nickname, contact_id, owner_id),
        )
    return get_contact(owner_id, contact_id) if cur.rowcount else None


def delete_contact(owner_id: int, contact_id: int) -> bool:
    with db.write() as conn:
        cur = conn.execute("DELETE FROM contacts WHERE id = ? AND owner_user_id = ?", (contact_id, owner_id))
    return cur.rowcount == 1
