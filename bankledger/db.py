"""SQLite storage for BankLedger.

Money is stored as integer paise so balance checks are exact.
Every user-facing change is recorded in ``undo_log`` (one batch per action),
so any action can be reversed with a single undo.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("BANKLEDGER_DATA", ROOT / "data"))
DB_PATH = DATA_DIR / "bankledger.db"

_local = threading.local()
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  type TEXT NOT NULL DEFAULT 'expense',   -- expense | income | investment | transfer
  key TEXT NOT NULL DEFAULT '',           -- one-letter shortcut
  sort INTEGER NOT NULL DEFAULT 0,
  slug TEXT                               -- built-in id used by the merchant dictionary
);
CREATE TABLE IF NOT EXISTS imports (
  id INTEGER PRIMARY KEY,
  file_name TEXT NOT NULL,
  file_hash TEXT NOT NULL,
  bank TEXT, account TEXT,
  period_from TEXT, period_to TEXT,
  opening INTEGER, closing INTEGER,
  rows INTEGER DEFAULT 0, skipped_dups INTEGER DEFAULT 0,
  checks TEXT DEFAULT '{}',
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS transactions (
  id INTEGER PRIMARY KEY,
  import_id INTEGER REFERENCES imports(id) ON DELETE CASCADE,
  account TEXT NOT NULL DEFAULT '',
  seq INTEGER NOT NULL DEFAULT 0,          -- order within the statement
  date TEXT NOT NULL,                      -- ISO yyyy-mm-dd
  narration TEXT NOT NULL DEFAULT '',
  ref TEXT NOT NULL DEFAULT '',
  debit INTEGER NOT NULL DEFAULT 0,
  credit INTEGER NOT NULL DEFAULT 0,
  balance INTEGER,
  payee TEXT NOT NULL DEFAULT '',
  category_id INTEGER REFERENCES categories(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending',  -- pending | auto | reviewed
  source TEXT,                             -- rule | keyword | dictionary | you
  confidence REAL DEFAULT 0,
  nature TEXT NOT NULL DEFAULT 'Regular',  -- Regular | Recurring | One-off | Exceptional
  tags TEXT NOT NULL DEFAULT '[]',
  notes TEXT NOT NULL DEFAULT '',
  flags TEXT NOT NULL DEFAULT '[]',        -- duplicate | balance
  excluded INTEGER NOT NULL DEFAULT 0,
  exported_at TEXT,
  fingerprint TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_txn_fp ON transactions(fingerprint);
CREATE INDEX IF NOT EXISTS ix_txn_payee ON transactions(payee);
CREATE INDEX IF NOT EXISTS ix_txn_date ON transactions(date);
CREATE TABLE IF NOT EXISTS rules (
  id INTEGER PRIMARY KEY,
  match TEXT NOT NULL,                     -- payee | keyword
  value TEXT NOT NULL,
  category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
  hits INTEGER NOT NULL DEFAULT 0,
  created_at TEXT DEFAULT (datetime('now','localtime')),
  UNIQUE(match, value)
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS undo_log (
  id INTEGER PRIMARY KEY,
  batch INTEGER NOT NULL,
  label TEXT NOT NULL,
  tbl TEXT NOT NULL,
  row_id INTEGER NOT NULL,
  before TEXT,                             -- JSON of the row before, NULL if it was inserted
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_undo_batch ON undo_log(batch);
-- Analyse: workbooks you upload for analysis, kept apart from the ledger
CREATE TABLE IF NOT EXISTS analysis_files (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL,
  rows INTEGER NOT NULL DEFAULT 0,
  added INTEGER NOT NULL DEFAULT 0,
  created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS analysis_rows (
  id INTEGER PRIMARY KEY,
  file_id INTEGER REFERENCES analysis_files(id) ON DELETE CASCADE,
  date TEXT NOT NULL,
  account TEXT NOT NULL DEFAULT '',
  payee TEXT NOT NULL DEFAULT '',
  narration TEXT NOT NULL DEFAULT '',
  category TEXT NOT NULL DEFAULT '',
  nature TEXT NOT NULL DEFAULT '',
  amount INTEGER NOT NULL,                 -- paise: + spent, - received (your export convention)
  fp TEXT NOT NULL UNIQUE
);
"""

