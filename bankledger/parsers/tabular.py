"""CSV, XLSX and XLS statement extraction."""
from __future__ import annotations

import csv
import io

from .common import ParseError, Statement, build_rows, detect_account, detect_bank, detect_period, map_header


def _rows_csv(data: bytes) -> list[list]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [r for r in csv.reader(io.StringIO(text), dialect)]


def _rows_xlsx(data: bytes) -> list[list]:
    import openpyxl
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as e:
        raise ParseError(f"This Excel file could not be opened ({type(e).__name__}). If it is password-protected, "
                         "remove the password in Excel first.")
    best = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        if any(map_header(r) for r in rows[:60]):
            return rows
        best = best or rows
    return best


def _rows_xls(data: bytes) -> list[list]:
    import xlrd
    try:
        book = xlrd.open_workbook(file_contents=data)
    except Exception:
        # Many banks ship "xls" files that are really HTML tables or tab-separated text.
        head = data[:2000].lower()
        if b"<table" in head or b"<html" in head:
            return _rows_html(data)
        return _rows_csv(data)
    for sh in book.sheets():
        rows = []
        for i in range(sh.nrows):
            r = []
            for j, c in enumerate(sh.row(i)):
                if c.ctype == xlrd.XL_CELL_DATE:
                    r.append(xlrd.xldate.xldate_as_datetime(c.value, book.datemode))
                else:
                    r.append(c.value)
            rows.append(r)
        if any(map_header(r) for r in rows[:60]):
            return rows
    return rows


def _rows_html(data: bytes) -> list[list]:
    from html.parser import HTMLParser

    class P(HTMLParser):
        def __init__(self):
            super().__init__()
            self.rows, self.row, self.cell, self.in_cell = [], None, "", False

        def handle_starttag(self, tag, a):
            if tag == "tr":
                self.row = []
            elif tag in ("td", "th"):
                self.in_cell, self.cell = True, ""

        def handle_endtag(self, tag):
            if tag in ("td", "th") and self.row is not None:
                self.row.append(self.cell.strip())
                self.in_cell = False
            elif tag == "tr" and self.row is not None:
                self.rows.append(self.row)
                self.row = None

        def handle_data(self, d):
            if self.in_cell:
                self.cell += d
            elif self.row is None and d.strip():
                self.rows.append([d.strip()])   # headings outside the table (bank name, account no.)

    p = P()
    p.feed(data.decode("utf-8", "ignore"))
    return p.rows


def parse_tabular(data: bytes, ext: str) -> Statement:
    ext = ext.lower()
    rows = _rows_csv(data) if ext == "csv" else _rows_xlsx(data) if ext == "xlsx" else _rows_xls(data)
    if not rows:
        raise ParseError("The file is empty.")
    header_at, mapping = None, None
    for i, r in enumerate(rows[:80]):
        m = map_header(r)
        if m:
            header_at, mapping = i, m
            break
    if mapping is None:
        raise ParseError("Couldn't find the transaction columns (date, narration, debit/credit, balance) in this file.")
    top_text = "\n".join(" ".join(str(c) for c in r if c not in (None, "")) for r in rows[:header_at + 1])
    st = Statement()
    st.bank = detect_bank(top_text)
    st.account = detect_account(top_text, st.bank)
    st.period_from, st.period_to = detect_period(top_text)
    build_rows(rows, mapping, st, header_at + 1)
    if not st.rows:
        raise ParseError("The columns were found, but no transaction rows could be read.")
    return st
