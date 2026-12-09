"""Business logic: import + reconciliation, review actions, categories, rules, export."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
import re
from collections import defaultdict

from . import db
from .categorise import Categoriser
from .narration import extract_payee
from .parsers import parse

NATURES = db.NATURES
TYPES = ("expense", "income", "investment", "transfer")
ALL_COLUMNS = ["Date", "Account", "Payee", "Narration", "Reference", "Category", "Nature",
               "Amount", "Debit", "Credit", "Balance", "Notes", "Month", "Financial Year", "Source File"]


class UserError(Exception):
    """A problem the user can fix; its message is shown as-is."""


def rupees(p):
    return None if p is None else round(p / 100, 2)


def paise(v) -> int:
    if v in (None, ""):
        return 0
    return round(float(str(v).replace(",", "")) * 100)


def txn_out(r) -> dict:
    d = dict(r)
    for k in ("debit", "credit", "balance"):
        d[k] = rupees(d[k])
    d["tags"] = json.loads(d["tags"] or "[]")
    d["flags"] = json.loads(d["flags"] or "[]")
    d["excluded"] = bool(d["excluded"])
    d.pop("fingerprint", None)
    return d


def _ids(ids) -> list[int]:
    return [int(i) for i in (ids if isinstance(ids, (list, tuple)) else [ids])]


def _q(n: int) -> str:
    return ",".join("?" * n)


def fingerprint(account, date, debit, credit, ref, narration, balance) -> str:
    key = ref.strip() or re.sub(r"\W+", "", narration.lower())[:60]
    return f"{account}|{date}|{debit}|{credit}|{key}|{balance}"


# ================================================================= import
def import_file(file_name: str, data: bytes, password: str | None = None, force: bool = False) -> dict:
    con = db.connect()
    digest = hashlib.sha256(data).hexdigest()
    prev = con.execute("SELECT id, created_at FROM imports WHERE file_hash=?", (digest,)).fetchone()
    if prev and not force:
        return {"status": "already", "file": file_name, "imported_at": prev["created_at"], "import_id": prev["id"]}

    st = parse(file_name, data, password)          # may raise ParseError / PasswordRequired
    account = st.account or re.sub(r"\.[^.]+$", "", file_name)

    # ---- reconciliation: running balance row by row
    mismatched: list[int] = []
    prev_bal = st.opening
    for i, r in enumerate(st.rows):
        if r.balance is not None and prev_bal is not None and prev_bal - r.debit + r.credit != r.balance:
            mismatched.append(i)
        prev_bal = r.balance if r.balance is not None else (prev_bal - r.debit + r.credit if prev_bal is not None else None)
    tot_dr, tot_cr = sum(r.debit for r in st.rows), sum(r.credit for r in st.rows)
    total_ok = None
    if st.opening is not None and st.closing is not None:
        total_ok = st.opening - tot_dr + tot_cr == st.closing
    has_balance = any(r.balance is not None for r in st.rows)

    cz = Categoriser(con)
    out = {"status": "ok", "file": file_name, "bank": st.bank or "Unknown bank", "account": account,
           "period_from": st.period_from, "period_to": st.period_to, "opening": rupees(st.opening),
           "closing": rupees(st.closing), "debits": rupees(tot_dr), "credits": rupees(tot_cr)}
    try:
        imp, added, auto, checks = _store(con, st, file_name, digest, account, mismatched, has_balance, total_ok, cz)
    except _NothingNew as e:
        out.update({"status": "all_duplicates", "added": 0, "auto": 0, "pending": 0,
                    "checks": {"skipped_dups": e.args[0], "row_mismatches": len(mismatched), "total_ok": total_ok,
                               "has_balance": has_balance, "rejected": st.rejected[:20], "near_dups": 0, "mismatch_rows": []}})
        return out
    out.update({"import_id": imp, "added": added, "auto": auto, "pending": added - auto, "checks": checks})
    return out


class _NothingNew(Exception):
    """Every row was already stored; roll the import back so no empty record is left."""


def _store(con, st, file_name, digest, account, mismatched, has_balance, total_ok, cz):
    with db.batch(f"import {file_name}") as b:
        cur = con.execute(
            "INSERT INTO imports(file_name, file_hash, bank, account, period_from, period_to, opening, closing, rows) VALUES (?,?,?,?,?,?,?,?,?)",
            (file_name, digest, st.bank, account, st.period_from, st.period_to, st.opening, st.closing, len(st.rows)))
        imp = cur.lastrowid
        b.inserted("imports", imp)
        added = skipped = near = auto = 0
        seen_in_file = set()
        rule_hits = defaultdict(int)
        for i, r in enumerate(st.rows):
            fp = fingerprint(account, r.date, r.debit, r.credit, r.ref, r.narration, r.balance)
            if con.execute("SELECT 1 FROM transactions WHERE fingerprint=? AND excluded=0", (fp,)).fetchone():
                skipped += 1          # exact row already in your history (overlapping statement)
                continue
            flags = []
            if i in mismatched:
                flags.append("balance")
            payee = extract_payee(r.narration)
            # Possible duplicate: identical row inside this file, or same account/date/amount/payee/reference
            # already stored but with a different balance (e.g. the same payment recorded twice).
            twin = fp in seen_in_file or con.execute(
                "SELECT 1 FROM transactions WHERE account=? AND date=? AND debit=? AND credit=? AND payee=? AND ref=? AND excluded=0 LIMIT 1",
                (account, r.date, r.debit, r.credit, payee, r.ref)).fetchone() is not None
            if twin:
                flags.append("duplicate")
            seen_in_file.add(fp)
            if "duplicate" in flags:
                near += 1
            cid, source, conf, rid, nature = cz.categorise(payee, r.narration, r.debit, r.credit)
            if rid:
                rule_hits[rid] += 1
            if cid:
                auto += 1
            c = con.execute(
                "INSERT INTO transactions(import_id, account, seq, date, narration, ref, debit, credit, balance, payee, category_id,"
                " status, source, confidence, nature, flags, fingerprint) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (imp, account, i, r.date, r.narration, r.ref, r.debit, r.credit, r.balance, payee, cid,
                 "auto" if cid else "pending", source, conf, "Regular", json.dumps(flags), fp))
            b.inserted("transactions", c.lastrowid)
            added += 1
        for rid, n in rule_hits.items():
            b.touch("rules", rid)
            con.execute("UPDATE rules SET hits = hits + ? WHERE id=?", (n, rid))
        checks = {"has_balance": has_balance, "row_mismatches": len(mismatched),
                  "mismatch_rows": [{"date": st.rows[i].date, "narration": st.rows[i].narration[:60]} for i in mismatched[:10]],
                  "total_ok": total_ok, "rejected": st.rejected[:20], "skipped_dups": skipped, "near_dups": near}
        if added == 0:
            raise _NothingNew(skipped)
        con.execute("UPDATE imports SET skipped_dups=?, checks=?, rows=? WHERE id=?", (skipped, json.dumps(checks), added, imp))
    return imp, added, auto, checks


def list_imports():
    con = db.connect()
    out = []
    for r in con.execute("SELECT i.*, (SELECT COUNT(*) FROM transactions t WHERE t.import_id=i.id) AS n FROM imports i ORDER BY id DESC"):
        d = dict(r)
        d["checks"] = json.loads(d["checks"] or "{}")
        d["opening"], d["closing"] = rupees(d["opening"]), rupees(d["closing"])
        out.append(d)
    return out


def delete_import(import_id: int) -> int:
    con = db.connect()
    imp = con.execute("SELECT * FROM imports WHERE id=?", (import_id,)).fetchone()
    if not imp:
        raise UserError("That import no longer exists.")
    with db.batch(f"remove import {imp['file_name']}") as b:
        ids = [r["id"] for r in con.execute("SELECT id FROM transactions WHERE import_id=?", (import_id,))]
        b.touch_many("transactions", ids)
        b.touch("imports", import_id)
        con.execute("DELETE FROM transactions WHERE import_id=?", (import_id,))
        con.execute("DELETE FROM imports WHERE id=?", (import_id,))
    return len(ids)


# ================================================================= reading
def transactions(where: str = "1=1", params=()):
    con = db.connect()
    return [txn_out(r) for r in con.execute(
        f"SELECT * FROM transactions WHERE {where} ORDER BY date, account, seq, id", params)]


def get_txns(ids):
    ids = _ids(ids)
    if not ids:
        return []
    return transactions(f"id IN ({_q(len(ids))})", ids)


def categories():
    con = db.connect()
    rows = con.execute("""SELECT c.*, (SELECT COUNT(*) FROM transactions t WHERE t.category_id=c.id) AS txns,
                          (SELECT COUNT(*) FROM rules r WHERE r.category_id=c.id) AS rules FROM categories c
                          ORDER BY CASE type WHEN 'expense' THEN 0 WHEN 'investment' THEN 1 WHEN 'income' THEN 2 ELSE 3 END, sort, name""")
    return [dict(r) for r in rows]


def rules():
    return [dict(r) for r in db.connect().execute(
        "SELECT r.*, c.name AS category FROM rules r JOIN categories c ON c.id=r.category_id ORDER BY r.id DESC")]


def settings():
    return {"columns": db.get_setting("columns"), "tags": db.get_setting("tags"),
            "last_export": db.get_setting("last_export"), "all_columns": ALL_COLUMNS}


# ================================================================= review actions
def categorise(ids, category_id: int, similar: bool = True, remember: bool = True) -> dict:
    con = db.connect()
    ids = _ids(ids)
    cat = con.execute("SELECT * FROM categories WHERE id=?", (category_id,)).fetchone()
    if not cat:
        raise UserError("That category no longer exists.")
    base = con.execute(f"SELECT id, payee FROM transactions WHERE id IN ({_q(len(ids))})", ids).fetchall()
    payees = sorted({r["payee"] for r in base if r["payee"]})
    touched = set(ids)
    if similar and payees:
        for r in con.execute(f"SELECT id FROM transactions WHERE payee IN ({_q(len(payees))}) AND status!='reviewed' AND excluded=0", payees):
            touched.add(r["id"])
    rule_new = False
    with db.batch(f"categorise as {cat['name']}") as b:
        b.touch_many("transactions", touched)
        con.execute(f"UPDATE transactions SET category_id=?, status='reviewed', source='you', confidence=1 WHERE id IN ({_q(len(touched))})",
                    [category_id, *touched])
        if remember:
            for p in payees:
                if p in ("UNKNOWN", "BANK CHARGES") and len(payees) > 1:
                    continue
                ex = con.execute("SELECT id, category_id FROM rules WHERE match='payee' AND value=?", (p,)).fetchone()
                if ex:
                    if ex["category_id"] != category_id:
                        b.touch("rules", ex["id"])
                        con.execute("UPDATE rules SET category_id=? WHERE id=?", (category_id, ex["id"]))
                else:
                    c = con.execute("INSERT INTO rules(match, value, category_id, hits) VALUES ('payee', ?, ?, 1)", (p, category_id))
                    b.inserted("rules", c.lastrowid)
                    rule_new = True
    return {"count": len(touched), "extra": len(touched) - len(ids), "rule_saved": rule_new, "category": cat["name"],
            "changed": sorted(touched)}


def confirm(ids) -> dict:
    con = db.connect()
    ids = [r["id"] for r in con.execute(
        f"SELECT id FROM transactions WHERE id IN ({_q(len(_ids(ids)))}) AND category_id IS NOT NULL AND status!='reviewed'", _ids(ids))]
    if ids:
        with db.batch(f"confirm {len(ids)}") as b:
            b.touch_many("transactions", ids)
            con.execute(f"UPDATE transactions SET status='reviewed' WHERE id IN ({_q(len(ids))})", ids)
    return {"count": len(ids), "changed": ids}


def uncategorise(ids) -> dict:
    con = db.connect()
    ids = _ids(ids)
    with db.batch("clear category") as b:
        b.touch_many("transactions", ids)
        con.execute(f"UPDATE transactions SET category_id=NULL, status='pending', source=NULL, confidence=0 WHERE id IN ({_q(len(ids))})", ids)
    return {"count": len(ids), "changed": ids}


def set_nature(ids, nature: str) -> dict:
    if nature not in NATURES:
        raise UserError("Unknown nature.")
    con = db.connect()
    ids = _ids(ids)
    with db.batch(f"nature {nature}") as b:
        b.touch_many("transactions", ids)
        con.execute(f"UPDATE transactions SET nature=? WHERE id IN ({_q(len(ids))})", [nature, *ids])
    return {"count": len(ids), "changed": ids}


def toggle_tag(ids, tag: str) -> dict:
    tag = (tag or "").strip()[:40]
    if not tag:
        raise UserError("Tag name is empty.")
    con = db.connect()
    ids = _ids(ids)
    rows = con.execute(f"SELECT id, tags FROM transactions WHERE id IN ({_q(len(ids))})", ids).fetchall()
    all_have = all(tag in json.loads(r["tags"]) for r in rows)
    with db.batch(f"tag {tag}") as b:
        b.touch_many("transactions", ids)
        for r in rows:
            t = [x for x in json.loads(r["tags"]) if x != tag] if all_have else sorted(set(json.loads(r["tags"])) | {tag})
            con.execute("UPDATE transactions SET tags=? WHERE id=?", (json.dumps(t), r["id"]))
        tags = db.get_setting("tags")
        if tag not in tags:
            b.touch("settings", "tags")
            con.execute("UPDATE settings SET value=? WHERE key='tags'", (json.dumps(tags + [tag]),))
    return {"count": len(ids), "changed": ids}


EDITABLE = {"date", "narration", "ref", "debit", "credit", "balance", "payee", "notes"}


def edit(txn_id: int, fields: dict) -> dict:
    con = db.connect()
    row = con.execute("SELECT * FROM transactions WHERE id=?", (txn_id,)).fetchone()
    if not row:
        raise UserError("That transaction no longer exists.")
    upd = {}
    for k, v in fields.items():
        if k not in EDITABLE:
            continue
        if k in ("debit", "credit"):
            v = abs(paise(v))
        elif k == "balance":
            v = None if v in (None, "") else paise(v)
        elif k == "date":
            from .parsers import parse_date
            iso = parse_date(v)
            if not iso:
                raise UserError("Date not recognised. Use DD-MM-YYYY.")
            v = iso
        elif k == "payee":
            v = str(v).strip().upper()[:80] or row["payee"]
        else:
            v = str(v)[:500]
        upd[k] = v
    if upd.get("debit", row["debit"]) and upd.get("credit", row["credit"]):
        raise UserError("A transaction can't have both a debit and a credit.")
    if not upd:
        return {"count": 0, "changed": []}
    label = "note" if set(upd) == {"notes"} else "edit transaction"
    with db.batch(label) as b:
        b.touch("transactions", txn_id)
        con.execute(f"UPDATE transactions SET {','.join(k + '=?' for k in upd)} WHERE id=?", [*upd.values(), txn_id])
        changed = [txn_id]
        if {"debit", "credit", "balance", "date"} & set(upd):
            changed += _recheck_balances(con, b, row["account"])
    return {"count": 1, "changed": sorted(set(changed))}


def _recheck_balances(con, b, account) -> list[int]:
    """Re-run the running-balance check (per statement, in statement order) after an edit."""
    imports = con.execute("SELECT DISTINCT i.id, i.opening FROM imports i JOIN transactions t ON t.import_id=i.id WHERE t.account=?",
                          (account,)).fetchall()
    changed = []
    for imp in imports:
        prev = imp["opening"]
        for r in con.execute("SELECT id, debit, credit, balance, flags FROM transactions WHERE import_id=? ORDER BY seq, id",
                             (imp["id"],)).fetchall():
            bad = r["balance"] is not None and prev is not None and prev - r["debit"] + r["credit"] != r["balance"]
            flags = json.loads(r["flags"])
            if bad != ("balance" in flags):
                flags = [f for f in flags if f != "balance"] + (["balance"] if bad else [])
                b.touch("transactions", r["id"])
                con.execute("UPDATE transactions SET flags=? WHERE id=?", (json.dumps(flags), r["id"]))
                changed.append(r["id"])
            prev = r["balance"] if r["balance"] is not None else (prev - r["debit"] + r["credit"] if prev is not None else None)
    return changed


def set_excluded(ids, excluded: bool) -> dict:
    con = db.connect()
    ids = _ids(ids)
    with db.batch("exclude" if excluded else "include") as b:
        b.touch_many("transactions", ids)
        for i in ids:
            r = con.execute("SELECT flags FROM transactions WHERE id=?", (i,)).fetchone()
            flags = [f for f in json.loads(r["flags"]) if not (excluded and f == "duplicate")]
            con.execute("UPDATE transactions SET excluded=?, flags=? WHERE id=?", (1 if excluded else 0, json.dumps(flags), i))
    return {"count": len(ids), "changed": ids}


def resolve_flag(txn_id: int, flag: str) -> dict:
    con = db.connect()
    r = con.execute("SELECT flags FROM transactions WHERE id=?", (txn_id,)).fetchone()
    if not r:
        raise UserError("That transaction no longer exists.")
    with db.batch("clear flag") as b:
        b.touch("transactions", txn_id)
        con.execute("UPDATE transactions SET flags=? WHERE id=?", (json.dumps([f for f in json.loads(r["flags"]) if f != flag]), txn_id))
    return {"count": 1, "changed": [txn_id]}


# ================================================================= categories
def _key(key: str, con, exclude_id=None) -> str:
    key = (key or "").strip().upper()[:1]
    if key and not key.isalpha():
        raise UserError("Shortcut must be a letter A–Z.")
    return key


def add_category(name: str, type_: str = "expense", key: str = "") -> dict:
    con = db.connect()
    name = (name or "").strip()[:60]
    if not name:
        raise UserError("Category name is empty.")
    if type_ not in TYPES:
        raise UserError("Unknown category type.")
    if con.execute("SELECT 1 FROM categories WHERE name=? COLLATE NOCASE", (name,)).fetchone():
        raise UserError(f"“{name}” already exists.")
    key = _key(key, con)
    with db.batch(f"add category {name}") as b:
        if key:
            for r in con.execute("SELECT id FROM categories WHERE key=?", (key,)).fetchall():
                b.touch("categories", r["id"])
                con.execute("UPDATE categories SET key='' WHERE id=?", (r["id"],))
        sort = con.execute("SELECT COALESCE(MAX(sort),0)+1 FROM categories").fetchone()[0]
        c = con.execute("INSERT INTO categories(name, type, key, sort) VALUES (?,?,?,?)", (name, type_, key, sort))
        b.inserted("categories", c.lastrowid)
    return dict(con.execute("SELECT * FROM categories WHERE id=?", (c.lastrowid,)).fetchone())


def update_category(cid: int, name=None, type_=None, key=None) -> None:
    con = db.connect()
    c = con.execute("SELECT * FROM categories WHERE id=?", (cid,)).fetchone()
    if not c:
        raise UserError("That category no longer exists.")
    with db.batch(f"edit category {c['name']}") as b:
        b.touch("categories", cid)
        if name is not None:
            name = name.strip()[:60]
            if not name:
                raise UserError("Category name is empty.")
            if con.execute("SELECT 1 FROM categories WHERE name=? COLLATE NOCASE AND id!=?", (name, cid)).fetchone():
                raise UserError(f"“{name}” already exists. Use Merge to combine them.")
            con.execute("UPDATE categories SET name=? WHERE id=?", (name, cid))
        if type_ is not None:
            if type_ not in TYPES:
                raise UserError("Unknown category type.")
            con.execute("UPDATE categories SET type=? WHERE id=?", (type_, cid))
        if key is not None:
            key = _key(key, con)
            if key:
                for r in con.execute("SELECT id FROM categories WHERE key=? AND id!=?", (key, cid)).fetchall():
                    b.touch("categories", r["id"])
                    con.execute("UPDATE categories SET key='' WHERE id=?", (r["id"],))
            con.execute("UPDATE categories SET key=? WHERE id=?", (key, cid))


def merge_categories(from_id: int, to_id: int) -> dict:
    con = db.connect()
    if from_id == to_id:
        raise UserError("Choose a different category to merge into.")
    a = con.execute("SELECT * FROM categories WHERE id=?", (from_id,)).fetchone()
    t = con.execute("SELECT * FROM categories WHERE id=?", (to_id,)).fetchone()
    if not a or not t:
        raise UserError("Category not found.")
    with db.batch(f"merge {a['name']} into {t['name']}") as b:
        tx = [r["id"] for r in con.execute("SELECT id FROM transactions WHERE category_id=?", (from_id,))]
        b.touch_many("transactions", tx)
        con.execute("UPDATE transactions SET category_id=? WHERE category_id=?", (to_id, from_id))
        for r in con.execute("SELECT id, match, value FROM rules WHERE category_id=?", (from_id,)).fetchall():
            b.touch("rules", r["id"])
            con.execute("UPDATE rules SET category_id=? WHERE id=?", (to_id, r["id"]))
        b.touch("categories", from_id)
        if a["slug"] and not t["slug"]:
            b.touch("categories", to_id)
            con.execute("UPDATE categories SET slug=? WHERE id=?", (a["slug"], to_id))
        con.execute("DELETE FROM categories WHERE id=?", (from_id,))
    return {"moved": len(tx), "into": t["name"]}


def delete_category(cid: int) -> None:
    con = db.connect()
    c = con.execute("SELECT * FROM categories WHERE id=?", (cid,)).fetchone()
    if not c:
        raise UserError("That category no longer exists.")
    if con.execute("SELECT 1 FROM transactions WHERE category_id=? LIMIT 1", (cid,)).fetchone():
        raise UserError(f"“{c['name']}” is used by transactions. Merge it into another category instead.")
    with db.batch(f"delete category {c['name']}") as b:
        for r in con.execute("SELECT id FROM rules WHERE category_id=?", (cid,)).fetchall():
            b.touch("rules", r["id"])
        con.execute("DELETE FROM rules WHERE category_id=?", (cid,))
        b.touch("categories", cid)
        con.execute("DELETE FROM categories WHERE id=?", (cid,))


# ================================================================= rules
def add_rule(match: str, value: str, category_id: int, apply_now: bool = True) -> dict:
    con = db.connect()
    value = (value or "").strip()
    if match not in ("payee", "keyword") or len(value) < 2:
        raise UserError("A rule needs a payee or a keyword of at least 2 characters.")
    if match == "payee":
        value = value.upper()
    with db.batch(f"add rule {value}") as b:
        ex = con.execute("SELECT id FROM rules WHERE match=? AND value=?", (match, value)).fetchone()
        if ex:
            b.touch("rules", ex["id"])
            con.execute("UPDATE rules SET category_id=? WHERE id=?", (category_id, ex["id"]))
        else:
            c = con.execute("INSERT INTO rules(match, value, category_id) VALUES (?,?,?)", (match, value, category_id))
            b.inserted("rules", c.lastrowid)
        n = _reapply(con, b) if apply_now else 0
    return {"applied": n}


def delete_rule(rule_id: int) -> None:
    con = db.connect()
    with db.batch("remove rule") as b:
        b.touch("rules", rule_id)
        con.execute("DELETE FROM rules WHERE id=?", (rule_id,))


def reapply_rules() -> dict:
    con = db.connect()
    with db.batch("re-apply rules") as b:
        n = _reapply(con, b)
    return {"applied": n}


def _reapply(con, b) -> int:
    """Re-categorise transactions you haven't reviewed yet using the current rules and dictionary."""
    cz = Categoriser(con)
    n = 0
    for r in con.execute("SELECT id, payee, narration, debit, credit, category_id FROM transactions WHERE status!='reviewed' AND excluded=0").fetchall():
        cid, source, conf, rid, nature = cz.categorise(r["payee"], r["narration"], r["debit"], r["credit"])
        if cid and cid != r["category_id"]:
            b.touch("transactions", r["id"])
            con.execute("UPDATE transactions SET category_id=?, status='auto', source=?, confidence=? WHERE id=?", (cid, source, conf, r["id"]))
            n += 1
    return n


