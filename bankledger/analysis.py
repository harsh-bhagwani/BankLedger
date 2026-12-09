"""Analyse: read exported workbooks (or the ledger) and work out month / year / till-date figures.

Rules only, no AI. Amounts follow the export convention: positive = spent, negative = received.
Uploaded rows live in their own tables and never touch the ledger.
"""
from __future__ import annotations

import calendar
import datetime as dt
import hashlib
import io
import re
from collections import Counter, defaultdict

from . import db, genz
from .parsers.common import parse_amount, parse_date
from .parsers.tabular import _rows_csv, _rows_xls
from .services import UserError

COLS = {
    "date": ("date", "txn date", "transaction date", "tran date", "value date", "posting date"),
    "amount": ("amount", "amount (inr)", "amount (₹)", "amount (rs.)"),
    "debit": ("debit", "debits", "withdrawal", "withdrawals", "debit amount", "withdrawal amt.", "withdrawal amount"),
    "credit": ("credit", "credits", "deposit", "deposits", "credit amount", "deposit amt.", "deposit amount"),
    "payee": ("payee", "merchant", "party", "paid to"),
    "narration": ("narration", "description", "particulars", "remarks", "details", "transaction remarks"),
    "category": ("category",),
    "nature": ("nature",),
    "account": ("account", "bank account", "account name"),
}
SMALL = 10_000          # ₹100 in paise: "small UPI" spends
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def rs(p) -> float:
    return round((p or 0) / 100, 2)


def month_label(ym: str) -> str:
    return f"{MONTHS[int(ym[5:7]) - 1]} {ym[:4]}"


# ================================================================= reading files
def _norm(c) -> str:
    return re.sub(r"\s+", " ", str(c or "")).strip().lower()


def _header(row) -> dict | None:
    norm = [_norm(c) for c in row]
    found: dict[str, int] = {}
    for field, names in COLS.items():
        for i, c in enumerate(norm):
            if i in found.values() or not c:
                continue
            if c in names or any(c.startswith(n + " ") or c.startswith(n + "(") for n in names):
                found[field] = i
                break
    if "date" in found and ("amount" in found or ("debit" in found and "credit" in found)):
        return found
    return None