DEFAULT_CATEGORIES = [   # (name, type, hidden keyboard key)
    ("Food & Dining", "expense", "F"), ("Groceries", "expense", "G"), ("Transportation", "expense", "T"),
    ("Shopping", "expense", "S"), ("Entertainment", "expense", "E"), ("Subscriptions", "expense", "U"),
    ("Education & Career", "expense", "C"), ("Health & Medical", "expense", "H"), ("Personal Care", "expense", "P"),
    ("Bills & Utilities", "expense", "B"), ("Travel", "expense", "V"), ("Gifts & Family", "expense", "J"),
    ("Investments & Savings", "investment", "W"), ("Income", "income", "I"), ("Other Expenses", "expense", "O"),
    ("Self Transfers", "transfer", "Z"), ("Refunds & Reimbursements", "income", "R"),
]
# Earlier (v1) built-in categories and where they now belong.
V1_TO_V2 = {
    "food-dining": "food-dining", "groceries-dairy": "groceries", "transport-fuel": "transportation", "travel": "travel",
    "shopping": "shopping", "bills-utilities": "bills-utilities", "mobile-internet": "bills-utilities",
    "subscriptions": "subscriptions", "health-fitness": "health-medical", "education": "education-career",
    "entertainment": "entertainment", "personal-care": "personal-care", "rent-housing": "bills-utilities",
    "insurance": "bills-utilities", "loans-emi": "bills-utilities", "gifts-donations": "gifts-family",
    "bank-charges": "other-expenses", "cash-withdrawal": "other-expenses", "taxes-govt-fees": "other-expenses",
    "miscellaneous": "other-expenses", "investments": "investments-savings", "salary": "income", "interest": "income",
    "refunds-cashback": "refunds-reimbursements", "other-income": "income", "family-friends": "gifts-family",
    "self-transfer": "self-transfers", "credit-card-payment": "self-transfers",
}
NATURES = ("Regular", "Exceptional")

DEFAULT_SETTINGS = {
    "columns": ["Date", "Account", "Payee", "Narration", "Reference", "Category",
                "Nature", "Amount", "Balance", "Notes", "Month"],
    "tags": [],
    "last_export": None,
}

TABLES = {"transactions", "categories", "rules", "imports", "settings"}


def slugify(name: str) -> str:
    import re
    return re.sub(r"[^a-z]+", "-", name.lower()).strip("-")


def connect() -> sqlite3.Connection:
    con = getattr(_local, "con", None)
    if con is not None and getattr(_local, "path", None) != DB_PATH:
        con.close()          # the data folder was switched (tests); reconnect to the new file
        con = None
    if con is None:
        _local.path = DB_PATH
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(DB_PATH, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = WAL")
        _local.con = con
    return con


def close():
    con = getattr(_local, "con", None)
    if con is not None:
        con.close()
        _local.con = None


def init():
    con = connect()
    with _lock:
        con.executescript(SCHEMA)
        if not con.execute("SELECT 1 FROM categories LIMIT 1").fetchone():
            con.executemany("INSERT INTO categories(name, type, key, sort, slug) VALUES (?,?,?,?,?)",
                            [(n, t, k, i, slugify(n)) for i, (n, t, k) in enumerate(DEFAULT_CATEGORIES)])
        for k, v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)", (k, json.dumps(v)))
        row = con.execute("SELECT value FROM settings WHERE key='schema_version'").fetchone()
        if not row or json.loads(row["value"]) < 2:
            _migrate_v2(con)
            con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('schema_version', '2')")
        con.commit()


def _migrate_v2(con):
    """Simpler categories, Regular/Exceptional nature only, no tags. Transactions and rules move with their category."""
    new = [(n, t, k, slugify(n)) for n, t, k in DEFAULT_CATEGORIES]
    new_slugs = {sl for *_, sl in new}
    for sort, (name, type_, _key, slug) in enumerate(new):
        target = con.execute("SELECT * FROM categories WHERE slug=?", (slug,)).fetchone() \
            or con.execute("SELECT * FROM categories WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        olds = [r for r in con.execute("SELECT * FROM categories WHERE slug IS NOT NULL") if r["slug"] not in new_slugs
                and V1_TO_V2.get(r["slug"]) == slug and (not target or r["id"] != target["id"])]
        if target is None and olds:
            target, olds = olds[0], olds[1:]
        if target is None:
            cur = con.execute("INSERT INTO categories(name, type, key, sort, slug) VALUES (?,?,?,?,?)", (name, type_, "", sort, slug))
            tid = cur.lastrowid
        else:
            tid = target["id"]
            con.execute("UPDATE categories SET name=?, type=?, sort=?, slug=? WHERE id=?", (name, type_, sort, slug, tid))
        for o in olds:
            con.execute("UPDATE transactions SET category_id=? WHERE category_id=?", (tid, o["id"]))
            con.execute("UPDATE rules SET category_id=? WHERE category_id=?", (tid, o["id"]))
            con.execute("DELETE FROM categories WHERE id=?", (o["id"],))
    # hidden keyboard keys: give the built-in ones their key unless one of your own categories already uses it
    con.execute(f"UPDATE categories SET key='' WHERE slug IN ({','.join('?' * len(new_slugs))})", list(new_slugs))
    for name, _t, key, slug in new:
        if key and not con.execute("SELECT 1 FROM categories WHERE key=?", (key,)).fetchone():
            con.execute("UPDATE categories SET key=? WHERE slug=?", (key, slug))
    con.execute("UPDATE transactions SET nature='Regular' WHERE nature NOT IN ('Regular', 'Exceptional')")
    con.execute("UPDATE transactions SET tags='[]'")
    cols = con.execute("SELECT value FROM settings WHERE key='columns'").fetchone()
    if cols:
        con.execute("UPDATE settings SET value=? WHERE key='columns'", (json.dumps([c for c in json.loads(cols["value"]) if c != "Tags"]),))
    con.execute("UPDATE settings SET value='[]' WHERE key='tags'")
    con.execute("DELETE FROM undo_log")     # old undo steps may point at categories that were merged away