# ================================================================= settings
def save_settings(columns=None, tags=None) -> None:
    con = db.connect()
    with db.batch("settings") as b:
        if columns is not None:
            cols = [c for c in columns if c in ALL_COLUMNS]
            if not cols:
                raise UserError("Choose at least one column.")
            b.touch("settings", "columns")
            con.execute("UPDATE settings SET value=? WHERE key='columns'", (json.dumps(cols),))
        if tags is not None:
            b.touch("settings", "tags")
            con.execute("UPDATE settings SET value=? WHERE key='tags'", (json.dumps([t.strip()[:40] for t in tags if t.strip()]),))


# ================================================================= export
def _fy(iso: str) -> str:
    y, m = int(iso[:4]), int(iso[5:7])
    s = y if m >= 4 else y - 1
    return f"FY {s}-{str(s + 1)[2:]}"


def export_rows(scope="new", include_unreviewed=False, date_from=None, date_to=None, account=None) -> list[dict]:
    con = db.connect()
    where, params = ["t.excluded=0"], []
    if not include_unreviewed:
        where.append("t.status='reviewed'")
    if scope == "new":
        where.append("t.exported_at IS NULL")
    if date_from:
        where.append("t.date>=?"); params.append(date_from)
    if date_to:
        where.append("t.date<=?"); params.append(date_to)
    if account:
        where.append("t.account=?"); params.append(account)
    rows = con.execute(f"""SELECT t.*, c.name AS category, i.file_name FROM transactions t
        LEFT JOIN categories c ON c.id=t.category_id LEFT JOIN imports i ON i.id=t.import_id
        WHERE {' AND '.join(where)} ORDER BY t.date, t.account, t.seq, t.id""", params).fetchall()
    out = []
    for r in rows:
        d = dt.date.fromisoformat(r["date"])
        amount = r["debit"] - r["credit"]           # your convention: debit (expense) +, credit (income) −
        out.append({
            "_id": r["id"], "Date": d.strftime("%d-%m-%Y"), "_date": d, "Account": r["account"], "Payee": r["payee"],
            "Narration": r["narration"], "Reference": r["ref"], "Category": r["category"] or "", "Nature": r["nature"],
            "Tags": ", ".join(json.loads(r["tags"])), "Amount": rupees(amount), "Debit": rupees(r["debit"]) or None,
            "Credit": rupees(r["credit"]) or None, "Balance": rupees(r["balance"]), "Notes": r["notes"],
            "Month": d.strftime("%b-%Y"), "Financial Year": _fy(r["date"]), "Source File": r["file_name"] or "",
        })
    return out


