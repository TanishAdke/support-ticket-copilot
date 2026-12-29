"""SQLite initialization and connection helper (zero external DB required).

Centralizing schema creation and lightweight column upgrades here keeps
storage isolated behind one module so moving to PostgreSQL later stays localized.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL,
    tier TEXT NOT NULL DEFAULT 'standard',
    account_status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL,
    total_amount REAL NOT NULL,
    currency TEXT NOT NULL DEFAULT 'RUB',
    eta_window TEXT,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    order_id TEXT,
    language TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    created_at TEXT NOT NULL,
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS approval_tokens (
    token_id TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    operator_role TEXT NOT NULL DEFAULT 'operator',
    tenant_id TEXT NOT NULL DEFAULT 'default',
    idempotency_key TEXT UNIQUE,
    expires_at TEXT NOT NULL,
    consumed_at TEXT
);

CREATE TABLE IF NOT EXISTS mutating_actions (
    idempotency_key TEXT PRIMARY KEY,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    token_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    result_json TEXT NOT NULL,
    executed_at TEXT NOT NULL,
    FOREIGN KEY (token_id) REFERENCES approval_tokens(token_id)
);

CREATE TABLE IF NOT EXISTS draft_reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    draft_text TEXT NOT NULL,
    final_text TEXT NOT NULL,
    action TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    prompt_version TEXT NOT NULL DEFAULT 'v1',
    created_at TEXT NOT NULL,
    FOREIGN KEY (ticket_id) REFERENCES tickets(ticket_id)
);

CREATE TABLE IF NOT EXISTS eval_runs (
    run_id TEXT PRIMARY KEY,
    prompt_version TEXT NOT NULL,
    retriever_name TEXT NOT NULL,
    router_policy TEXT NOT NULL,
    llm_mode TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT,
    actor TEXT NOT NULL,
    event_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""

# Lightweight additive migrations for pre-existing local SQLite databases.
_APPROVAL_TOKEN_COLUMNS: tuple[tuple[str, str], ...] = (
    ("operator_role", "TEXT NOT NULL DEFAULT 'operator'"),
    ("tenant_id", "TEXT NOT NULL DEFAULT 'default'"),
    ("idempotency_key", "TEXT"),
)


@contextmanager
def get_connection(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
    finally:
        conn.close()


def _ensure_additive_columns(conn: sqlite3.Connection) -> None:
    customer_cols = {
        row["name"] for row in conn.execute("PRAGMA table_info(customers)").fetchall()
    }
    if "account_status" not in customer_cols:
        conn.execute(
            "ALTER TABLE customers ADD COLUMN account_status TEXT NOT NULL DEFAULT 'active';"
        )

    existing = {
        row["name"] for row in conn.execute("PRAGMA table_info(approval_tokens)").fetchall()
    }
    for column, ddl in _APPROVAL_TOKEN_COLUMNS:
        if column not in existing:
            conn.execute(f"ALTER TABLE approval_tokens ADD COLUMN {column} {ddl};")
    # Ensure uniqueness even when the column was added onto an existing table.
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_approval_tokens_idempotency "
        "ON approval_tokens(idempotency_key) WHERE idempotency_key IS NOT NULL;"
    )


def init_db(db_path: Path) -> None:
    """Create schema tables and apply safe additive column upgrades idempotently."""
    with get_connection(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        _ensure_additive_columns(conn)
        conn.commit()
