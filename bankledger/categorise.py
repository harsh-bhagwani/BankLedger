"""Rule-based categorisation. Order: your payee rules, your keyword rules, built-in dictionary.

Nothing here learns statistically; "memory" means the payee rules saved whenever you categorise.
"""
from __future__ import annotations

import re

# (pattern on narration+payee, category slug, direction 'dr'/'cr'/None, nature hint: unused since natures are Regular/Exceptional)
DICTIONARY: list[tuple[str, str, str | None, str | None]] = [
    # income
    (r"\bsal(ary)?\b|salary|payroll", "income", "cr", None),
    (r"int\.?\s?pd|interest (credit|paid)|credit interest|\bsb int|^interest$", "income", "cr", None),
    (r"refund|cashback|reversal|\brev\b|chargeback", "refunds-reimbursements", "cr", None),
    (r"dividend|\bdiv\b", "income", "cr", None),
    # cash & bank
    (r"atm withdrawal|\batw\b|\batl\b|\bnwd\b|cash wdl|atm wdl", "other-expenses", "dr", None),
    (r"bank charges|charges|annual fee|sms alert|min bal|non maint|\bgst\b", "other-expenses", "dr", None),
    (r"\btds\b|income tax|advance tax|\bcbdt\b|tin nsdl|gst payment|challan|property tax|rto\b|passport", "other-expenses", "dr", None),
    (r"credit card|cc payment|\bcard ?bill\b|cred\b|visaccpay|billdesk.*card", "self-transfers", "dr", None),
    # food & groceries
    (r"swiggy|zomato|eatsure|dominos|pizza|mcdonald|kfc|burger|restaurant|cafe|coffee|starbucks|chaayos|haldiram|hotel|dhab|wadapav|wadpav|kachori|kachor|bakery|sweets|biryani|juice", "food-dining", "dr", None),
    (r"blinkit|zepto|bigbasket|instamart|dmart|jiomart|more retail|reliance fresh|spencer|nature'?s basket|grocery|kirana|dairy|dudh|milk|vegetable|sabzi|fruits|provision", "groceries", "dr", None),
    # transport & travel
    (r"\buber\b|\bola\b|rapido|namma yatri|fuel|petrol|diesel|hpcl|bpcl|iocl|indian ?oil|hp pay|shell|fastag|parking|metro|auto rickshaw|\bcng\b", "transportation", "dr", None),
    (r"irctc|makemytrip|goibibo|cleartrip|yatra|indigo|air india|akasa|vistara|spicejet|redbus|abhibus|ixigo|oyo|airbnb|booking\.com|agoda|easemytrip", "travel", "dr", None),
    # shopping & bills
    (r"amazon|flipkart|myntra|ajio|meesho|nykaa|tata cliq|croma|reliance digital|decathlon|ikea|lifestyle|westside|pantaloons|zara|h&m|uniqlo|lenskart", "shopping", "dr", None),
    (r"msedcl|mahavitaran|bescom|tata power|adani elec|torrent power|electricity|bses|cesc|tneb|water bill|mahanagar gas|\bmgl\b|igl\b|indane|hp gas|bharat gas|lpg|maintenance|society", "bills-utilities", "dr", None),
    (r"airtel|\bjio\b|vodafone|\bvi\b|bsnl|act fibernet|hathway|excitel|tata play|dish tv|d2h|recharge|euronet|broadband|postpaid|prepaid", "bills-utilities", "dr", None),
    (r"netflix|spotify|hotstar|jiostar|prime video|amazon prime|youtube|google play|apple\.com|itunes|sonyliv|zee5|audible|kindle|chatgpt|openai|microsoft|adobe|notion|canva", "subscriptions", "dr", None),
    # health, education, entertainment
    (r"pharma|pharmacy|medplus|apollo|1mg|pharmeasy|netmeds|chemist|medical|hospital|clinic|diagnostic|lab\b|thyrocare|dr\.|doctor|dental|cult\.?fit|gym|fitness", "health-medical", "dr", None),
    (r"school|college|university|tuition|coaching|udemy|coursera|byju|unacademy|exam fee|books", "education-career", "dr", None),
    (r"bookmyshow|pvr|inox|cinepolis|movie|concert|gaming|steam|playstation", "entertainment", "dr", None),
    (r"salon|spa|barber|urban company|grooming|parlour|parlor", "personal-care", "dr", None),
    (r"\brent\b|nobroker|housing\.com|landlord", "bills-utilities", "dr", None),
    (r"\blic\b|life insurance|insurance|hdfc life|icici pru|sbi life|max life|star health|niva bupa|care health|policybazaar|digit insur|acko|premium", "bills-utilities", "dr", None),
    (r"\bemi\b|loan|bajaj fin|home credit|hdfc ltd|lic housing|repayment", "bills-utilities", "dr", None),
    (r"zerodha|groww|upstox|angel one|kuvera|\bcoin\b|mutual fund|\bsip\b|\bnps\b|\bppf\b|nsdl|cdsl|\bbse\b|\bnse\b|icclmf|bsestarmf|indian clearing|smallcase|fixed deposit|\brd\b instal", "investments-savings", "dr", None),
    (r"donation|charity|temple|gurudwara|church|mosque|trust|foundation|ngo|pm cares|give india|ketto|milaap", "gifts-family", "dr", None),
]
_COMPILED = [(re.compile(p, re.I), slug, d, n) for p, slug, d, n in DICTIONARY]


class Categoriser:
    """Built once per request with the current rules and categories."""

    def __init__(self, con):
        self.cats_by_slug = {r["slug"]: r["id"] for r in con.execute("SELECT id, slug FROM categories WHERE slug IS NOT NULL")}
        self.payee_rules = {r["value"].upper(): (r["id"], r["category_id"])
                            for r in con.execute("SELECT id, value, category_id FROM rules WHERE match='payee'")}
        self.keyword_rules = [(r["id"], r["value"].lower(), r["category_id"])
                              for r in con.execute("SELECT id, value, category_id FROM rules WHERE match='keyword' ORDER BY length(value) DESC")]

    def categorise(self, payee: str, narration: str, debit: int, credit: int):
        """Return (category_id, source, confidence, rule_id, nature_hint) or (None, None, 0, None, None)."""
        hit = self.payee_rules.get((payee or "").upper())
        if hit:
            return hit[1], "rule", 1.0, hit[0], None
        low = f"{narration} {payee}".lower()
        for rid, kw, cid in self.keyword_rules:
            if kw and kw in low:
                return cid, "keyword", 0.95, rid, None
        direction = "cr" if credit and not debit else "dr"
        text = f"{payee} | {narration}"
        for rx, slug, d, nature in _COMPILED:
            if d and d != direction:
                continue
            if rx.search(text) and slug in self.cats_by_slug:
                return self.cats_by_slug[slug], "dictionary", 0.85, None, nature
        return None, None, 0.0, None, None
