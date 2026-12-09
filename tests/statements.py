"""Synthetic bank statements in the layouts Indian banks export. All names and numbers are made up."""
from __future__ import annotations

import io

# ---------------------------------------------------------------- HDFC-style CSV (oldest first, dd/mm/yy)
HDFC_ROWS = [
    # date, narration, ref, value date, withdrawal, deposit, closing balance
    ("01/04/26", "UPI-SWIGGY-SWIGGY@ICICI-ICIC0000001-610912345678-ORDER", "0000610912345678", "01/04/26", "450.00", "", "9,550.00"),
    ("02/04/26", "NEFT CR-HDFC0000001-ACME TECHNOLOGIES PVT LTD-SALARY APR", "HDFCN52026040212", "02/04/26", "", "85,000.00", "94,550.00"),
    ("03/04/26", "ACH D- TP ACH ICICI PRU-1234567", "0000001234567", "03/04/26", "5,000.00", "", "89,550.00"),
    ("05/04/26", "POS 416021XXXXXX1234 BIG BAZAAR MUMBAI", "0000123456", "05/04/26", "2,345.50", "", "87,204.50"),
    ("05/04/26", "ATW-416021XXXXXX1234-S1ANMU12-MUMBAI", "0000654321", "05/04/26", "3,000.00", "", "84,204.50"),
    ("10/04/26", "UPI-NETFLIX-NETFLIXUPI@HDFCBANK-HDFC0MERUPI-611012345678-AUTOPAY", "0000611012345678", "10/04/26", "649.00", "", "83,555.50"),
    ("15/04/26", "IMPS-610512345678-RAHUL SHARMA-SBIN-XXXXXXXX1234-", "0000610512345678", "15/04/26", "1,000.00", "", "82,555.50"),
    ("", "RENT SHARE APRIL", "", "", "", "", ""),  # wrapped narration line
    ("30/04/26", "CREDIT INTEREST CAPITALISED", "000000000000000", "30/04/26", "", "210.00", "82,765.50"),
]
HDFC_OPENING, HDFC_CLOSING = 1_000_000, 8_276_550   # paise


def hdfc_csv(rows=HDFC_ROWS) -> bytes:
    out = io.StringIO()
    out.write("HDFC BANK Ltd.\r\n")
    out.write("Statement of account\r\n")
    out.write("Account No :,50100123456789\r\n")
    out.write("Statement From :,01/04/2026,To :,30/04/2026\r\n")
    out.write("\r\n")
    out.write("Date,Narration,Chq./Ref.No.,Value Dt,Withdrawal Amt.,Deposit Amt.,Closing Balance\r\n")
    for r in rows:
        out.write(",".join(f'"{c}"' if "," in c else c for c in r) + "\r\n")
    return out.getvalue().encode("utf-8")


# ---------------------------------------------------------------- ICICI-style XLSX (newest first, preamble rows)
ICICI_ROWS = [  # oldest first here; written newest first below
    ("01-05-2026", "UPI/612112345678/ZOMATO LTD/zomato@hdfc/Payment", 389.00, 0, 19_611.00),
    ("03-05-2026", "UPI/612312345678/Blinkit/blinkit@axis/Order", 1_245.00, 0, 18_366.00),
    ("07-05-2026", "BIL/ONL/001234567890/AIRTEL/postpaid", 999.00, 0, 17_367.00),
    ("12-05-2026", "UPI/613212345678/PRIYA VERMA/priya@okaxis/Dinner", 0, 1_500.00, 18_867.00),
    ("20-05-2026", "MMT/IMPS/614012345678/Self/Transfer to own account", 5_000.00, 0, 13_867.00),
]


def icici_xlsx(newest_first=True) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["ICICI Bank"])
    ws.append(["Detailed Statement"])
    ws.append(["Account Number", "XXXXXXXX4321"])
    ws.append(["Transaction Period", "01-05-2026 to 31-05-2026"])
    ws.append([])
    ws.append(["S No.", "Value Date", "Transaction Date", "Cheque Number", "Transaction Remarks",
               "Withdrawal Amount (INR )", "Deposit Amount (INR )", "Balance (INR )"])
    rows = ICICI_ROWS[::-1] if newest_first else ICICI_ROWS
    for i, (d, narr, dr, cr, bal) in enumerate(rows, 1):
        ws.append([i, d, d, "-", narr, dr, cr, bal])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- SBI-style CSV (one Amount column + Dr/Cr, text months)
def sbi_csv() -> bytes:
    lines = [
        "State Bank of India",
        "Account Number,00000031234567890",
        "",
        "Txn Date,Description,Ref No./Cheque No.,Amount,Dr/Cr,Balance",
        "01 Jun 2026,BY TRANSFER-NEFT*HDFC0000001*N123456789012*ACME TECHNOLOGIES*SALARY,NEFT123,\"50,000.00\",Cr,\"52,000.00\"",
        "02 Jun 2026,TO TRANSFER-UPI/DR/615312345678/UBER INDIA/uber@icici,UPI615,312.40,Dr,\"51,687.60\"",
        "04 Jun 2026,ATM WDL-ATM CASH 1234 MUMBAI,ATM01,\"2,000.00\",Dr,\"49,687.60\"",
        "09 Jun 2026,TO TRANSFER-UPI/DR/616012345678/MSEDCL/msedcl@sbi,UPI616,\"1,180.00\",Dr,\"48,507.60\"",
    ]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


# ---------------------------------------------------------------- Balance mismatch (one row's balance is wrong)
def mismatch_csv() -> bytes:
    rows = list(HDFC_ROWS[:4])
    d = list(rows[2])
    d[6] = "89,000.00"          # should be 89,550.00
    rows[2] = tuple(d)
    return hdfc_csv(rows)


# ---------------------------------------------------------------- HTML saved as .xls (common bank "Excel" download)
def html_xls() -> bytes:
    trs = "".join(f"<tr><td>{d}</td><td>{n}</td><td>{r}</td><td>{w}</td><td>{c}</td><td>{b}</td></tr>"
                  for d, n, r, _, w, c, b in HDFC_ROWS[:3])
    return ("<html><body><p>Kotak Mahindra Bank</p><table>"
            "<tr><th>Date</th><th>Description</th><th>Ref No</th><th>Debit</th><th>Credit</th><th>Balance</th></tr>"
            f"{trs}</table></body></html>").encode("utf-8")


# ---------------------------------------------------------------- A PDF page with no text (like a scan)
def blank_pdf() -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R >>",
            b"<< /Length 0 >>\nstream\n\nendstream"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    for o in offs:
        out += b"%010d 00000 n \n" % o
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)
