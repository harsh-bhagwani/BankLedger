"""Shared parsing helpers: dates, amounts, header detection and row assembly."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
MONTHS["sept"] = 9


class ParseError(Exception):
    """Raised when a statement cannot be read; the message is shown to the user."""


class PasswordRequired(Exception):
    pass


@dataclass
class Row:
    date: str            # ISO yyyy-mm-dd
    narration: str
    ref: str = ""
    debit: int = 0       # paise
    credit: int = 0      # paise
    balance: int | None = None
    source_line: str = ""


@dataclass
class Statement:
    bank: str = ""
    account: str = ""
    period_from: str | None = None
    period_to: str | None = None
    opening: int | None = None
    closing: int | None = None
    rows: list[Row] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ dates
_D_NUM = re.compile(r"^\s*(\d{1,2})[\-/\. ](\d{1,2})[\-/\. ](\d{2,4})\b")
_D_ISO = re.compile(r"^\s*(\d{4})[\-/](\d{1,2})[\-/](\d{1,2})\b")
_D_TXT = re.compile(r"^\s*(\d{1,2})[\-/\. ]?([A-Za-z]{3,9})[\-/\.,' ]*(\d{2,4})\b")


def _year(y: int) -> int:
    return y + 2000 if y < 100 else y


def parse_date(value) -> str | None:
    """Return ISO date for the many formats Indian banks use, else None. Day comes before month."""
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (int, float)):
        # Excel serial date
        if 20000 < float(value) < 80000:
            return (dt.date(1899, 12, 30) + dt.timedelta(days=int(value))).isoformat()
        return None
    s = str(value).strip()
    try:
        m = _D_ISO.match(s)
        if m:
            return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = _D_NUM.match(s)
        if m:
            return dt.date(_year(int(m[3])), int(m[2]), int(m[1])).isoformat()
        m = _D_TXT.match(s)
        if m and m[2][:3].lower() in MONTHS:
            return dt.date(_year(int(m[3])), MONTHS[m[2][:3].lower()], int(m[1])).isoformat()
    except ValueError:
        return None
    return None


# ---------------------------------------------------------------- amounts
_AMT = re.compile(r"-?\(?\s*(?:rs\.?|inr|₹)?\s*(\d[\d,]*(?:\.\d{1,2})?)\s*\)?\s*(cr|dr)?\.?\s*$", re.I)


def parse_amount(value) -> tuple[int | None, str | None]:
    """Parse '1,23,456.78', '1,234.00 Dr', '(500.00)', '-' -> (paise, 'dr'|'cr'|None).

    Returns (None, None) for blanks. Negative values come back negative.
    """
    if value is None:
        return None, None
    if isinstance(value, (int, float)):
        return round(float(value) * 100), None
    s = str(value).strip().replace("−", "-")
    if s in ("", "-", "--", "—", "NA", "N/A", "nil", "Nil"):
        return None, None
    m = _AMT.search(s.replace(" ", "") if len(s) < 40 else s)
    if not m:
        return None, None
    num = m.group(1).replace(",", "")
    if not num or num == ".":
        return None, None
    paise = round(float(num) * 100)
    neg = s.lstrip().startswith("-") or (s.lstrip().startswith("(") and s.rstrip().endswith(")"))
    side = (m.group(2) or "").lower() or None
    return (-paise if neg else paise), side


def to_rupees(paise: int | None) -> float | None:
    return None if paise is None else round(paise / 100, 2)


# ----------------------------------------------------------- header mapping
FIELD_WORDS = {
    "date": ["txn date", "tran date", "transaction date", "trans date", "date", "value date", "posting date"],
    "narration": ["description", "narration", "particulars", "remarks", "transaction details", "details", "transaction remarks"],
    "ref": ["chq/ref", "chq / ref", "ref no", "reference", "cheque", "chq", "ref", "utr", "instrument"],
    "debit": ["withdrawal", "withdrawals", "debit", "debits", "dr amount", "paid out", "withdrawal amt", "dr"],
    "credit": ["deposit", "deposits", "credit", "credits", "cr amount", "paid in", "deposit amt", "cr"],
    "balance": ["balance", "closing balance", "running balance", "bal"],
    "amount": ["amount", "transaction amount", "amt"],
    "drcr": ["dr/cr", "cr/dr", "dr / cr", "type", "debit/credit"],
}


def _norm(c) -> str:
    return re.sub(r"\s+", " ", str(c or "")).strip().lower().replace("(₹)", "").replace("(inr)", "").replace("(rs.)", "")


def map_header(cells: list) -> dict[str, int] | None:
    """Return {field: column index} if this row looks like a transaction table header."""
    norm = [_norm(c) for c in cells]
    found: dict[str, int] = {}
    for fld in ["balance", "debit", "credit", "drcr", "date", "narration", "ref", "amount"]:
        for i, c in enumerate(norm):
            if not c or i in found.values():
                continue
            words = FIELD_WORDS[fld]
            hit = any(c == w or c.startswith(w + " ") or c.startswith(w + "(") or c.startswith(w + ".") for w in words) \
                or (fld not in ("debit", "credit", "drcr", "ref") and any(w in c for w in words if len(w) > 4))
            if fld == "date" and "value" in c and any(("txn" in x or "tran" in x or x == "date") for x in norm):
                continue  # prefer the transaction date over value date
            if fld in ("debit", "credit") and ("balance" in c):
                continue
            if hit:
                found[fld] = i
                break
    ok_amounts = ("debit" in found and "credit" in found) or "amount" in found
    if "date" in found and "narration" in found and ok_amounts:
        return found
    return None


def build_rows(table: list[list], mapping: dict[str, int], st: Statement, start: int = 0) -> None:
    """Turn raw table rows into Row objects, merging wrapped narration lines."""
    def cell(r, f):
        i = mapping.get(f)
        if i is None or i >= len(r):
            return None
        v = r[i]
        return v.strip() if isinstance(v, str) else v

    for r in table[start:]:
        if not r or all(c in (None, "") for c in r):
            continue
        if map_header(r):
            continue  # repeated header on a new page
        narr = clean_text(cell(r, "narration") or "")
        low = narr.lower()
        date = parse_date(cell(r, "date"))
        bal, bal_side = parse_amount(cell(r, "balance"))
        if bal is not None and bal_side == "dr":
            bal = -abs(bal)  # overdrawn balance shown as "Dr"
        if "opening balance" in low or "balance b/f" in low or "brought forward" in low:
            if bal is not None:
                st.opening = bal
            continue
        if "closing balance" in low or "balance c/f" in low or "carried forward" in low:
            if bal is not None:
                st.closing = bal
            continue
        if date is None:
            # continuation of the previous row's narration (wrapped text)
            if st.rows and narr and not any(cell(r, f) for f in ("debit", "credit", "amount")):
                st.rows[-1].narration = join_wrapped(st.rows[-1].narration, narr)
            elif any(str(c or "").strip() for c in r) and (cell(r, "debit") or cell(r, "credit") or cell(r, "amount")):
                st.rejected.append({"text": " | ".join(str(c or "") for c in r), "reason": "No readable date"})
            continue
        debit = credit = 0
        if "amount" in mapping and "debit" not in mapping:
            amt, side = parse_amount(cell(r, "amount"))
            drcr = str(cell(r, "drcr") or "").strip().lower()
            if amt is None:
                st.rejected.append({"text": " | ".join(str(c or "") for c in r), "reason": "No amount"})
                continue
            side = side or ("cr" if drcr.startswith("c") else "dr" if drcr.startswith("d") else None)
            if side == "cr":
                credit = abs(amt)
            elif side == "dr":
                debit = abs(amt)
            else:  # signed amount: negative = debit (most exports)
                debit, credit = (abs(amt), 0) if amt < 0 else (0, amt)
        else:
            d, _ = parse_amount(cell(r, "debit"))
            c, _ = parse_amount(cell(r, "credit"))
            debit, credit = abs(d or 0), abs(c or 0)
            if not debit and not credit:
                st.rejected.append({"text": " | ".join(str(c or "") for c in r), "reason": "No debit or credit amount"})
                continue
        ref = clean_text(str(cell(r, "ref") or ""))
        if ref in ("-", "--"):
            ref = ""
        st.rows.append(Row(date=date, narration=narr, ref=ref, debit=debit, credit=credit, balance=bal,
                           source_line=" | ".join(str(c or "") for c in r)))


def clean_text(s: str) -> str:
    """Join PDF-wrapped lines: a break after '-' or before '/' joins without a space."""
    s = str(s or "")
    s = re.sub(r"-\s*\n\s*", "-", s)
    s = re.sub(r"\s*\n\s*/", "/", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return re.sub(r"[ \t]+", " ", s).strip()


def join_wrapped(a: str, b: str) -> str:
    if a.endswith("-") or b.startswith("/"):
        return a + b
    return f"{a} {b}"


# ------------------------------------------------------------ bank details
BANKS = [
    ("Kotak Mahindra Bank", ["kotak mahindra", "kotak.com", "kotak.bank", "kkbk"]),
    ("HDFC Bank", ["hdfc bank", "hdfcbank"]),
    ("ICICI Bank", ["icici bank", "icicibank"]),
    ("State Bank of India", ["state bank of india", "sbi.co.in"]),
    ("Axis Bank", ["axis bank", "axisbank"]),
    ("IDFC FIRST Bank", ["idfc first"]),
    ("Yes Bank", ["yes bank", "yesbank"]),
    ("IndusInd Bank", ["indusind"]),
    ("Bank of Baroda", ["bank of baroda"]),
    ("Punjab National Bank", ["punjab national bank"]),
    ("Canara Bank", ["canara bank"]),
    ("Union Bank of India", ["union bank of india"]),
    ("AU Small Finance Bank", ["au small finance"]),
    ("Federal Bank", ["federal bank"]),
    ("Bank of India", ["bank of india"]),
]
_SHORT = {"Kotak Mahindra Bank": "Kotak", "HDFC Bank": "HDFC", "ICICI Bank": "ICICI", "State Bank of India": "SBI",
          "Axis Bank": "Axis", "IDFC FIRST Bank": "IDFC", "Yes Bank": "Yes Bank", "IndusInd Bank": "IndusInd",
          "Bank of Baroda": "BoB", "Punjab National Bank": "PNB", "Canara Bank": "Canara", "Union Bank of India": "Union",
          "AU Small Finance Bank": "AU", "Federal Bank": "Federal", "Bank of India": "BOI"}


def detect_bank(text: str) -> str:
    low = text.lower()
    for name, keys in BANKS:
        if any(k in low for k in keys):
            return name
    return ""


_ACC = re.compile(r"(?:a/?c|account)\s*(?:no|number|#)?\.?\s*[:\-]?\s*([0-9Xx\*]{6,20})", re.I)


def detect_account(text: str, bank: str) -> str:
    m = _ACC.search(text)
    last4 = re.sub(r"\D", "", m.group(1))[-4:] if m else ""
    kind = "Savings" if re.search(r"savings", text, re.I) else "Current" if re.search(r"current a", text, re.I) else ""
    short = _SHORT.get(bank, bank or "Account")
    label = " ".join(x for x in [short, kind] if x)
    if last4:
        return f"{label} ••{last4}"
    return label if bank else ""    # nothing to go on: the caller falls back to the file name


_PERIOD = re.compile(
    r"(\d{1,2}[\-/ ](?:[A-Za-z]{3,9}|\d{1,2})[\-/ ,]*\d{2,4})\s*(?:-|to|–|till)\s*(\d{1,2}[\-/ ](?:[A-Za-z]{3,9}|\d{1,2})[\-/ ,]*\d{2,4})", re.I)


def detect_period(text: str):
    m = _PERIOD.search(text)
    if m:
        a, b = parse_date(m.group(1)), parse_date(m.group(2))
        if a and b:
            return a, b
    return None, None


def summary_balance(text: str, label: str) -> int | None:
    m = re.search(label + r"[^\d\-]{0,40}(-?[\d,]+\.\d{2})", text, re.I)
    return parse_amount(m.group(1))[0] if m else None
