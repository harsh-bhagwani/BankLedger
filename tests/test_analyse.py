"""Analyse: totals must tie back to the uploaded file; uploads stay apart from the ledger."""
import json

import pytest

import statements as S
from bankledger import analysis as A
from bankledger import db, genz
from bankledger import services as svc

COLS = ["Date", "Account", "Payee", "Narration", "Category", "Nature", "Amount", "Debit", "Credit"]


def ledger_with_fixtures():
    svc.import_file("hdfc.csv", S.hdfc_csv())
    svc.import_file("icici.xlsx", S.icici_xlsx())
    svc.import_file("sbi.csv", S.sbi_csv())
    return svc.export_rows("all", include_unreviewed=True)


def paise(x):
    return round(x * 100)


def test_totals_tie_to_the_uploaded_file(fresh_db):
    rows = ledger_with_fixtures()
    r = A.upload("export.xlsx", svc.to_xlsx(rows, COLS))
    assert r["rows"] == len(rows) and r["added"] == len(rows)
    file_sum = sum(paise(x["Amount"]) for x in rows)
    stored = A.load("file")
    assert sum(x["amount"] for x in stored) == file_sum

    allv = A.analyse("file", "all")
    f = allv["figures"]
    moved = sum(abs(x["amount"]) for x in stored if x["moved"])
    counted = sum(x["amount"] for x in stored if not x["moved"])
    # spent + invested − received equals the signed total of every counted row
    assert paise(f["spent"]) + paise(f["invested"]) - paise(f["received"]) == counted
    assert paise(f["moved"]) == moved
    assert paise(f["saved"]) == paise(f["received"]) - paise(f["spent"])
    # categories add up to money out, months add up to the till-date view
    assert sum(paise(c["amount"]) for c in allv["categories"]) == paise(f["spent"]) + paise(f["invested"])
    assert sum(paise(m["spent"]) for m in allv["series"]) == paise(f["spent"])
    assert sum(paise(m["received"]) for m in allv["series"]) == paise(f["received"])
    assert allv["series"][-1]["cumulative"] == f["saved"]
    months = [A.analyse("file", "month", m["id"])["figures"] for m in allv["periods"]["months"]]
    assert sum(paise(m["spent"]) for m in months) == paise(f["spent"])
    year = A.analyse("file", "year", allv["periods"]["years"][-1])
    assert year["figures"]["spent"] == f["spent"]          # the fixtures sit in one year


def test_ledger_source_matches_the_export(fresh_db):
    rows = ledger_with_fixtures()
    A.upload("export.csv", svc.to_csv(rows, COLS))
    a, b = A.analyse("file", "all")["figures"], A.analyse("ledger", "all")["figures"]
    assert (a["received"], a["spent"], a["invested"]) == (b["received"], b["spent"], b["invested"])


def test_overlapping_files_count_once_but_true_repeats_stay(fresh_db):
    rows = ledger_with_fixtures()
    A.upload("a.xlsx", svc.to_xlsx(rows, COLS))
    again = A.upload("b.csv", svc.to_csv(rows, COLS))
    assert again["added"] == 0 and again["skipped"] == len(rows)
    assert len(A.files()) == 1                              # a file that added nothing is not listed
    csv = ("Date,Payee,Amount\n01-07-2026,CHAI POINT,20\n01-07-2026,CHAI POINT,20\n").encode()
    assert A.upload("chai.csv", csv)["added"] == 2         # two real coffees on one day
    more = ("Date,Payee,Amount\n01-07-2026,CHAI POINT,20\n01-07-2026,CHAI POINT,20\n01-07-2026,CHAI POINT,20\n").encode()
    assert A.upload("chai2.csv", more)["added"] == 1       # only the third one is new
    A.clear()
    assert A.load("file") == [] and A.files() == []
    assert len(svc.transactions()) > 0                     # the ledger is never touched