def _sheets(name: str, data: bytes) -> list[list[list]]:
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if data[:2] == b"PK":
        import openpyxl
        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise UserError("This Excel file couldn't be opened. If it has a password, remove it in Excel first.")
        return [[list(r) for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets]
    if ext == "xls":
        return [_rows_xls(data)]
    if ext in ("csv", "txt", "tsv") or ext == "":
        return [_rows_csv(data)]
    raise UserError("Upload an Excel (.xlsx) or CSV file exported from BankLedger.")


def read_rows(name: str, data: bytes) -> list[dict]:
    if not data:
        raise UserError("That file is empty.")
    for rows in _sheets(name, data):
        for i, r in enumerate(rows[:40]):
            m = _header(r)
            if m:
                return _extract(rows[i + 1:], m)
    raise UserError("Couldn't find Date and Amount columns. Upload a file exported from BankLedger "
                    "(Excel or CSV), or any sheet with Date and Amount (or Debit and Credit) columns.")


def _extract(rows, m) -> list[dict]:
    out = []
    for r in rows:
        def g(f):
            i = m.get(f)
            return r[i] if i is not None and i < len(r) else None
        d = parse_date(g("date"))
        if not d:
            continue
        if "amount" in m:
            a, side = parse_amount(g("amount"))
            if a is None:
                continue
            if side == "cr":
                a = -abs(a)
        else:
            dr, _ = parse_amount(g("debit"))
            cr, _ = parse_amount(g("credit"))
            if not dr and not cr:
                continue
            a = abs(dr or 0) - abs(cr or 0)
        if a == 0:
            continue
        txt = lambda f, n: re.sub(r"\s+", " ", str(g(f) or "")).strip()[:n]
        out.append({"date": d, "amount": a, "payee": txt("payee", 80).upper(), "narration": txt("narration", 200),
                    "category": txt("category", 60), "nature": txt("nature", 20), "account": txt("account", 60)})
    return out


def upload(name: str, data: bytes) -> dict:
    rows = read_rows(name, data)
    if not rows:
        raise UserError("No transactions found in that file.")
    con = db.connect()
    with db._lock:
        fid = con.execute("INSERT INTO analysis_files(name, rows) VALUES (?, ?)", (name[:120], len(rows))).lastrowid
        occ, added = Counter(), 0
        for r in rows:
            # the n-th identical row of a file matches the n-th identical row of an overlapping file
            key = f"{r['date']}|{r['amount']}|{(r['payee'] or r['narration']).upper()}|{r['account'].upper()}"
            occ[key] += 1
            fp = hashlib.sha1(f"{key}#{occ[key]}".encode()).hexdigest()
            cur = con.execute("INSERT OR IGNORE INTO analysis_rows(file_id, date, account, payee, narration, category, nature, amount, fp)"
                              " VALUES (?,?,?,?,?,?,?,?,?)", (fid, r["date"], r["account"], r["payee"], r["narration"],
                                                              r["category"], r["nature"], r["amount"], fp))
            added += cur.rowcount
        if added:
            con.execute("UPDATE analysis_files SET added=? WHERE id=?", (added, fid))
        else:
            con.execute("DELETE FROM analysis_files WHERE id=?", (fid,))
        con.commit()
    dates = sorted(r["date"] for r in rows)
    return {"file": name, "rows": len(rows), "added": added, "skipped": len(rows) - added, "from": dates[0], "to": dates[-1]}


def files() -> list[dict]:
    return [dict(r) for r in db.connect().execute("SELECT * FROM analysis_files ORDER BY id")]


def clear() -> None:
    con = db.connect()
    with db._lock:
        con.execute("DELETE FROM analysis_rows")
        con.execute("DELETE FROM analysis_files")
        con.commit()


# ================================================================= loading rows
def load(source: str) -> list[dict]:
    con = db.connect()
    cats = {r["name"].lower(): (r["type"], r["slug"] or db.slugify(r["name"])) for r in con.execute("SELECT name, type, slug FROM categories")}
    if source == "ledger":
        raw = [dict(r) for r in con.execute(
            """SELECT t.date, t.account, t.payee, t.narration, COALESCE(c.name, '') AS category, t.nature,
                      t.debit - t.credit AS amount FROM transactions t LEFT JOIN categories c ON c.id = t.category_id
               WHERE t.excluded = 0 AND t.debit - t.credit != 0""")]
    else:
        raw = [dict(r) for r in con.execute("SELECT date, account, payee, narration, category, nature, amount FROM analysis_rows")]
    out = []
    for r in raw:
        name = r["category"] or ""
        ctype, slug = cats.get(name.lower(), (None, db.slugify(name) if name else "uncategorised"))
        low = name.lower()
        moved = ctype == "transfer" or "self transfer" in low or "own account" in low
        inv = r["amount"] > 0 and (ctype == "investment" or "invest" in low or slug.startswith("investments"))
        out.append({**r, "category": name or "Uncategorised", "slug": slug, "ctype": ctype, "moved": moved, "inv": inv,
                    "who": r["payee"] or (r["narration"][:28].upper() if r["narration"] else "UNKNOWN")})
    out.sort(key=lambda r: r["date"])
    return out


# ================================================================= figures
def _figures(rows) -> dict:
    live = [r for r in rows if not r["moved"]]
    received = sum(-r["amount"] for r in live if r["amount"] < 0)
    spent = sum(r["amount"] for r in live if r["amount"] > 0 and not r["inv"])
    invested = sum(r["amount"] for r in live if r["inv"])
    n_spend = sum(1 for r in live if r["amount"] > 0 and not r["inv"])
    saved = received - spent
    return {"received": received, "spent": spent, "invested": invested, "saved": saved,
            "left": received - spent - invested, "rate": round(saved / received * 100) if received else None,
            "n": len(live), "n_spend": n_spend, "avg_spend": spent // n_spend if n_spend else 0,
            "moved": sum(abs(r["amount"]) for r in rows if r["moved"])}


def _shift_month(ym: str, k: int) -> str:
    y, m = int(ym[:4]), int(ym[5:7]) - 1 + k
    return f"{y + m // 12:04d}-{m % 12 + 1:02d}"


def _months_between(a: str, b: str) -> list[str]:
    out, cur = [], a
    while cur <= b:
        out.append(cur)
        cur = _shift_month(cur, 1)
    return out


def compute(rows: list[dict], view: str = "month", period: str | None = None) -> dict:
    if not rows:
        return {"empty": True}
    months = sorted({r["date"][:7] for r in rows})
    years = sorted({r["date"][:4] for r in rows})
    first, last = dt.date.fromisoformat(rows[0]["date"]), dt.date.fromisoformat(rows[-1]["date"])
    if view == "year":
        period = period if period in years else years[-1]
        sel = [r for r in rows if r["date"].startswith(period)]
        prev_p = str(int(period) - 1)
        prev = [r for r in rows if r["date"].startswith(prev_p)] if prev_p in years else None
        label, prev_label = period, prev_p
        start = max(dt.date(int(period), 1, 1), first)
        end = min(dt.date(int(period), 12, 31), last)
        series_months = _months_between(max(f"{period}-01", months[0]), min(f"{period}-12", months[-1]))
    elif view == "all":
        view, period, sel, prev, label, prev_label = "all", "", rows, None, "Till date", None
        start, end = first, last
        series_months = _months_between(months[0], months[-1])
    else:
        view = "month"
        period = period if period in months else months[-1]
        sel = [r for r in rows if r["date"].startswith(period)]
        prev_p = _shift_month(period, -1)
        prev = [r for r in rows if r["date"].startswith(prev_p)] if prev_p in months else None
        label, prev_label = month_label(period), month_label(prev_p)
        y, m = int(period[:4]), int(period[5:7])
        start = dt.date(y, m, 1)
        end = min(dt.date(y, m, calendar.monthrange(y, m)[1]), max(last, start))
        series_months = []

    fig = _figures(sel)
    pfig = _figures(prev) if prev else None
    live = [r for r in sel if not r["moved"]]
    spends = [r for r in live if r["amount"] > 0 and not r["inv"]]
    outs = [r for r in live if r["amount"] > 0]

    # where it went / came from
    by_cat = defaultdict(lambda: [0, 0, None, ""])
    for r in outs:
        c = by_cat[r["category"]]
        c[0] += r["amount"]; c[1] += 1; c[2] = r["ctype"]; c[3] = r["slug"]
    out_total = sum(v[0] for v in by_cat.values())
    categories = sorted(({"name": k, "amount": v[0], "count": v[1], "type": v[2] or "expense", "slug": v[3],
                          "share": round(v[0] / out_total * 100, 1) if out_total else 0} for k, v in by_cat.items()),
                        key=lambda c: -c["amount"])
    inc = defaultdict(lambda: [0, 0])
    for r in live:
        if r["amount"] < 0:
            inc[r["category"]][0] += -r["amount"]; inc[r["category"]][1] += 1
    income = sorted(({"name": k, "amount": v[0], "count": v[1]} for k, v in inc.items()), key=lambda c: -c["amount"])

    by_who = defaultdict(lambda: [0, 0, ""])
    for r in spends:
        w = by_who[r["who"]]
        w[0] += r["amount"]; w[1] += 1; w[2] = r["category"]
    payees = sorted(({"name": k, "amount": v[0], "count": v[1], "category": v[2]} for k, v in by_who.items()), key=lambda p: -p["amount"])
    frequent = max(payees, key=lambda p: (p["count"], p["amount"]), default=None)
    biggest = [{"date": r["date"], "payee": r["who"], "category": r["category"], "amount": r["amount"]}
               for r in sorted(spends, key=lambda r: -r["amount"])[:5]]
    nature = defaultdict(int)
    for r in spends:
        nature["Exceptional" if r["nature"] == "Exceptional" else "Regular"] += r["amount"]

    # days: calendar, weekday pattern, no-spend days
    days = [start + dt.timedelta(d) for d in range((end - start).days + 1)] if end >= start else []
    per_day = defaultdict(int)
    for r in spends:
        per_day[r["date"]] += r["amount"]
    no_spend = [d for d in days if not per_day.get(d.isoformat())]
    streak = best_streak = 0
    for d in days:
        streak = streak + 1 if not per_day.get(d.isoformat()) else 0
        best_streak = max(best_streak, streak)
    wd_sum, wd_days = [0] * 7, [0] * 7
    for d in days:
        wd_days[d.weekday()] += 1
        wd_sum[d.weekday()] += per_day.get(d.isoformat(), 0)
    weekday = [{"day": WEEKDAYS[i], "amount": wd_sum[i], "avg": wd_sum[i] // wd_days[i] if wd_days[i] else 0} for i in range(7)]
    we_days, wk_days = wd_days[5] + wd_days[6], sum(wd_days[:5])
    we_avg = (wd_sum[5] + wd_sum[6]) / we_days if we_days else 0
    wk_avg = sum(wd_sum[:5]) / wk_days if wk_days else 0
    small = [r for r in spends if r["amount"] < SMALL]
    daily = [{"date": d.isoformat(), "amount": per_day.get(d.isoformat(), 0)} for d in days] if view == "month" else []
    late_share = None
    if view == "month" and fig["spent"] and end.day >= 28:
        late_share = round(sum(a for k, a in per_day.items() if int(k[8:10]) >= 24) / fig["spent"] * 100)

    # money in and how long it lasted (month view): the biggest credit, and the day spending caught up with it
    salary = None
    if view == "month":
        credits = sorted((r for r in live if r["amount"] < 0), key=lambda r: r["amount"])
        if credits and -credits[0]["amount"] >= 0.4 * fig["received"]:
            big = credits[0]; run = 0; gone = None
            for r in spends:
                if r["date"] >= big["date"]:
                    run += r["amount"]
                    if run >= -big["amount"]:
                        gone = r["date"]; break
            salary = {"date": big["date"], "amount": -big["amount"], "from": big["who"], "gone": gone,
                      "days": (dt.date.fromisoformat(gone) - dt.date.fromisoformat(big["date"])).days if gone else None}

    # month series and running savings
    series = []
    if series_months:
        by_m = defaultdict(list)
        for r in rows:
            by_m[r["date"][:7]].append(r)
        run = 0
        for ym in series_months:
            f = _figures(by_m.get(ym, []))
            run += f["saved"]
            series.append({"month": ym, "label": month_label(ym), "received": f["received"], "spent": f["spent"],
                           "invested": f["invested"], "saved": f["saved"], "cumulative": run})

    # recurring & subscriptions: subscription category, or same payee in 2+ months at a similar amount
    hist = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r["amount"] > 0 and not r["moved"] and not r["inv"]:
            hist[r["who"]][r["date"][:7]].append(r["amount"])
    subs = []
    for w in {r["who"] for r in spends}:
        mon = hist[w]
        amts = [max(v) for v in mon.values()]
        is_sub = any(r["who"] == w and r["slug"] == "subscriptions" for r in spends)
        steady = len(mon) >= 2 and max(amts) and (max(amts) - min(amts)) / max(amts) <= 0.15
        if (is_sub or steady) and w not in ("ATM WITHDRAWAL", "UNKNOWN", "BANK CHARGES"):
            avg = sum(amts) // len(amts)
            subs.append({"payee": w, "avg": avg, "months": len(mon), "yearly": avg * 12,
                         "category": next(r["category"] for r in spends if r["who"] == w)})
    subs.sort(key=lambda s: -s["avg"])
    subs_monthly = sum(s["avg"] for s in subs)

    # comparisons with the previous period
    delta = None
    if pfig:
        pct = lambda a, b: round((a - b) / b * 100) if b else None
        pc = defaultdict(int)
        for r in prev:
            if r["amount"] > 0 and not r["moved"] and not r["inv"]:
                pc[r["category"]] += r["amount"]
        moves = sorted(((c["name"], c["amount"] - pc.get(c["name"], 0)) for c in categories if c["type"] != "investment"), key=lambda x: -x[1])
        delta = {"spent": pct(fig["spent"], pfig["spent"]), "received": pct(fig["received"], pfig["received"]),
                 "saved": fig["saved"] - pfig["saved"], "spent_diff": fig["spent"] - pfig["spent"],
                 "riser": {"name": moves[0][0], "amount": moves[0][1]} if moves and moves[0][1] > 0 else None}

    wrapped = None
    if view in ("year", "all") and series:
        spend_cats = [c for c in categories if c["type"] != "investment"]
        wd_top = max(weekday, key=lambda w: w["amount"])
        wrapped = {
            "top_category": spend_cats[0] if spend_cats else None,
            "top_payee": payees[0] if payees else None,
            "frequent": frequent,
            "best_month": max(series, key=lambda s: s["saved"]),
            "big_month": max(series, key=lambda s: s["spent"]),
            "biggest": biggest[0] if biggest else None,
            "transactions": fig["n"],
            "avg_month_spend": fig["spent"] // len(series),
            "no_spend_days": len(no_spend),
            "weekday": wd_top["day"] if wd_top["amount"] else None,
        }
    rising = len(series) >= 3 and series[-1]["spent"] > series[-2]["spent"] > series[-3]["spent"]
    delivery = sum(r["amount"] for r in spends if re.search(r"swiggy|zomato|eatsure|dominos|blinkit|zepto|instamart", r["who"], re.I))
    cash = sum(r["amount"] for r in spends if r["who"] == "ATM WITHDRAWAL")
    uncat = sum(c["amount"] for c in categories if c["name"] == "Uncategorised")

    ctx = {"view": view, "period": period, "label": label, "prev_label": prev_label, "fig": fig, "pfig": pfig, "delta": delta,
           "categories": categories, "payees": payees, "frequent": frequent, "biggest": biggest, "days": len(days),
           "no_spend": len(no_spend), "best_streak": best_streak, "we_ratio": round(we_avg / wk_avg, 1) if wk_avg else None,
           "small_n": len(small), "small_sum": sum(r["amount"] for r in small), "subs_monthly": subs_monthly, "subs": subs,
           "late_share": late_share, "salary": salary, "series": series, "rising": rising, "wrapped": wrapped,
           "delivery": delivery, "cash": cash, "uncat": uncat}
    insights = genz.insights(ctx)
    verdict = genz.verdict(ctx)

    money = lambda d, keys: {**d, **{k: rs(d[k]) for k in keys if d.get(k) is not None}}
    return {
        "empty": False, "view": view, "period": period, "label": label, "prev_label": prev_label if pfig else None,
        "periods": {"months": [{"id": m, "label": month_label(m)} for m in months], "years": years},
        "range": {"from": start.isoformat(), "to": end.isoformat(), "first": first.isoformat(), "last": last.isoformat()},
        "figures": money(fig, ["received", "spent", "invested", "saved", "left", "avg_spend", "moved"]),
        "prev": money(pfig, ["received", "spent", "invested", "saved", "left", "avg_spend", "moved"]) if pfig else None,
        "delta": {**delta, "saved": rs(delta["saved"]), "spent_diff": rs(delta["spent_diff"]),
                  "riser": money(delta["riser"], ["amount"]) if delta["riser"] else None} if delta else None,
        "categories": [money(c, ["amount"]) for c in categories],
        "income": [money(c, ["amount"]) for c in income],
        "payees": [money(p, ["amount"]) for p in payees[:8]],
        "biggest": [money(b, ["amount"]) for b in biggest],
        "nature": {k: rs(v) for k, v in nature.items()},
        "weekday": [money(w, ["amount", "avg"]) for w in weekday],
        "daily": [money(d, ["amount"]) for d in daily],
        "no_spend_days": len(no_spend), "best_streak": best_streak, "days": len(days),
        "weekend_ratio": ctx["we_ratio"], "small": {"count": len(small), "amount": rs(ctx["small_sum"])},
        "late_share": late_share, "salary": money(salary, ["amount"]) if salary else None,
        "series": [money(s, ["received", "spent", "invested", "saved", "cumulative"]) for s in series],
        "subs": [money(s, ["avg", "yearly"]) for s in subs[:8]], "subs_monthly": rs(subs_monthly),
        "wrapped": _wrapped_out(wrapped, money) if wrapped else None,
        "insights": insights, "verdict": verdict,
    }


def _wrapped_out(w, money):
    out = dict(w)
    for k in ("top_category", "top_payee", "frequent", "biggest"):
        if out.get(k):
            out[k] = money(out[k], ["amount"])
    for k in ("best_month", "big_month"):
        out[k] = money(out[k], ["received", "spent", "invested", "saved", "cumulative"])
    out["avg_month_spend"] = rs(out["avg_month_spend"])
    return out


def analyse(source: str = "auto", view: str = "month", period: str | None = None) -> dict:
    """source: file (uploaded exports), ledger (BankLedger transactions) or auto (uploads if any, else the ledger)."""
    if source not in ("file", "ledger"):
        source = "file" if db.connect().execute("SELECT 1 FROM analysis_files LIMIT 1").fetchone() else "ledger"
    out = compute(load(source), view, period)
    out["source"] = source
    out["files"] = files()
    out["ledger_rows"] = db.connect().execute("SELECT COUNT(*) FROM transactions WHERE excluded=0").fetchone()[0]
    return out
