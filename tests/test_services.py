import csv
import io

import pytest

import statements as S
from bankledger import db
from bankledger import services as svc
from bankledger.categorise import Categoriser
from bankledger.narration import extract_payee


def cat(slug):
    return db.connect().execute("SELECT id FROM categories WHERE slug=?", (slug,)).fetchone()["id"]


def by_payee(payee):
    return [t for t in svc.transactions() if t["payee"] == payee]


# ------------------------------------------------------------------ payees & dictionary
@pytest.mark.parametrize("narration,payee", [
    ("UPI/POOJA DINESH B/BKID/182774834792/Payment from", "POOJA DINESH B"),
    ("UPI-SWIGGY-SWIGGY@ICICI-ICIC0000001-610912345678-ORDER", "SWIGGY"),
    ("UPI/612312345678/Blinkit/blinkit@axis/Order", "BLINKIT"),
    ("NEFT CR-HDFC0000001-ACME TECHNOLOGIES PVT LTD-SALARY APR", "ACME TECHNOLOGIES PVT LTD"),
    ("IMPS-610512345678-RAHUL SHARMA-SBIN-XXXXXXXX1234-", "RAHUL SHARMA"),
    ("ATW-416021XXXXXX1234-S1ANMU12-MUMBAI", "ATM WITHDRAWAL"),
    ("POS 416021XXXXXX1234 BIG BAZAAR MUMBAI", "BIG BAZAAR MUMBAI"),
    ("ACH D- TP ACH ICICI PRU-1234567", "ICICI PRU"),
    ("BIL/ONL/001234567890/AIRTEL/postpaid", "AIRTEL"),
    ("TO TRANSFER-UPI/DR/615312345678/UBER INDIA/uber@icici", "UBER"),
    ("BY TRANSFER-NEFT*HDFC0000001*N123456789012*ACME TECHNOLOGIES*SALARY", "ACME TECHNOLOGIES"),
    ("CREDIT INTEREST CAPITALISED", "INTEREST"),
    ("", "UNKNOWN"),
])
def test_extract_payee(narration, payee):
    assert extract_payee(narration) == payee


def test_dictionary_respects_direction(fresh_db):
    cz = Categoriser(db.connect())
    assert cz.categorise("SWIGGY", "UPI-SWIGGY-ORDER", 45000, 0)[0] == cat("food-dining")
    assert cz.categorise("SWIGGY", "UPI-SWIGGY-REFUND", 0, 45000)[0] == cat("refunds-reimbursements")
    cid, source, _, _, nature = cz.categorise("NETFLIX", "UPI-NETFLIX-AUTOPAY", 64900, 0)
    assert cid == cat("subscriptions") and source == "dictionary" and nature is None
    assert cz.categorise("ACME", "NEFT CR-ACME-SALARY APR", 0, 8_500_000)[0] == cat("income")
    assert cz.categorise("RAHUL SHARMA", "IMPS-RAHUL SHARMA", 100000, 0)[0] is None


# ------------------------------------------------------------------ import, reconciliation, duplicates
def test_import_reconciles_and_autocategorises(fresh_db):
    r = svc.import_file("hdfc.csv", S.hdfc_csv())
    assert r["status"] == "ok" and r["added"] == 8
    assert r["checks"]["row_mismatches"] == 0 and r["checks"]["total_ok"] is True
    assert r["opening"] == 10_000.00 and r["closing"] == 82_765.50
    t = {x["payee"]: x for x in svc.transactions()}
    assert t["SWIGGY"]["category_id"] == cat("food-dining") and t["SWIGGY"]["status"] == "auto"
    assert t["ATM WITHDRAWAL"]["category_id"] == cat("other-expenses")
    assert t["ICICI PRU"]["category_id"] == cat("bills-utilities")
    assert t["INTEREST"]["category_id"] == cat("income")
    assert t["RAHUL SHARMA"]["category_id"] == cat("bills-utilities")   # from the wrapped line "RENT SHARE APRIL"
    assert t["BIG BAZAAR MUMBAI"]["status"] == "pending"


