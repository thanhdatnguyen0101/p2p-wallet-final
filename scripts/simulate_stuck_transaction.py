import os
import sqlite3
import sys

ROOT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DB_PATH = os.path.join(ROOT_DIR, "data", "transfer_service", "transfer_service.db")


def main(tx_id: int) -> None:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.execute(
        "UPDATE transactions SET status = 'PROCESSING', updated_at = '2026-01-01 00:00:00' WHERE id = ?", (tx_id,)
    )
    conn.commit()
    conn.close()
    if cur.rowcount:
        print(f"Giao dịch #{tx_id} đã bị đặt về PROCESSING (mô phỏng Transfer Service sập giữa chừng).")
        print("Admin gọi POST /api/admin/reconcile hoặc đợi tối đa 30 giây để hệ thống tự đối soát.")
    else:
        print(f"Không tìm thấy giao dịch #{tx_id}")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1)
