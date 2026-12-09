# BankLedger

Extract, categorise, review and export bank-statement transactions to one standard Excel layout.
Runs entirely on this computer: no internet, no AI services, no accounts, no costs.

## Open it

Double-click **BankLedger** on your desktop (or in the Start menu). It starts quietly in the background and opens
in your browser at `http://127.0.0.1:8765`. Close it from **Settings → Close BankLedger**.

The header has four places: **Review Bank Statement**, **Analyse**, **Categories** and **Settings** (Alt 1–4).

**Updates:** if BankLedger's files are updated while it is running, the page says so and offers **Restart BankLedger**.
Double-clicking the desktop shortcut also replaces an out-of-date copy that is still running.

Setting up on another computer: install Python 3.10+ from python.org, copy this folder, double-click
**Install BankLedger.bat** once (it needs the internet this one time to download the libraries), then use the shortcut.
If the shortcut goes missing, run **Create Desktop Shortcut.bat**.

## Browser edition (Netlify)

The same app also runs as a website, entirely inside the visitor's browser. The Python code runs through
[Pyodide](https://pyodide.org) (Python compiled to WebAssembly) in a background worker, and the ledger is saved in
the browser's own storage. Statements, passwords and transactions are never uploaded; the site only serves files.

- **Deploy:** in Netlify, *Add new site → Import an existing project → GitHub → BankLedger*. `netlify.toml` sets
  everything (build command `python3 tools/build_web.py`, publish folder `dist`). Every push to `main` redeploys.
- **Try it locally:** `py -3.14 tools/build_web.py --serve`, then open `http://localhost:8770`.
- The first visit downloads about 11 MB (Python and the statement readers); later visits come from the browser cache.
  The page appears at once, drawn from a copy of the ledger saved at the end of the last visit (or the empty starting
  ledger on a first visit), while Python starts in the background; a small "Starting up" chip shows until it's ready.
  Anything that changes data waits for it, and the page redraws if the real ledger differs. The PDF reader and its decryption library load just after the
  page opens, and the Chinese/Japanese/Korean font maps only if a PDF uses one.
- Each browser keeps its own ledger, and it stays on that device. Use **Settings → Download backup** to keep a copy or
  move to another computer; clearing the browser's site data erases it. It runs in one tab at a time.
- **Close BankLedger** and **Restart** have nothing to close on the web; close the tab instead.
- Building with Python 3.14 (the version Pyodide uses) precompiles the code so the site opens faster; other versions
  still work. Everything the site needs, including Pyodide, is copied into `dist/` and checked against
  published checksums, so the site loads nothing from other servers.

## Review Bank Statement: the workflow

Everything about statements lives under **Review Bank Statement**: add statements, categorise, export.

1. **Add statements**: drop one or many PDF, Excel (.xlsx/.xls) or CSV statements. Password-protected PDFs ask for the password;
   it is used once and never stored. Every file is checked:
   - running balance row by row, and opening/closing balance tie-out;
   - rows already in your ledger (overlapping statements) are skipped; possible duplicates are flagged;
   - rows that couldn't be read are listed with the reason.
2. **Categorise**: work through the ledger with the keyboard or the category boxes. Switch between **Table** and
   **One by one**: one-by-one shows each transaction as a card with the category boxes, a suggestion you can accept
   with Enter, Back / Skip, and a running line of encouragement.

   | Key | Action |
   |---|---|
   | letter | apply that category to this row **and** similar unreviewed rows of the same payee, and remember the payee |
   | Shift + letter | this row (or the selected rows) only, without remembering |
   | Enter | accept the suggested category |
   | ↑ ↓, Shift + ↑ ↓, Space, Ctrl + A | move, extend selection, select, select all in view |
   | 1 – 2 | nature: Regular or Exceptional |
   | ← → | one-by-one: back / skip · Esc returns to the table |
   | F2 / Del | edit the transaction / exclude it |
   | Ctrl + Z | undo the last action (works repeatedly, for everything) |

   Flagged rows explain the problem (for example the exact balance difference) and offer fixes.
3. **Export** (button at the top of the review page): by default only rows reviewed and **not exported before**, so each month you append just the new rows
   to your master workbook. Choose Excel or CSV, or copy straight to the clipboard and paste into Excel.

**Amount convention:** expenses (debits) are **positive**, income (credits) is **negative**.
Dates are real Excel dates shown as DD-MM-YYYY. Default columns: Date, Account, Payee, Narration, Reference,
Category, Nature, Amount, Balance, Notes, Month. Debit, Credit, Financial Year and Source File can be added,
and the column order is saved.

**Categories** (Categories page): one simple level. Built in: Food & Dining, Groceries, Transportation, Shopping,
Entertainment, Subscriptions, Education & Career, Health & Medical, Personal Care, Bills & Utilities, Travel,
Gifts & Family, Investments & Savings, Income, Other Expenses (bank charges, cash, fees and the like), Self Transfers
(including credit card bill payments) and Refunds & Reimbursements. Create, rename, set a shortcut letter, merge, or
delete unused ones. Rules are learned as you categorise (payee rules) or added by hand (keyword rules), and can be
re-applied. Each transaction has a **Nature** (Regular or Exceptional) and an optional **Note**.

**Analyse** reads Excel or CSV files exported from BankLedger (or any sheet with Date and Amount, or Debit and Credit,
columns), or your BankLedger data directly: with no uploaded files it uses your BankLedger data automatically. Pick **Month**, **Year** or **Till date** and use ‹ › (or ← →) to move
between periods. It shows a summary with your savings rate, money in, out, kept and invested against the previous
period, plain-language insights, where the money went, the monthly trend, a daily spend calendar, weekday pattern,
top payees, largest payments, recurring payments, Regular vs Exceptional, money in by source, and a Wrapped strip for
years and till date. Every chart has hover details. **Gen Z mode** switches the wording (the numbers never change);
turn it off for plain English. Uploaded files are kept apart from your ledger, overlapping files are counted once,
and **Clear uploaded files** removes them. Self Transfers are left out of spent and received; investments count as
money kept.

## Your data

**＋ New session** (header, or Settings) starts an empty ledger. A pop-up offers **Save and start new**, which saves
the current session as a file in your Downloads folder (open it again with **Settings → Restore from backup**), or
**Skip saving**, which warns first and then erases it permanently. Categories and rules carry over; transactions,
statements, Analyse uploads, export history and undo steps do not, and nothing of the old session is kept on disk.


Everything is stored in `data\bankledger.db` inside this folder, including files uploaded to Analyse. **Settings → Download backup** saves a copy to keep
somewhere safe; **Restore** puts one back (the current data is saved first as `data\before-restore.db`).
The app accepts connections only from this computer.

## Good to know

- Scanned (image-only) PDFs can't be read: download the text PDF, Excel or CSV from net banking instead.
- Layouts are recognised from their column headings (Date / Narration / Debit / Credit / Balance and the usual variants),
  which covers most Indian banks' downloads. If a file isn't recognised, try the bank's Excel or CSV download.
- "Port 8765 is being used by another program" means something else is using that port; close it or restart.

## For developers

```
.venv\Scripts\python -m pytest            # 66 tests: parsers, payees, rules, reconciliation, export, analyse, API
.venv\Scripts\python -m bankledger        # run with a console
```

Set `BANKLEDGER_DATA` to use a different data folder and `BANKLEDGER_PORT` to use a different port (default 8765). To include a real statement in the tests, set
`BL_SAMPLE_PDF` (and `BL_SAMPLE_PASSWORD` if needed) for that run.

Browser edition: `web/` (worker, page bridge, AES stand-in for pdfminer), `tools/build_web.py` builds `dist/`.

Backend: Python, FastAPI, SQLite, pdfplumber, openpyxl. Frontend: plain HTML/CSS/JS with no build step.
The Poppins font is bundled under the SIL Open Font License. Colours: slate and navy with trust blue and profit green.
