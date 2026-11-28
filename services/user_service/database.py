import sqlite3
from typing import List, Optional

from fastapi import HTTPException

from ..common.config import now_text
from ..common.db import Database
from .auth import hash_password

db = Database("user_service.db", "user_service.sql")

DEFAULT_ADMIN = ("admin", "admin@p2pwallet.vn", "Quản trị viên", "Admin@123")
USER_COLUMNS = "id, username, email, full_name, role, disabled, created_at"


def init_db() -> None:
    db.ensure_schema()
    with db.write() as conn:
        if not conn.execute("SELECT 1 FROM users WHERE role = 'admin' LIMIT 1").fetchone():
            username, email, full_name, password = DEFAULT_ADMIN
            conn.execute(
                "INSERT OR IGNORE INTO users (username, email, full_name, hashed_password, role, created_at)"
                " VALUES (?, ?, ?, ?, 'admin', ?)",
                (username, email, full_name, hash_password(password), now_text()),
            )


def row_to_user(row: Optional[sqlite3.Row]) -> Optional[dict]:
    if not row:
        return None
    user = dict(row)
    user["disabled"] = bool(user["disabled"])
    return user


def get_user_by_username(username: str) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(
            f"SELECT {USER_COLUMNS}, hashed_password FROM users WHERE LOWER(username) = LOWER(?)", (username,)
        ).fetchone()
    return row_to_user(row)


def get_user(user_id: int) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (user_id,)).fetchone()
    return row_to_user(row)


def get_user_by_email(email: str) -> Optional[dict]:
    with db.read() as conn:
        row = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE LOWER(email) = LOWER(?)", (email,)).fetchone()
    return row_to_user(row)


def list_users() -> List[dict]:
    with db.read() as conn:
        rows = conn.execute(f"SELECT {USER_COLUMNS} FROM users ORDER BY id").fetchall()
    return [row_to_user(r) for r in rows]


def users_by_ids(ids: List[int]) -> List[dict]:
    if not ids:
        return []
    marks = ",".join("?" for _ in ids)
    with db.read() as conn:
        rows = conn.execute(f"SELECT {USER_COLUMNS} FROM users WHERE id IN ({marks})", tuple(ids)).fetchall()
    return [row_to_user(r) for r in rows]


def insert_user(username: str, email: str, full_name: Optional[str], password: str, role: str = "user") -> dict:
    try:
        with db.write() as conn:
            dup = conn.execute(
                "SELECT 1 FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?)",
                (username, email),
            ).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail="Username hoặc Email đã được sử dụng")
            cur = conn.execute(
                "INSERT INTO users (username, email, full_name, hashed_password, role, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (username, email, full_name, hash_password(password), role, now_text()),
            )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="Username hoặc Email đã được sử dụng")
    return get_user(cur.lastrowid)


def update_user(user_id: int, fields: dict) -> dict:
    with db.write() as conn:
        user = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user:
            raise HTTPException(status_code=404, detail="Người dùng không tồn tại")
        username = fields.get("username") or user["username"]
        email = fields.get("email") or user["email"]
        dup = conn.execute(
            "SELECT 1 FROM users WHERE id != ? AND (LOWER(username) = LOWER(?) OR LOWER(email) = LOWER(?))",
            (user_id, username, email),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Username hoặc Email đã được sử dụng bởi tài khoản khác")
        full_name = fields["full_name"] if fields.get("full_name") is not None else user["full_name"]
        disabled = int(fields["disabled"]) if fields.get("disabled") is not None else user["disabled"]
        conn.execute(
            "UPDATE users SET username = ?, email = ?, full_name = ?, disabled = ? WHERE id = ?",
            (username, email, full_name, disabled, user_id),
        )
        if fields.get("password"):
            conn.execute("UPDATE users SET hashed_password = ? WHERE id = ?", (hash_password(fields["password"]), user_id))
    return get_user(user_id)


def delete_user_row(user_id: int) -> None:
    with db.write() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))


def set_password_by_email(email: str, new_password: str) -> None:
    with db.write() as conn:
        conn.execute(
            "UPDATE users SET hashed_password = ? WHERE LOWER(email) = LOWER(?)",
            (hash_password(new_password), email),
        )
