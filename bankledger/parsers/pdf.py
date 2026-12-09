"""PDF statement extraction (text PDFs; scanned images are not supported)."""
from __future__ import annotations

import io
import re


from .common import (ParseError, PasswordRequired, Row, Statement, build_rows, clean_text, detect_account,
                     detect_bank, detect_period, map_header, parse_amount, parse_date, summary_balance)

TEXT_SETTINGS = {"vertical_strategy": "text", "horizontal_strategy": "text", "snap_tolerance": 3, "intersection_tolerance": 5}


def _open(data: bytes, password: str | None):
    # imported here, not at the top: the PDF libraries take a while to load and most visits don't need them yet
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect
    try:
        return pdfplumber.open(io.BytesIO(data), password=password or "")
    except PDFPasswordIncorrect:
        raise PasswordRequired("wrong" if password else "required")
    except Exception as e:  # pdfminer raises several types for encrypted files
        name = type(e).__name__
        detail = f"{name} {e!r} {getattr(e, '__cause__', '')!r}"
        if "Password" in detail or "Encrypt" in detail:
            raise PasswordRequired("wrong" if password else "required")
        raise ParseError(f"This PDF could not be opened ({name}).")


def parse_pdf(data: bytes, password: str | None = None) -> Statement:
    pdf = _open(data, password)
    with pdf:
        texts = []
        for p in pdf.pages:
            try:
                texts.append(p.extract_text() or "")
            except Exception:
                texts.append("")
        full = "\n".join(texts)
        if len(full.strip()) < 40:
            raise ParseError("This PDF has no readable text. It looks like a scanned image. "
                             "Download a text PDF, Excel or CSV statement from net banking instead.")
        st = Statement()
        st.bank = detect_bank(full)
        st.account = detect_account(full, st.bank)
        st.period_from, st.period_to = detect_period(full)

        for settings in (None, TEXT_SETTINGS):
            st.rows, st.rejected = [], []
            mapping = None
            for page in pdf.pages:
                try:
                    tables = page.extract_tables(settings) if settings else page.extract_tables()
                except Exception:
                    continue
                for table in tables:
                    start = 0
                    for i, r in enumerate(table[:8]):
                        m = map_header(r)
                        if m:
                            mapping, start = m, i + 1
                            break
                    if mapping and table and len(table[0]) > max(mapping.values()):
                        build_rows(table, mapping, st, start)
            if st.rows:
                break
        if not st.rows:
            _parse_text_lines(texts, st)
        if not st.rows:
            raise ParseError("No transactions were found in this PDF. The layout isn't recognised yet. "
                             "Try the Excel or CSV download from your bank.")

        if st.opening is None:
            st.opening = summary_balance(full, r"opening\s+balance")
        if st.closing is None:
            st.closing = _closing_from_summary(full)
        return st


def _closing_from_summary(text: str):
    # Kotak style: "Particulars Opening Balance Closing Balance / Savings Account (SA): 1,000.00 2,500.00"
    m = re.search(r"Opening Balance\s+Closing Balance\s*\n[^\n]*?(-?[\d,]+\.\d{2})\s+(-?[\d,]+\.\d{2})", text, re.I)
    if m:
        return parse_amount(m.group(2))[0]
    return summary_balance(text, r"closing\s+balance")


_LINE_DATE = re.compile(r"^\s*(\d{1,2}[\-/ ](?:[A-Za-z]{3}|\d{1,2})[\-/ ]\d{2,4})\s+(.*)$")
_MONEY = re.compile(r"(-?\d{1,3}(?:,\d{2,3})*(?:,\d{3})?\.\d{2})(?:\s*(?:cr|dr))?", re.I)


def _parse_text_lines(texts: list[str], st: Statement) -> None:
    """Fallback for PDFs without detectable tables: lines starting with a date, ending in amount + balance.

    Debit vs credit is decided by how the balance moves.
    """
    prev_bal = st.opening
    for text in texts:
        for line in text.splitlines():
            m = _LINE_DATE.match(line)
            if not m:
                if st.rows and line.strip() and not _MONEY.search(line) and len(line) < 120:
                    st.rows[-1].narration = clean_text(st.rows[-1].narration + " " + line.strip())
                continue
            date = parse_date(m.group(1))
            if not date:
                continue
            rest = m.group(2)
            amounts = list(_MONEY.finditer(rest))
            if "opening balance" in rest.lower() and amounts:
                st.opening = prev_bal = parse_amount(amounts[-1].group(1))[0]
                continue
            if len(amounts) < 2:
                continue
            bal = parse_amount(amounts[-1].group(1))[0]
            amt = abs(parse_amount(amounts[-2].group(1))[0])
            narr = clean_text(rest[: amounts[-2].start()])
            # drop a leading value date if present
            vd = _LINE_DATE.match(narr + " ")
            if vd and parse_date(vd.group(1)):
                narr = vd.group(2).strip()
            debit, credit = amt, 0
            if prev_bal is not None:
                if abs(prev_bal + amt - bal) <= 1:
                    debit, credit = 0, amt
            elif re.search(r"\bcr\b", amounts[-2].group(0), re.I):
                debit, credit = 0, amt
            st.rows.append(Row(date=date, narration=narr, debit=debit, credit=credit, balance=bal, source_line=line))
            prev_bal = bal