def get_setting(key):
    row = connect().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else DEFAULT_SETTINGS.get(key)


def row_dict(row) -> dict:
    return dict(row) if row is not None else None


# ---------------------------------------------------------------- undo
class Batch:
    """Collects before-images of rows touched by one user action."""

    def __init__(self, con, label):
        self.con, self.label = con, label
        self.seen = set()
        r = con.execute("SELECT COALESCE(MAX(batch), 0) + 1 FROM undo_log").fetchone()
        self.id = r[0]

    def _log(self, tbl, row_id, before):
        if (tbl, row_id) in self.seen:
            return
        self.seen.add((tbl, row_id))
        self.con.execute("INSERT INTO undo_log(batch, label, tbl, row_id, before) VALUES (?,?,?,?,?)",
                         (self.id, self.label, tbl, row_id, before))

    def touch(self, tbl, row_id):
        """Call before UPDATE or DELETE of a row."""
        assert tbl in TABLES
        key = "key" if tbl == "settings" else "id"
        if tbl == "settings":
            row = self.con.execute("SELECT * FROM settings WHERE key=?", (row_id,)).fetchone()
            rid = abs(hash(row_id)) % (10 ** 12)
            if (tbl, rid) in self.seen:
                return
            self.seen.add((tbl, rid))
            self.con.execute("INSERT INTO undo_log(batch, label, tbl, row_id, before) VALUES (?,?,?,?,?)",
                             (self.id, self.label, tbl, rid, json.dumps(dict(row)) if row else json.dumps({"key": row_id, "value": None})))
            return
        row = self.con.execute(f"SELECT * FROM {tbl} WHERE {key}=?", (row_id,)).fetchone()
        self._log(tbl, row_id, json.dumps(dict(row)) if row else None)

    def inserted(self, tbl, row_id):
        """Call after INSERT of a row."""
        assert tbl in TABLES
        self._log(tbl, row_id, None)

    def touch_many(self, tbl, ids):
        for i in ids:
            self.touch(tbl, i)


@contextmanager
def batch(label: str):
    con = connect()
    with _lock:
        try:
            b = Batch(con, label)
            yield b
            # keep the last 200 actions
            con.execute("DELETE FROM undo_log WHERE batch <= (SELECT MAX(batch) - 200 FROM undo_log)")
            con.commit()
        except Exception:
            con.rollback()
            raise


def undo():
    """Reverse the most recent action. Returns its label or None."""
    con = connect()
    with _lock:
        r = con.execute("SELECT MAX(batch) AS b FROM undo_log").fetchone()
        if not r or r["b"] is None:
            return None
        b = r["b"]
        entries = con.execute("SELECT * FROM undo_log WHERE batch=? ORDER BY id DESC", (b,)).fetchall()
        label = entries[0]["label"]
        con.execute("PRAGMA defer_foreign_keys = ON")
        try:
            # Restore parents before children: categories/imports first, then rules/transactions.
            order = {"settings": 0, "categories": 1, "imports": 2, "rules": 3, "transactions": 4}
            restores = sorted([e for e in entries if e["before"]], key=lambda e: order[e["tbl"]])
            deletes = sorted([e for e in entries if not e["before"]], key=lambda e: -order[e["tbl"]])
            for e in deletes:
                con.execute(f"DELETE FROM {e['tbl']} WHERE id=?", (e["row_id"],))
            for e in restores:
                data = json.loads(e["before"])
                if e["tbl"] == "settings":
                    if data.get("value") is None:
                        con.execute("DELETE FROM settings WHERE key=?", (data["key"],))
                    else:
                        con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES (?, ?)", (data["key"], data["value"]))
                    continue
                cols = list(data.keys())
                # UPSERT (not REPLACE) so foreign-key ON DELETE actions never fire.
                sets = ",".join(f"{c}=excluded.{c}" for c in cols if c != "id")
                con.execute(f"INSERT INTO {e['tbl']}({','.join(cols)}) VALUES ({','.join('?' * len(cols))}) "
                            f"ON CONFLICT(id) DO UPDATE SET {sets}", [data[c] for c in cols])
            con.execute("DELETE FROM undo_log WHERE batch=?", (b,))
            con.commit()
        except Exception:
            con.rollback()
            raise
        return label


def can_undo():
    r = connect().execute("SELECT label FROM undo_log ORDER BY id DESC LIMIT 1").fetchone()
    return r["label"] if r else None
