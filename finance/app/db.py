"""SQLite storage. One file in the add-on's /data folder."""
import os
import sqlite3
import threading

DATA_DIR = os.environ.get("DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "finance.db")

_local = threading.local()

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS accounts (
  id TEXT PRIMARY KEY,
  org TEXT,
  name TEXT NOT NULL,
  display_name TEXT,
  type TEXT NOT NULL DEFAULT 'cash',      -- cash | credit | investment | loan | other
  currency TEXT DEFAULT 'USD',
  balance REAL DEFAULT 0,
  available REAL,
  balance_date INTEGER,
  hidden INTEGER DEFAULT 0,
  updated_at INTEGER
);

CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  grp TEXT NOT NULL,                       -- income | fixed | flexible | transfer
  sort INTEGER DEFAULT 0,
  archived INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS transactions (
  id TEXT PRIMARY KEY,
  account_id TEXT NOT NULL,
  posted INTEGER NOT NULL,
  amount REAL NOT NULL,
  description TEXT,
  payee TEXT,                              -- cleaned merchant name
  memo TEXT,
  pending INTEGER DEFAULT 0,
  category_id INTEGER,
  category_source TEXT,                    -- user | rule | history | auto
  notes TEXT,
  reviewed INTEGER DEFAULT 0,
  created_at INTEGER
);
CREATE INDEX IF NOT EXISTS tx_posted ON transactions(posted);
CREATE INDEX IF NOT EXISTS tx_payee ON transactions(payee);
CREATE INDEX IF NOT EXISTS tx_cat ON transactions(category_id);

CREATE TABLE IF NOT EXISTS rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  match TEXT NOT NULL,                     -- case-insensitive substring of payee/description
  category_id INTEGER NOT NULL,
  created_at INTEGER
);

CREATE TABLE IF NOT EXISTS budgets (
  category_id INTEGER NOT NULL,
  month TEXT NOT NULL,                     -- YYYY-MM; applies to this month and later until changed
  amount REAL NOT NULL,
  PRIMARY KEY (category_id, month)
);

CREATE TABLE IF NOT EXISTS balance_history (
  account_id TEXT NOT NULL,
  date TEXT NOT NULL,                      -- YYYY-MM-DD
  balance REAL NOT NULL,
  PRIMARY KEY (account_id, date)
);

CREATE TABLE IF NOT EXISTS rate_history (
  account_id TEXT NOT NULL,
  effective TEXT NOT NULL,                 -- YYYY-MM-DD the rate starts
  apr REAL NOT NULL,                       -- percent, e.g. 6.99
  PRIMARY KEY (account_id, effective)
);

CREATE TABLE IF NOT EXISTS recurring_ignore (payee TEXT PRIMARY KEY);

CREATE TABLE IF NOT EXISTS sync_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started INTEGER,
  finished INTEGER,
  ok INTEGER,
  message TEXT
);
"""

DEFAULT_CATEGORIES = [
    ("Paycheck", "income"), ("Other income", "income"),
    ("Rent & mortgage", "fixed"), ("Utilities", "fixed"), ("Phone & internet", "fixed"),
    ("Insurance", "fixed"), ("Subscriptions", "fixed"), ("Loan payments", "fixed"),
    ("Groceries", "flexible"), ("Dining out", "flexible"), ("Coffee shops", "flexible"),
    ("Gas", "flexible"), ("Transportation", "flexible"), ("Shopping", "flexible"),
    ("Entertainment", "flexible"), ("Health", "flexible"), ("Personal care", "flexible"),
    ("Home", "flexible"), ("Travel", "flexible"), ("Gifts & donations", "flexible"),
    ("Pets", "flexible"), ("Fees", "flexible"), ("Other", "flexible"),
    ("Transfer", "transfer"), ("Credit card payment", "transfer"),
]


def conn() -> sqlite3.Connection:
    c = getattr(_local, "conn", None)
    if c is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        c = sqlite3.connect(DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        _local.conn = c
    return c


# columns added after the first release; added in place so existing data is kept
MIGRATIONS = {
    "accounts": [
        ("manual", "INTEGER DEFAULT 0"),        # 1 = entered by hand, not from SimpleFIN
        ("anchor_balance", "REAL"),             # last balance you entered (signed like balance)
        ("anchor_date", "TEXT"),                # date of that balance, YYYY-MM-DD
        ("payment_match", "TEXT"),              # text that identifies payments in your transactions
        ("payment_amount", "REAL"),             # your usual monthly payment
        ("end_month", "TEXT"),                  # YYYY-MM the loan is scheduled to be paid off
        ("extra_amount", "REAL"),               # planned extra toward principal each month
        ("extra_match", "TEXT"),                # text that identifies extra-principal payments, if different
    ],
}


def init():
    c = conn()
    c.executescript(SCHEMA)
    for table, cols in MIGRATIONS.items():
        have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
        for name, decl in cols:
            if name not in have:
                c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    if c.execute("SELECT COUNT(*) FROM categories").fetchone()[0] == 0:
        c.executemany(
            "INSERT INTO categories(name, grp, sort) VALUES (?,?,?)",
            [(n, g, i) for i, (n, g) in enumerate(DEFAULT_CATEGORIES)],
        )
    c.commit()


def q(sql, args=()):
    return [dict(r) for r in conn().execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = conn().execute(sql, args).fetchone()
    return dict(r) if r else None


def run(sql, args=()):
    c = conn()
    cur = c.execute(sql, args)
    c.commit()
    return cur


def get_setting(key, default=None):
    r = q1("SELECT value FROM settings WHERE key=?", (key,))
    return r["value"] if r else default


def set_setting(key, value):
    run("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value))


def category_id(name):
    r = q1("SELECT id FROM categories WHERE name=?", (name,))
    return r["id"] if r else None
