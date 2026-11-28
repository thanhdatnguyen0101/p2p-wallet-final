import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

from pwdlib import PasswordHash

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.getenv("DATA_DIR", os.path.join(ROOT_DIR, "data"))
SCHEMA_DIR = os.path.join(ROOT_DIR, "database")
VN_TZ = timezone(timedelta(hours=7))
pwd_context = PasswordHash.recommended()


def ts(minutes_ago: int = 0) -> str:
    return (datetime.now(VN_TZ) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%d %H:%M:%S")


def rebuild(service: str) -> sqlite3.Connection:
    os.makedirs(os.path.join(DATA_DIR, service), exist_ok=True)
    conn = sqlite3.connect(os.path.join(DATA_DIR, service, f"{service}.db"))
    conn.execute("PRAGMA foreign_keys = OFF")
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
    for table in tables:
        if table != "sqlite_sequence":
            conn.execute(f"DROP TABLE IF EXISTS {table}")
    if "sqlite_sequence" in tables:
        conn.execute("DELETE FROM sqlite_sequence")
    with open(os.path.join(SCHEMA_DIR, f"{service}.sql"), "r", encoding="utf-8") as f:
        conn.executescript(f.read())
    return conn


def main() -> None:
    conn = rebuild("user_service")
    users = [
        ("an", "an@example.com", "Nguyễn Văn An", "123456", "user"),
        ("binh", "binh@example.com", "Trần Thị Bình", "123456", "user"),
        ("chi", "chi@example.com", "Lê Minh Chi", "123456", "user"),
        ("admin", "admin@p2pwallet.vn", "Quản trị viên", "Admin@123", "admin"),
    ]
    conn.executemany(
        "INSERT INTO users (username, email, full_name, hashed_password, role, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        [(u, e, n, pwd_context.hash(p), r, ts(120)) for u, e, n, p, r in users],
    )
    conn.commit()
    conn.close()

    conn = rebuild("wallet_service")
    conn.executemany("INSERT INTO wallets (user_id, balance, currency) VALUES (?, ?, 'VND')", [(1, 900000), (2, 550000), (3, 350000)])
    conn.executemany(
        "INSERT INTO ledger (wallet_id, transaction_id, type, amount, balance_after, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        [(1, 1, "DEBIT", 100000, 900000, ts(89)), (2, 1, "CREDIT", 100000, 600000, ts(89)),
         (2, 2, "DEBIT", 50000, 550000, ts(59)), (3, 2, "CREDIT", 50000, 350000, ts(59))],
    )
    conn.commit()
    conn.close()

    conn = rebuild("transfer_service")
    conn.executemany(
        "INSERT INTO transactions (sender_wallet_id, receiver_wallet_id, sender_user_id, receiver_user_id, amount, status,"
        " failure_reason, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(1, 2, 1, 2, 100000, "SUCCESS", None, ts(90), ts(89)),
         (2, 3, 2, 3, 50000, "SUCCESS", None, ts(60), ts(59)),
         (1, 3, 1, 3, 200000, "FAILED", "OTP hết hạn", ts(30), ts(25))],
    )
    conn.commit()
    conn.close()

    rebuild("notification_service").close()

    print("=" * 60)
    print("ĐÃ RESET 4 CSDL VỀ DỮ LIỆU MẪU")
    print("  an / binh / chi : mật khẩu 123456  (ví #1, #2, #3)")
    print("  admin           : mật khẩu Admin@123")
    print("=" * 60)
    print("Nếu các service đang chạy, hãy khởi động lại chúng.")


if __name__ == "__main__":
    main()