def test_debit_credit_columns_and_signs(fresh_db):
    csv = ("Txn Date,Description,Withdrawal Amt.,Deposit Amt.\n"
           "02/03/2026,SALARY MARCH,,50000.00\n05/03/2026,RENT,15000.00,\n06/03/2026,SWIGGY,450.00,\n").encode()
    A.upload("bank.csv", csv)
    f = A.analyse("file", "month", "2026-03")["figures"]
    assert (f["received"], f["spent"], f["saved"], f["rate"]) == (50000.0, 15450.0, 34550.0, 69)


def test_self_transfers_and_investments(fresh_db):
    csv = ("Date,Payee,Category,Amount\n01-05-2026,ACME,Income,-100000\n02-05-2026,MY HDFC,Self Transfers,40000\n"
           "03-05-2026,ZERODHA,Investments & Savings,20000\n04-05-2026,SWIGGY,Food & Dining,5000\n").encode()
    A.upload("x.csv", csv)
    f = A.analyse("file", "month", "2026-05")["figures"]
    assert f["received"] == 100000 and f["spent"] == 5000 and f["invested"] == 20000 and f["moved"] == 40000
    assert f["saved"] == 95000 and f["left"] == 75000 and f["rate"] == 95


def test_rejects_files_without_dates_and_amounts(fresh_db):
    with pytest.raises(svc.UserError):
        A.upload("x.csv", b"Name,Value\nfoo,1\n")
    with pytest.raises(svc.UserError):
        A.upload("x.csv", b"")
    with pytest.raises(svc.UserError):
        A.upload("x.pdf", b"%PDF-1.4")


def test_api(client):
    assert client.get("/api/analyse").json()["empty"] is True           # nothing anywhere yet
    ledger_with_fixtures()
    d = client.get("/api/analyse").json()
    assert d["source"] == "ledger" and not d["empty"]                     # no uploads: the ledger is used
    rows = svc.export_rows("all", include_unreviewed=True)
    r = client.post("/api/analyse/upload", files={"file": ("e.xlsx", svc.to_xlsx(rows, COLS))}).json()
    assert r["added"] == len(rows)
    assert client.get("/api/analyse").json()["source"] == "file"          # uploads exist: they are used
    d = client.get("/api/analyse?source=file&view=month").json()
    assert not d["empty"] and d["view"] == "month" and d["verdict"]["genz"] and len(d["insights"]) <= 6
    assert client.get("/api/analyse?source=ledger&view=year").json()["view"] == "year"
    assert client.post("/api/analyse/upload", files={"file": ("bad.csv", b"a,b\n1,2\n")}).status_code == 400
    assert client.delete("/api/analyse").json()["ok"]
    assert client.get("/api/analyse?source=file").json()["empty"] is True
    assert client.get("/api/analyse").json()["source"] == "ledger"


# ------------------------------------------------------------------ wording
def test_wording_is_stable_unique_and_filled(fresh_db):
    ledger_with_fixtures()
    for view in ("month", "year", "all"):
        a, b = A.analyse("ledger", view), A.analyse("ledger", view)
        assert a["insights"] == b["insights"] and a["verdict"] == b["verdict"]      # same period, same words
        keys = [i["key"] for i in a["insights"]]
        assert len(keys) == len(set(keys))
        for i in a["insights"] + [a["verdict"]]:
            assert "{" not in i["genz"] + i["plain"]
    assert genz.short(85_000_00) == "₹85k" and genz.short(1_26_000_00) == "₹1.3L" and genz.short(2_10_00_000_00) == "₹2.1Cr"
    assert genz.short(450_00) == "₹450"
    assert genz.phrase_count() >= 200


def test_every_pool_formats_with_its_placeholders():
    sample = {"pct": 12, "prev": "May 2026", "diff": "₹1k", "cat": "Food", "amt": "₹2k", "payee": "SWIGGY", "n": 4,
              "x": 1.5, "yearly": "₹24k", "days": 9, "month": "Apr 2026", "share": 30}
    for pool, plain in genz.P.values():
        for line in pool + [plain]:
            line.format(**sample)
    for pool in list(genz.CAT.values()) + [genz.CAT_ANY]:
        for line in pool:
            line.format(**sample)


