import os
from pathlib import Path

import pytest

import statements as S
from bankledger.parsers import ParseError, PasswordRequired, parse
from bankledger.parsers.common import parse_amount, parse_date


def chain_ok(st):
    prev = st.opening
    for r in st.rows:
        if prev - r.debit + r.credit != r.balance:
            return False
        prev = r.balance
    return prev == st.closing


@pytest.mark.parametrize("raw,iso", [
    ("09/10/2026", "2026-10-09"), ("09-10-26", "2026-10-09"), ("9.10.2026", "2026-10-09"),
    ("2026-10-09", "2026-10-09"), ("09 Oct 2026", "2026-10-09"), ("09-Oct-26", "2026-10-09"),
    ("9 Sept 2026", "2026-09-09"), ("", None), ("Opening balance", None),
])
def test_parse_date(raw, iso):
    assert parse_date(raw) == iso


@pytest.mark.parametrize("raw,out", [
    ("1,23,456.78", (12345678, None)), ("1,234.00 Dr", (123400, "dr")), ("500.00Cr", (50000, "cr")),
    ("(500.00)", (-50000, None)), ("-45.5", (-4550, None)), ("-", (None, None)), ("", (None, None)),
    (1579.05, (157905, None)),
])
def test_parse_amount(raw, out):
    assert parse_amount(raw) == out


def test_hdfc_csv():
    st = parse("hdfc.csv", S.hdfc_csv())
    assert st.bank == "HDFC Bank" and st.account.endswith("6789")
    assert (st.period_from, st.period_to) == ("2026-04-01", "2026-04-30")
    assert len(st.rows) == 8 and not st.rejected
    assert st.opening == S.HDFC_OPENING and st.closing == S.HDFC_CLOSING
    assert chain_ok(st)
    assert st.rows[1].credit == 8_500_000 and st.rows[1].debit == 0
    assert st.rows[3].debit == 234_550
    assert st.rows[6].narration.endswith("RENT SHARE APRIL")      # wrapped line joined to its row
    assert [r.date for r in st.rows] == sorted(r.date for r in st.rows)


def test_icici_xlsx_newest_first_is_reordered():
    st = parse("icici.xlsx", S.icici_xlsx(newest_first=True))
    assert [r.date for r in st.rows] == sorted(r.date for r in st.rows)
    assert st.rows[0].narration.startswith("UPI/612112345678/ZOMATO")
    assert st.opening == 2_000_000 and st.closing == 1_386_700
    assert chain_ok(st)
    same = parse("icici.xlsx", S.icici_xlsx(newest_first=False))
    assert [(r.date, r.debit, r.credit, r.balance) for r in same.rows] == [(r.date, r.debit, r.credit, r.balance) for r in st.rows]


def test_sbi_single_amount_with_drcr_column():
    st = parse("sbi.csv", S.sbi_csv())
    assert st.bank == "State Bank of India"
    assert [(r.debit, r.credit) for r in st.rows] == [(0, 5_000_000), (31_240, 0), (200_000, 0), (118_000, 0)]
    assert st.rows[0].date == "2026-06-01"
    assert chain_ok(st)


def test_html_saved_as_xls():
    st = parse("Statement.xls", S.html_xls())
    assert st.bank.startswith("Kotak")
    assert len(st.rows) == 3 and chain_ok(st)


def test_unknown_layout_without_bank_has_no_made_up_account():
    data = b"Date,Description,Debit,Credit,Balance\r\n01/01/2026,Something,10.00,,90.00\r\n"
    st = parse("my-account.csv", data)
    assert st.account == ""       # import falls back to the file name


def test_scanned_pdf_is_refused_with_a_clear_message():
    with pytest.raises(ParseError, match="scanned"):
        parse("scan.pdf", S.blank_pdf())


def test_unsupported_and_unreadable_files():
    with pytest.raises(ParseError, match="supported"):
        parse("notes.txt", b"hello")
    with pytest.raises(ParseError, match="columns"):
        parse("random.csv", b"a,b,c\r\n1,2,3\r\n")
    with pytest.raises(ParseError):
        parse("empty.csv", b"")


SAMPLE = os.environ.get("BL_SAMPLE_PDF")


@pytest.mark.skipif(not SAMPLE or not Path(SAMPLE).exists(), reason="set BL_SAMPLE_PDF (and BL_SAMPLE_PASSWORD) to test a real statement")
def test_real_pdf_statement():
    data = Path(SAMPLE).read_bytes()
    pw = os.environ.get("BL_SAMPLE_PASSWORD")
    if pw:
        with pytest.raises(PasswordRequired):
            parse("s.pdf", data, None)
        with pytest.raises(PasswordRequired):
            parse("s.pdf", data, pw + "x")
    st = parse("s.pdf", data, pw)
    assert st.rows and not st.rejected
    assert chain_ok(st)
