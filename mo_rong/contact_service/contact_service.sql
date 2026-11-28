CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_user_id INTEGER NOT NULL,
    wallet_id INTEGER NOT NULL,
    nickname TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (owner_user_id, wallet_id)
);

CREATE INDEX IF NOT EXISTS idx_contacts_owner ON contacts(owner_user_id);