# ------------------------------------------------------------------ migration
def test_v1_categories_move_to_the_simple_list(fresh_db):
    con = db.connect()
    svc.import_file("hdfc.csv", S.hdfc_csv())
    # rebuild a v1-style database: old categories, natures and tags
    con.execute("INSERT INTO categories(name, type, key, sort, slug) VALUES ('Salary', 'income', 'Y', 90, 'salary')")
    con.execute("INSERT INTO categories(name, type, key, sort, slug) VALUES ('Cash Withdrawal', 'expense', 'X', 91, 'cash-withdrawal')")
    con.execute("INSERT INTO categories(name, type, key, sort, slug) VALUES ('Credit Card Payment', 'transfer', 'K', 92, 'credit-card-payment')")
    con.execute("INSERT INTO categories(name, type, key, sort, slug) VALUES ('Pets', 'expense', 'F', 93, NULL)")
    sal = con.execute("SELECT id FROM categories WHERE slug='salary'").fetchone()[0]
    atm = con.execute("SELECT id FROM categories WHERE slug='cash-withdrawal'").fetchone()[0]
    con.execute("UPDATE categories SET key='' WHERE slug='food-dining'")
    acme = [t for t in svc.transactions() if t["payee"].startswith("ACME")][0]["id"]
    con.execute("UPDATE transactions SET category_id=?, nature='Recurring', tags='[\"Work\"]' WHERE id=?", (sal, acme))
    con.execute("INSERT INTO rules(match, value, category_id) VALUES ('payee', 'ATM WITHDRAWAL', ?)", (atm,))
    con.execute("UPDATE settings SET value=? WHERE key='columns'", (json.dumps(["Date", "Tags", "Amount"]),))
    con.execute("UPDATE settings SET value='1' WHERE key='schema_version'")
    con.commit()

    db.init()
    names = {c["name"]: c for c in svc.categories()}
    assert "Salary" not in names and "Cash Withdrawal" not in names and "Credit Card Payment" not in names
    assert names["Pets"]["key"] == "F" and names["Food & Dining"]["key"] in (None, "")   # your own key wins
    t = svc.get_txns([acme])[0]
    assert t["category_id"] == names["Income"]["id"] and t["nature"] == "Regular" and t["tags"] == []
    assert [r["category_id"] for r in svc.rules() if r["value"] == "ATM WITHDRAWAL"] == [names["Other Expenses"]["id"]]
    assert db.get_setting("columns") == ["Date", "Amount"]
    assert not db.can_undo()
    db.init()                                               # runs once
    assert len(svc.categories()) == len(names)


def test_ping_reports_code_fingerprint(client):
    p = client.get("/api/ping").json()
    assert p["app"].startswith("bankledger") and p["code"] == p["current"] and len(p["code"]) == 12


# ------------------------------------------------------------------ new session
def test_new_session_keeps_categories_and_rules_only(client, fresh_db):
    rows = ledger_with_fixtures()
    A.upload("e.xlsx", svc.to_xlsx(rows, COLS))
    swiggy = [t for t in svc.transactions() if t["payee"] == "SWIGGY"][0]
    svc.categorise([swiggy["id"]], db.connect().execute("SELECT id FROM categories WHERE slug='food-dining'").fetchone()[0])
    svc.mark_exported([swiggy["id"]], 1)
    cats, rules = svc.categories(), svc.rules()
    (fresh_db / "before-restore.db").write_bytes(b"old session")
    backup = client.get("/api/backup").content                    # "Save and start new" downloads this first
    assert backup.startswith(b"SQLite format 3")

    assert client.post("/api/session/new").json()["removed"] == len(rows)
    st = client.get("/api/state").json()
    assert st["txns"] == [] and st["imports"] == [] and st["undo"] is None and st["settings"]["last_export"] is None
    assert [c["name"] for c in st["categories"]] == [c["name"] for c in cats] and len(st["rules"]) == len(rules) > 0
    assert A.files() == [] and A.load("file") == []
    assert not (fresh_db / "before-restore.db").exists()
    # the saved session opens again with Restore
    assert client.post("/api/restore", files={"file": ("s.db", backup)}).json()["ok"]
    assert len(client.get("/api/state").json()["txns"]) == len(rows)