def test_same_file_twice_and_overlapping_statement(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    assert svc.import_file("hdfc.csv", S.hdfc_csv())["status"] == "already"
    forced = svc.import_file("hdfc.csv", S.hdfc_csv(), force=True)
    assert forced["status"] == "all_duplicates" and forced["checks"]["skipped_dups"] == 8
    assert len(svc.list_imports()) == 1
    # a statement that overlaps the first one by 3 rows adds only the 2 new rows
    extra = [("01/05/26", "UPI-ZOMATO-ZOMATO@HDFC-HDFC0000001-612112345678-ORDER", "0000612112345678", "01/05/26", "300.00", "", "82,465.50"),
             ("02/05/26", "UPI-ZEPTO-ZEPTO@AXIS-UTIB0000001-612212345678-ORDER", "0000612212345678", "02/05/26", "500.00", "", "81,965.50")]
    r = svc.import_file("hdfc-may.csv", S.hdfc_csv(S.HDFC_ROWS[-3:] + extra))
    assert r["added"] == 2 and r["checks"]["skipped_dups"] == 2
    assert len(svc.transactions()) == 10


def test_balance_mismatch_is_flagged(fresh_db):
    r = svc.import_file("bad.csv", S.mismatch_csv())
    assert r["checks"]["row_mismatches"] >= 1
    flagged = [t for t in svc.transactions() if "balance" in t["flags"]]
    assert flagged and flagged[0]["payee"] == "ICICI PRU"


def test_newest_first_import_and_multiple_accounts(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    svc.import_file("icici.xlsx", S.icici_xlsx())
    accounts = {t["account"] for t in svc.transactions()}
    assert len(accounts) == 2
    assert svc.import_file("icici.xlsx", S.icici_xlsx())["status"] == "already"


# ------------------------------------------------------------------ review actions, rules, undo
def test_categorise_similar_remembers_payee_and_undo(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    bb = by_payee("BIG BAZAAR MUMBAI")[0]
    r = svc.categorise([bb["id"]], cat("groceries"))
    assert r["rule_saved"] and by_payee("BIG BAZAAR MUMBAI")[0]["status"] == "reviewed"
    assert any(x["value"] == "BIG BAZAAR MUMBAI" for x in svc.rules())
    # the remembered payee is applied on the next statement
    nxt = [("15/05/26", "POS 416021XXXXXX1234 BIG BAZAAR MUMBAI", "0000777777", "15/05/26", "1,000.00", "", "81,765.50")]
    svc.import_file("next.csv", S.hdfc_csv(S.HDFC_ROWS[-1:] + nxt))
    later = [t for t in by_payee("BIG BAZAAR MUMBAI") if t["date"] == "2026-05-15"][0]
    assert later["category_id"] == cat("groceries") and later["status"] == "auto" and later["source"] == "rule"
    # undo the import, then the categorisation
    db.undo()
    db.undo()
    assert len(by_payee("BIG BAZAAR MUMBAI")) == 1 and by_payee("BIG BAZAAR MUMBAI")[0]["category_id"] is None
    assert not any(x["value"] == "BIG BAZAAR MUMBAI" for x in svc.rules())


def test_categorise_without_remembering(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    rahul = by_payee("RAHUL SHARMA")[0]
    r = svc.categorise([rahul["id"]], cat("gifts-family"), similar=False, remember=False)
    assert not r["rule_saved"] and not svc.rules()


def test_nature_notes_exclude(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    t = by_payee("BIG BAZAAR MUMBAI")[0]
    assert t["nature"] == "Regular"
    svc.set_nature([t["id"]], "Exceptional")
    svc.edit(t["id"], {"notes": "Diwali shopping"})
    t = svc.get_txns([t["id"]])[0]
    assert (t["nature"], t["notes"]) == ("Exceptional", "Diwali shopping")
    with pytest.raises(svc.UserError):
        svc.set_nature([t["id"]], "Recurring")       # only Regular and Exceptional exist
    svc.set_excluded([t["id"]], True)
    assert t["id"] not in [r["_id"] for r in svc.export_rows("all", True)]


def test_edit_rechecks_balance_and_undo_clears_it(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    t = by_payee("SWIGGY")[0]
    svc.edit(t["id"], {"debit": "400.00"})
    assert "balance" in svc.get_txns([t["id"]])[0]["flags"]
    with pytest.raises(svc.UserError):
        svc.edit(t["id"], {"credit": "10"})          # can't have both a debit and a credit
    db.undo()
    t = svc.get_txns([t["id"]])[0]
    assert t["debit"] == 450.0 and t["flags"] == []


def test_categories_add_rename_merge_delete(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    new = svc.add_category("Pets", "expense", "K")
    pid = new["id"] if isinstance(new, dict) and "id" in new else db.connect().execute("SELECT id FROM categories WHERE name='Pets'").fetchone()["id"]
    svc.update_category(pid, name="Pet Care", key="F")       # F belongs to Food & Dining: it moves here
    keys = {c["name"]: c["key"] for c in svc.categories()}
    assert keys["Pet Care"] == "F" and keys["Food & Dining"] in (None, "")
    swiggy = by_payee("SWIGGY")[0]
    svc.categorise([swiggy["id"]], pid)
    with pytest.raises(svc.UserError):
        svc.delete_category(pid)                             # in use
    svc.merge_categories(pid, cat("food-dining"))
    assert by_payee("SWIGGY")[0]["category_id"] == cat("food-dining")
    assert all(r["category_id"] != pid for r in svc.rules())
    db.undo()
    assert by_payee("SWIGGY")[0]["category_id"] == pid


# ------------------------------------------------------------------ export
def test_export_sign_convention_and_formats(fresh_db):
    import openpyxl
    svc.import_file("hdfc.csv", S.hdfc_csv())
    rows = svc.export_rows("all", include_unreviewed=True)
    amounts = {r["Payee"]: r["Amount"] for r in rows}
    assert amounts["SWIGGY"] == 450.00                       # expense (debit) positive
    assert amounts["ACME TECHNOLOGIES PVT LTD"] == -85_000.00  # income (credit) negative
    assert round(10_000.00 - sum(r["Amount"] for r in rows), 2) == 82_765.50   # ties back to the closing balance

    cols = ["Date", "Account", "Payee", "Narration", "Reference", "Category", "Nature", "Amount", "Debit", "Credit",
            "Balance", "Notes", "Month", "Financial Year", "Source File"]
    ws = openpyxl.load_workbook(io.BytesIO(svc.to_xlsx(rows, cols))).active
    sheet = list(ws.iter_rows(values_only=True))
    assert list(sheet[0]) == cols and len(sheet) == 9
    assert ws.freeze_panes == "A2" and ws["A2"].number_format.upper() == "DD-MM-YYYY"
    assert sheet[1][0].strftime("%d-%m-%Y") == "01-04-2026"
    assert [round(r[7], 2) for r in sheet[1:]] == [r["Amount"] for r in rows]
    assert sheet[1][13] == "FY 2026-27" or "2026" in str(sheet[1][13])

    text = svc.to_csv(rows, cols)
    assert text.startswith("﻿".encode("utf-8"))
    parsed = list(csv.reader(io.StringIO(text.decode("utf-8-sig"))))
    assert parsed[0] == cols and len(parsed) == 9
    assert parsed[1][7] == "450.00" and parsed[2][7] == "-85000.00"
    tsv = svc.to_tsv(rows, cols).split("\r\n")
    assert tsv[0].split("\t") == cols and tsv[2].split("\t")[7] == "-85000.00"


def test_export_new_since_last_and_reviewed_only(fresh_db):
    svc.import_file("hdfc.csv", S.hdfc_csv())
    assert svc.export_rows("new") == []                     # nothing reviewed yet
    auto = [t["id"] for t in svc.transactions() if t["status"] == "auto"]
    svc.confirm(auto)
    first = svc.export_rows("new")
    assert len(first) == len(auto)
    svc.mark_exported([r["_id"] for r in first], len(first))
    assert svc.export_rows("new") == []
    assert len(svc.export_rows("all")) == len(auto)
    bb = by_payee("BIG BAZAAR MUMBAI")[0]
    svc.categorise([bb["id"]], cat("shopping"))
    assert [r["Payee"] for r in svc.export_rows("new")] == ["BIG BAZAAR MUMBAI"]
    assert len(svc.export_rows("all", date_from="2026-04-10", date_to="2026-04-15")) == 2


def test_monthly_payments_import_as_regular_subscriptions(fresh_db):
    rows, bal = [], 1_000_000
    for m in ("01", "02", "03"):
        bal -= 49_900
        rows.append((f"05/{m}/26", "UPI-SPOTIFY-SPOTIFY@ICICI-ICIC0000001-61001234567" + m + "-AUTOPAY", "R" + m, "", "499.00", "", f"{bal / 100:.2f}"))
    svc.import_file("spotify.csv", S.hdfc_csv(rows))
    spot = by_payee("SPOTIFY")
    assert {t["nature"] for t in spot} == {"Regular"}
    assert {t["category_id"] for t in spot} == {cat("subscriptions")}