def public_rows(rows: list[dict], columns: list[str]) -> list[list]:
    return [[r[c] for c in columns] for r in rows]


def to_xlsx(rows: list[dict], columns: list[str]) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(columns)
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="0F172A")
    for c in ws[1]:
        c.font, c.fill, c.alignment = head, fill, Alignment(vertical="center")
    for r in rows:
        ws.append([r["_date"] if c == "Date" else r[c] for c in columns])
    widths = {"Date": 12, "Account": 20, "Payee": 26, "Narration": 50, "Reference": 22, "Category": 20, "Nature": 12,
              "Tags": 18, "Amount": 14, "Debit": 14, "Credit": 14, "Balance": 15, "Notes": 30, "Month": 10,
              "Financial Year": 13, "Source File": 28}
    for i, c in enumerate(columns, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(c, 14)
        for cell in ws.iter_cols(min_col=i, max_col=i, min_row=2):
            for x in cell:
                if c == "Date":
                    x.number_format = "DD-MM-YYYY"
                elif c in ("Amount", "Debit", "Credit", "Balance"):
                    x.number_format = "#,##0.00;-#,##0.00"
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


MONEY_COLUMNS = {"Amount", "Debit", "Credit", "Balance"}


def _text(col: str, v) -> str:
    if v is None:
        return ""
    if col in MONEY_COLUMNS and isinstance(v, (int, float)):
        return f"{v:.2f}"
    return str(v)


def to_csv(rows: list[dict], columns: list[str]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(columns)
    for r in rows:
        w.writerow([_text(c, r[c]) for c in columns])
    return ("﻿" + buf.getvalue()).encode("utf-8")


def to_tsv(rows: list[dict], columns: list[str]) -> str:
    def cell(c, v):
        return _text(c, v).replace("\t", " ").replace("\r", " ").replace("\n", " ")
    return "\r\n".join(["\t".join(columns)] + ["\t".join(cell(c, r[c]) for c in columns) for r in rows])


def mark_exported(ids, count: int) -> None:
    con = db.connect()
    ids = _ids(ids)
    now = dt.datetime.now().strftime("%d %b %Y, %H:%M")
    with db.batch("export") as b:
        b.touch_many("transactions", ids)
        if ids:
            con.execute(f"UPDATE transactions SET exported_at=? WHERE id IN ({_q(len(ids))})", [now, *ids])
        b.touch("settings", "last_export")
        con.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('last_export', ?)", (json.dumps({"at": now, "count": count}),))


# ================================================================= new session
SESSION_TABLES = ("analysis_rows", "analysis_files", "transactions", "imports", "undo_log")


def new_session() -> dict:
    """Start an empty session: categories and rules stay; transactions, statements, Analyse uploads,
    export history and undo steps are erased, and the file is compacted so nothing old remains on disk."""
    con = db.connect()
    with db._lock:
        n = con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        for t in SESSION_TABLES:
            con.execute(f"DELETE FROM {t}")
        con.execute("UPDATE settings SET value='null' WHERE key='last_export'")
        con.commit()
        con.execute("VACUUM")
        con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    safety = db.DATA_DIR / "before-restore.db"     # the copy of an older session kept by Restore
    if safety.exists():
        safety.unlink()
    return {"removed": n}

