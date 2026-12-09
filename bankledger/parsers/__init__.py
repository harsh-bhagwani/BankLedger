"""Statement parsers. ``parse(file_name, data, password)`` returns a reconciled Statement."""
from __future__ import annotations

from .common import ParseError, PasswordRequired, Statement, parse_amount, parse_date  # noqa: F401
from .pdf import parse_pdf
from .tabular import parse_tabular

SUPPORTED = ("pdf", "csv", "xlsx", "xls")


def parse(file_name: str, data: bytes, password: str | None = None) -> Statement:
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if data[:5] == b"%PDF-":
        ext = "pdf"
    elif data[:2] == b"PK" and ext not in ("xlsx",):
        ext = "xlsx"
    if ext not in SUPPORTED:
        raise ParseError(f"“.{ext}” files aren't supported. Use PDF, Excel (.xlsx/.xls) or CSV.")
    st = parse_pdf(data, password) if ext == "pdf" else parse_tabular(data, ext)
    _finish(st)
    return st


def _finish(st: Statement) -> None:
    """Put rows in chronological order and fill in the period/opening/closing where missing."""
    rows = st.rows
    if len(rows) >= 2 and rows[0].date > rows[-1].date:
        rows.reverse()  # newest-first statement
    elif len(rows) >= 2 and rows[0].date == rows[-1].date and _chain_score(rows[::-1], None) > _chain_score(rows, None):
        rows.reverse()
    if not st.period_from and rows:
        st.period_from, st.period_to = rows[0].date, rows[-1].date
    if st.opening is None and rows and rows[0].balance is not None:
        st.opening = rows[0].balance + rows[0].debit - rows[0].credit
    if st.closing is None and rows and rows[-1].balance is not None:
        st.closing = rows[-1].balance


def _chain_score(rows, opening):
    ok, prev = 0, opening
    for r in rows:
        if prev is not None and r.balance is not None and prev - r.debit + r.credit == r.balance:
            ok += 1
        prev = r.balance
    return ok
