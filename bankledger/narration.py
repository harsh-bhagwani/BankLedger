"""Extract a stable payee name from a bank narration (no AI: patterns only)."""
from __future__ import annotations

import re

# 4-letter IFSC bank prefixes and wallet handles that appear inside UPI narrations
BANK_CODES = {
    "HDFC", "ICIC", "SBIN", "UTIB", "KKBK", "YESB", "BKID", "PUNB", "BARB", "CNRB", "UBIN", "IDIB", "IOBA", "MAHB",
    "INDB", "FDRL", "IDFB", "AUBL", "RATN", "KARB", "CIUB", "SIBL", "TMBL", "CSBK", "DBSS", "SCBL", "HSBC", "CITI",
    "PPIW", "PYTM", "AIRP", "JIOP", "FINO", "ESFB", "USFB", "UJVN", "BDBL", "NSPB", "KVBL", "DLXB", "JAKA", "PSIB",
    "UCBA", "COSB", "SVCB", "APGB", "ALLA", "ORBC", "CORP", "ANDB", "VIJB", "SYNB", "BDSK", "UNBA", "IPOS", "AMEX",
}
NOISE = {
    "UPI", "PAYMENT", "PAYMENT FROM", "PAY VIA RAZO", "PAY VIA PINE", "PAID SECUREL", "PAY TO BHARA", "UPI INTENT",
    "COLLECT", "MANDATEEXECU", "MANDATE", "NA", "NULL", "SENT USING", "PAYTM", "PAY", "TRANSFER", "IMPS", "NEFT",
    "RTGS", "P2A", "P2M", "P2P", "MMT", "CR", "DR", "TO", "FROM", "BY", "INB", "MB", "IB", "NO REMARKS", "OK",
    "ONL", "BPAY", "IMB", "NB", "INFT", "NFS", "EBA", "TPT", "OWN", "AUTOPAY", "ORDER",
}
# Canonical names for merchants whose narration varies between transactions
CANONICAL = [
    (r"swiggy|bundl tech", "SWIGGY"), (r"zomato", "ZOMATO"), (r"blinkit|grofers", "BLINKIT"), (r"zepto", "ZEPTO"),
    (r"bigbasket|supermarket grocery", "BIGBASKET"), (r"\bdmart|avenue supermarts", "DMART"),
    (r"amazon|amzn", "AMAZON"), (r"flipkart", "FLIPKART"), (r"myntra", "MYNTRA"), (r"\buber\b", "UBER"),
    (r"\bola\b|ani technologies", "OLA"), (r"rapido", "RAPIDO"), (r"irctc", "IRCTC"), (r"netflix", "NETFLIX"),
    (r"spotify", "SPOTIFY"), (r"hotstar|jiostar|jiocinema", "JIOHOTSTAR"), (r"youtube|google play|google india", "GOOGLE"),
    (r"apple\.com|itunes", "APPLE"), (r"airtel", "AIRTEL"), (r"reliance jio|\bjio\b", "JIO"),
    (r"zerodha", "ZERODHA"), (r"groww|nextbillion", "GROWW"), (r"\blic\b|life insurance corp", "LIC OF INDIA"),
    (r"makemytrip", "MAKEMYTRIP"), (r"bookmyshow|bigtree", "BOOKMYSHOW"), (r"medplus", "MEDPLUS"),
    (r"apollo", "APOLLO PHARMACY"), (r"phonepe", "PHONEPE"), (r"cred\b|dreamplug", "CRED"),
]

_REF = re.compile(r"^[A-Z]{0,4}\d{6,}$|^\d+$")
_IFSC = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
_CARD = re.compile(r"\d{4,6}X{2,}\d{0,4}|X{4,}\d{3,4}", re.I)


def _clean_token(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip(" .:-*#")


def _is_noise(t: str) -> bool:
    u = t.upper()
    return (not u or u in NOISE or u in BANK_CODES or _REF.match(u.replace(" ", "")) is not None
            or _IFSC.match(u) is not None or len(re.sub(r"[^A-Za-z]", "", u)) < 2)


def canonical(name: str) -> str:
    low = name.lower()
    for pat, canon in CANONICAL:
        if re.search(pat, low):
            return canon
    return name


def extract_payee(narration: str) -> str:
    n = re.sub(r"\s+", " ", narration or "").strip()
    u = n.upper()
    if not n:
        return "UNKNOWN"
    # SBI wraps everything in "BY TRANSFER-" / "TO TRANSFER-" / "BY CLG-"
    stripped = re.sub(r"^(BY|TO)\s+(TRANSFER|CLG|CLEARING|CASH)\s*[-:]\s*", "", n, flags=re.I)
    if stripped != n and stripped:
        return extract_payee(stripped)
    # fixed-meaning narrations
    if re.search(r"\b(ATW|ATL|NWD|ATM)\b|ATM WDL|CASH WDL|CASH WITHDRAWAL", u):
        return "ATM WITHDRAWAL"
    if re.search(r"INT\.?\s?PD|INTEREST (CREDIT|PAID)|CREDIT INTEREST|\bSB INT", u):
        return "INTEREST"
    if re.search(r"\bTDS\b", u):
        return "TDS"
    if re.search(r"CHARGES|\bFEE\b|ANNUAL FEE|\bGST\b|SMS ALERT|MIN BAL|NON MAINT|DEBIT CARD", u) and not u.startswith("UPI"):
        return "BANK CHARGES"
    parts: list[str] = []
    if u.startswith("UPI"):
        parts = re.split(r"[/]", n) if "/" in n else re.split(r"-", n)
    elif re.match(r"^(NEFT|IMPS|RTGS|MMT|IFT|NFT|INB|BIL|ACH|NACH|ECS|BBPS|VPS|IB|MB)\b", u):
        body = re.sub(r"^(NEFT|IMPS|RTGS|MMT|IFT|NFT|INB|BIL|ACH|NACH|ECS|BBPS|VPS|IB|MB)\s*(CR|DR|D|C)?\s*[-/:* ]*", "", n, flags=re.I)
        body = re.sub(r"^(TP\s*ACH|NACH|ACH)\s+", "", body, flags=re.I)   # "ACH D- TP ACH ICICI PRU-..."
        parts = re.split(r"[/\-*]", body)
    elif re.match(r"^(POS|PCD|PCI|ECOM|VIN|VISA|MC)\b", u):
        body = _CARD.sub(" ", re.sub(r"^(POS|PCD|PCI|ECOM|VIN|VISA|MC)\s*", "", n, flags=re.I))
        body = re.sub(r"\b\d{2}[/\-]\d{2}([/\-]\d{2,4})?\b", " ", body)
        return canonical(_first_words(body, 3).upper()) or "CARD PAYMENT"
    else:
        parts = re.split(r"[/\-]", n)
    vpa = ""
    for p in parts:
        t = _clean_token(p)
        if "@" in t:
            vpa = vpa or t
            continue
        if _is_noise(t):
            continue
        return canonical(re.sub(r"^(MR|MRS|MS|SHRI|SMT)\.? ", "", t.upper()).strip())
    if vpa:
        return canonical(vpa.split("@")[0].upper())
    return canonical(_first_words(n, 3).upper())


def _first_words(s: str, k: int) -> str:
    words = [w for w in re.split(r"\s+", s) if w and not re.match(r"^[\d\W]+$", w)]
    return " ".join(words[:k]).strip()
