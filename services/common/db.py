import os
import sqlite3
from contextlib import contextmanager

from .config import DATA_DIR, SCHEMA_DIR


class Database:
    def __init__(self, filename: str, schema_file: str):
        self.path = os.path.join(DATA_DIR, filename.rsplit(".", 1)[0], filename)
        self.schema_path = os.path.join(SCHEMA_DIR, schema_file)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def read(self):
        conn = self.connect()
        try:
            yield conn
        finally:
            conn.close()

    @contextmanager
    def write(self):
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def ensure_schema(self) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.schema_path, "r", encoding="utf-8") as f:
            script = f.read()
        with self.read() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(script)
