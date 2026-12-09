# Ledger: local financial analytics platform
### Feasibility assessment, solution design and development plan (for approval)

*Working name: "Ledger". Status: proposal, no code written yet. Date: 9 Dec 2026.*

---

## 1. Executive summary

**Verdict: feasible, with no AI, no internet and no recurring cost.** Bank statement categorisation is mostly a pattern-recognition problem, not a language-understanding one. Indian bank narrations follow fairly fixed shapes (`UPI/…/payee/VPA/…`, `NEFT CR-…`, `ACH D- …`, `POS 4xxx …`), merchants repeat, and your own behaviour repeats. A deterministic engine handles this well: parser templates, a merchant dictionary, rules, fuzzy matching and a "memory" that learns from every correction.

Expected accuracy:

| Stage | Auto-categorised with high confidence | Notes |
|---|---|---|
| First statement, built-in knowledge only | ~55–70% | Named merchants, salary, ATM, EMI, interest and charges get caught. P2P UPI to people's names does not. |
| After reviewing 1–2 months | ~85–90% | Your corrections become counterparty memories and rules. |
| Steady state (3+ months) | ~92–97% | Pending items are mostly one-off payees and new merchants. |

The review workspace exists to close that gap quickly. Grouping by counterparty means one decision often clears 10–40 transactions.

---

## 2. Feasibility: what works without AI, and the honest limitations

### What works well
- **Structured parsing** of CSV/XLS/XLSX exports and text-based PDF statements.
- **Channel detection** (UPI, NEFT, IMPS, RTGS, NACH/ACH, ECS, ATM, POS, card, cheque, interest, charges, TDS, reversals) from fixed narration codes. This is close to 100% reliable.
- **Merchant recognition** from a curated local dictionary of aliases (e.g. `BUNDL TECHNOLOGIES` → Swiggy, `ZOMATO MEDIA` → Zomato, `IRCTC`, `BESCOM`, `AMAZON PAY`).
- **Learning by memory.** Every manual classification is stored against a normalised counterparty fingerprint, so the next transaction from that payee is categorised automatically.
- **Statistical detection**: recurring payments, subscriptions, EMIs, salary cycles, self-transfers between your own accounts, anomalies and duplicates. All of this is plain arithmetic.

### Limitations (please read)
1. **Payments to individuals carry no meaning.** `UPI/RAMESH KUMAR/ramesh@okaxis` could be rent, a loan to a friend, a maid's salary or splitting a dinner bill. No system, AI or not, knows this until you tell it once. After that, memory handles it. Amount and timing heuristics (same amount around the 1st of each month suggests rent) can *suggest*, but only as low confidence.
2. **New merchants are unknown until seen.** A new café named "Brew & Co" is unknown. Keyword heuristics ("CAFE", "BREW", "RESTAURANT") will often guess correctly but are flagged for review.
3. **Scanned or image PDFs** need OCR. Tesseract runs fully offline and is free, but accuracy on low-quality scans is about 90–97% per character, so balance validation (see §5) is essential. Text-based PDFs, which most banks issue today, need no OCR.
4. **Each bank's PDF layout needs a template.** A generic table detector handles many layouts. Unusual ones need a one-time column-mapping step (a wizard, no coding). Banks occasionally change layouts, and the balance check will catch that.
5. **Truncated narrations.** Some banks cut narrations at 30–40 characters, which limits what can be extracted.
6. **Split-purpose transactions** (one Amazon order containing groceries and electronics) cannot be inferred. A manual "split transaction" feature is provided.
7. **Credit card statements** have different semantics (purchases, payments, reversals, EMI conversions). These are supported, but as a separate statement type.

### On "AI": a clear line
The plan uses **no LLMs, no cloud APIs and no pretrained models**. Optionally (off by default), a tiny **Naive Bayes text classifier** could be trained *only on your own reviewed transactions*, on your machine, in milliseconds. This is 1960s-era statistics and not an AI dependency, but if you want a strictly rule-based system, leave it off. Nothing else changes.

---

## 3. How recognition and categorisation work

### 3.1 Pipeline

```
File ─▶ Detect format & bank ─▶ Extract rows ─▶ Normalise ─▶ Validate balances
     ─▶ De-duplicate ─▶ Parse narration ─▶ Resolve counterparty ─▶ Categorise (cascade)
     ─▶ Assign confidence & status ─▶ Store ─▶ Import summary ─▶ Review workspace
```

### 3.2 Narration parsing (the "understanding" step)
Each narration is tokenised by bank- and channel-specific grammars into structured fields:

| Raw narration | Channel | Counterparty | Handle / Ref | Note |
|---|---|---|---|---|
| `UPI/434512345678/SWIGGY/swiggy.rzp@axisbank/Payment` | UPI-P2M | Swiggy | swiggy.rzp@axisbank | Payment |
| `NEFT CR-HDFC0000123-ACME TECH PVT LTD-SALARY NOV` | NEFT-CR | Acme Tech | HDFC0000123 | SALARY NOV |
| `ACH D- LIC OF INDIA-12345678` | NACH-DR | LIC of India | 12345678 | — |
| `POS 4598XXXX1234 DMART AVENUE PUNE` | POS | DMart | card ••1234 | Pune |
| `INT.PD:31-12-2026` | Interest | Bank | — | — |

Cleaning rules remove reference numbers, dates, city suffixes, legal suffixes (`PVT LTD`, `LLP`), payment-gateway prefixes (`RZP*`, `PAYU*`, `CCAvenue`) and casing differences, producing a stable **counterparty fingerprint** such as `swiggy` or `ramesh kumar|ramesh@okaxis`.

### 3.3 Categorisation cascade (first confident match wins, every step is explainable)

| # | Layer | Source | Confidence |
|---|---|---|---|
| 1 | **User exact rule** | Rules you created ("this VPA = Rent") | 1.00 |
| 2 | **User pattern rule** | Contains / starts-with / regex / VPA / amount range / debit-credit / account / day-of-month conditions | 0.95 |
| 3 | **Counterparty memory** | How you classified this fingerprint before (weighted by recency and consistency; 9/10 votes for "Groceries" gives 0.90) | 0.60–0.95 |
| 4 | **Merchant dictionary** | Built-in about 1,500 Indian merchants and aliases, extendable | 0.85 |
| 5 | **Channel and keyword heuristics** | ATM → Cash; `INT.PD` → Interest income; `SAL`/`SALARY` credit → Salary; keywords such as `PHARMA`, `HOSPITAL`, `FUEL`, `PETROL`, `ELECTRICITY` | 0.55–0.80 |
| 6 | **Fuzzy match** | Token-set / Jaro-Winkler similarity ≥ 0.88 to a known counterparty (handles `SWIGGY INSTAMART` vs `SWIGGYINSTAMART BLR`) | 0.50–0.80 |
| 7 | **Structural signals** | Recurring pattern (EMI / subscription / rent), self-transfer pairing, reversal pairing, refunds | Suggestion only |
| 8 | *(optional)* Local Naive Bayes | Trained on your reviewed data only | ≤ 0.75 |

**Status assignment**
- Confidence ≥ **0.80**, no conflict → **Categorised** (auto, not yet human-confirmed).
- Confidence < 0.80, conflicting layers, or no match → **Pending** (flagged with a reason: *Unknown payee*, *Low confidence*, *Ambiguous: two rules matched*, *Unusual amount for this merchant*).
- A human confirms or reclassifies → **Reviewed**.

The threshold can be changed in settings. Every transaction shows *why* it got its category ("Matched merchant dictionary: Swiggy → Food › Online delivery").

### 3.4 Handling the three hard cases

**Unfamiliar transactions.** They go to Pending, grouped by counterparty fingerprint, with the top three suggestions from layers 5–7 and the reason for each. One decision can be saved as a memory (default) or promoted to a rule.

**Inconsistent bank descriptions.** Normalisation plus fuzzy matching collapses variants (`AMAZON PAY INDIA`, `AMZN MKTP IN`, `Amazon.in*`) into one canonical counterparty. A **Counterparty manager** lets you merge or split counterparties manually, and the merge is remembered.

**Multiple statement formats.**
- **Bank profiles** for common Indian banks (HDFC, ICICI, SBI, Axis, Kotak to start; more added from your samples). Each profile holds header fingerprints, column map, date format, Dr/Cr convention and narration grammar.
- **Auto-detection** using header keywords and layout signature.
- **Generic fallback**: heuristic table detection plus a **column-mapping wizard** (pick the Date, Narration, Debit, Credit and Balance columns). This is saved as a new profile, so it is only asked once.
- **Formats**: CSV, XLS, XLSX, text PDF, password-protected PDF (you type the password locally) and scanned PDF (offline OCR, optional).

---

## 4. Technical approaches compared

| | **A. Browser-only app** | **B. Local web app (recommended)** | **C. Desktop app (Tauri)** | **D. Excel / Power BI** |
|---|---|---|---|---|
| Stack | React + IndexedDB, all in browser | Python (FastAPI) + SQLite backend, React UI at `http://127.0.0.1` | Rust shell + React UI + SQLite | Spreadsheet formulas / Power Query |
| PDF parsing quality | Medium (pdf.js) | **Best** (pdfplumber + camelot-style table logic) | Medium–good | Poor |
| Analytics at scale (50k+ txns) | OK | **Excellent** (SQL) | Excellent | Slow |
| Data durability | Risky (browser storage can be cleared) | **One `.db` file** that is easy to back up | One file | Files |
| Encryption at rest | Hard | SQLCipher / passphrase | SQLCipher | Workbook password |
| Install | None | Python once; double-click `start` | Installer | Office licence |
| Premium interactive UI | Yes | **Yes** | Yes | No |
| Build effort | Low–medium | **Medium** | High | Low, but dead end |

**Recommendation: B, a local web app.**
- Bank PDF extraction is the hardest technical risk, and Python's PDF tooling is the strongest available.
- SQLite makes CA-grade analytics (period comparisons, running balances, ledger views) fast and auditable.
- It runs in your browser at `127.0.0.1` only, invisible to the network.
- Later, it can be packaged into a single Windows `.exe` (PyInstaller) or wrapped in Tauri without rewriting anything.

**Proposed stack**

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy, SQLite (WAL mode) |
| Parsing | pdfplumber, openpyxl / xlrd, pandas; optional Tesseract (offline) for scans |
| Matching | rapidfuzz (fuzzy), custom narration grammars |
| Frontend | React + TypeScript + Vite, TanStack Table (virtualised grids), TanStack Query |
| Charts | Apache ECharts (Sankey, treemap, calendar heatmap, waterfall, large datasets) |
| Styling | Tailwind with design tokens from the chosen direction; fonts **bundled locally** (no Google Fonts calls) |
| Testing | pytest with anonymised sample statements per bank; Playwright for UI flows |
| Launch | `start.bat` runs the server and opens the browser. Later: one-file `.exe` |

---

## 5. Data extraction and integrity (the CA layer)

Bad data destroys trust in a dashboard, so every import runs these checks:

1. **Running balance validation**: `prev_balance − debit + credit = balance` for every row. Any break pinpoints a parsing error or missing page.
2. **Opening / closing tie-out** against the statement summary, where present.
3. **Period continuity**: flags gaps between consecutive statements of the same account ("No data 14 Mar–31 Mar").
4. **Duplicate detection** across overlapping uploads (hash of account + date + amount + normalised narration + balance), with a "possible duplicate" queue for near-matches.
5. **Reversal and refund pairing** (failed UPI reversals, merchant refunds) so they don't inflate spend.
6. **Self-transfer matching** between your own accounts (debit in A matches credit in B within 3 days), excluded from income and expense.
7. **Import report**: rows read, rows rejected (with reason), balance check pass/fail, date range, and the auto-categorised percentage.

Imports are **atomic and reversible**: "Undo this import" removes exactly that statement's rows and their history.

---

## 6. Transaction review workflow

### 6.1 Flow

```
Upload ─▶ Import report ─▶ "241 of 312 categorised automatically (77%).
                            71 need review, grouped into 18 payees." ─▶ [Start review]
                                                                │
           ┌────────────────────────────────────────────────────┘
           ▼
   REVIEW WORKSPACE ── tabs: Pending (71) · Categorised (241) · Reviewed (1,204)
           │
           ├─ Group by: Counterparty (default) · Category · Date · Amount · Flag reason
           ├─ Select one / many / whole group ─▶ choose category (search or create inline)
           │        └─ "Apply to similar?" ─▶ Rule builder with LIVE preview
           │                 scope: ○ this only  ○ + past matches (23)  ○ + future  ● both
           ├─ Confirm auto-categorised items in bulk ("Looks right" → Reviewed)
           ├─ Split transaction · Add note / tag · Mark as personal/business · Exclude
           └─ Every action → history entry → undo toast (Ctrl+Z) → dashboard refreshes live
```

### 6.2 Statuses

| Status | Meaning | How it gets there | Leaves when |
|---|---|---|---|
| **Pending** | Needs your decision | No match, confidence < threshold, conflict, anomaly | You categorise it, or a new rule covers it |
| **Categorised** | System is confident but you haven't confirmed | Cascade ≥ threshold | You confirm (→ Reviewed) or change it |
| **Reviewed** | Human-verified, locked against auto-changes | You confirmed or reclassified it | You edit it, or explicitly re-run rules with "include reviewed" |

Reviewed items are never silently overwritten by a new rule. The rule preview shows them separately ("12 reviewed transactions would change; include them?").

### 6.3 Workspace features
- **Split-pane layout**: grouped list on the left; detail panel on the right with raw narration, parsed fields, suggestion and reason, payee history mini-chart, and similar transactions.
- **Keyboard-first**: `J/K` to move, `1–9` for pinned categories, `/` to search categories, `Enter` to confirm, `R` for rule, `S` for split, `Ctrl+Z` to undo.
- **Inline category creation**: type a name that doesn't exist and choose "Create *Pet Care* under *Lifestyle*", with icon and colour.
- **Rule builder**: conditions (narration contains / regex / counterparty / VPA / amount between / debit-credit / account / weekday / day-of-month), action (category, subcategory, tags, mark transfer, exclude), priority, and a **live match preview** before saving.
- **Progress indicator**: ring and bar ("Nov 2026: 89% reviewed · 34 pending · est. 4 min"), per statement and overall. A celebration state appears at 100%.
- **Classification history**: a per-transaction timeline ("Auto: Shopping (dictionary, 0.85) → You: Groceries · 3 Dec 14:02 → Rule #12 applied"). A global audit log can be filtered and **reverted** (single entry, or a whole bulk action / rule application at once).
- **Rule management**: list with hit counts, last-matched date, conflicts detector (two rules matching the same transactions with different outcomes), enable/disable, and delete with "revert affected transactions to their previous state".
- **Live dashboard**: every change invalidates cached aggregates, so charts update instantly without a page reload.

---

## 7. Local storage design (SQLite)

| Table | Key fields |
|---|---|
| `accounts` | id, bank, type (savings/current/credit card/wallet), masked number, nickname, currency, opening balance |
| `imports` | id, account, file name, file hash, bank profile, period, row counts, validation result, imported_at |
| `bank_profiles` | id, bank, detection signature, column map, date format, narration grammar, version |
| `transactions` | id, account, import, date, value date, amount (signed, paise integer), balance, raw narration, channel, counterparty_id, category_id, confidence, status, source layer, flags, notes, excluded, transfer_pair_id, parent_id (splits) |
| `counterparties` | id, canonical name, fingerprints[], VPAs[], merchant_id, default category |
| `merchants` | built-in dictionary plus your additions: aliases, category, logo initial |
| `categories` | id, parent_id, name, type (income/expense/transfer/investment), icon, colour, behaviour (fixed/variable/discretionary), tax tag |
| `rules` | id, conditions JSON, actions JSON, priority, scope, enabled, hit count, created_by |
| `classification_history` | id, txn_id, old → new category/status, actor (system/rule/user), rule_id, batch_id, timestamp |
| `tags`, `txn_tags` | free-form labels (Trip-Goa-2026, Business, Reimbursable) |
| `budgets`, `goals` | monthly/annual limits per category; savings goals |

Money is stored as **integer paise** (no floating-point errors). The `batch_id` in history makes "undo this bulk action" a single operation.

---

## 8. Dashboard and analytics (premium scope)

Global controls on every page: **period** (month / quarter / **Indian FY Apr–Mar** / custom), **accounts**, **compare to** (previous period / same period last year), **include transfers** toggle. Every chart **drills down** to the underlying transactions.

### 8.1 Overview ("Command Centre")
- KPI strip: Income, Expenses, Net cash flow, **Savings rate**, Avg daily spend, Cash runway (months of expenses covered by balances), with period-over-period deltas and sparklines.
- Combined balance across accounts over time, with minimum-balance breach markers.
- **Sankey**: income sources → spending groups → subcategories, plus savings.
- Top movers: categories with the largest change vs the comparison period.
- "Needs attention" panel: pending reviews, anomalies, new subscriptions, price increases, balance-check failures.

### 8.2 Cash flow
- Monthly **waterfall** (opening balance → inflows → outflows → closing balance).
- Income vs expense bars with net line; 12-month rolling trend.
- **90-day cash-flow forecast** built from detected recurring items (salary, EMIs, rent, SIPs, subscriptions) plus average variable spend, with a confidence band.

### 8.3 Spending intelligence
- Category **treemap / sunburst** (category → subcategory → merchant).
- **Calendar heatmap** of daily spend; weekday × week-of-month pattern grid.
- Merchant leaderboard with frequency, average ticket and trend.
- **Fixed vs variable vs discretionary** split; **Needs / Wants / Savings** (50/30/20) vs targets.
- **Anomaly detection**: transactions more than 2.5σ above that category's or merchant's norm, and first-time large payees.
- Lifestyle-creep indicator: discretionary spend growth vs income growth.

### 8.4 Recurring and commitments
- Auto-detected subscriptions, EMIs, SIPs, insurance premiums and rent, with frequency, next expected date and **annualised cost**.
- **Price-change alerts** ("Netflix ₹649 → ₹799") and **missed or late recurring** items.
- Forgotten-subscription flag: still billing with no matching activity tag.
- Commitment ratio: fixed obligations ÷ income (a lender-style FOIR view).

### 8.5 Income analysis
- Salary stability (date drift, amount changes, bonus detection).
- Other income: interest, dividends, refunds, rent received, reimbursements.
- Income concentration (share from the largest source).

### 8.6 Counterparty ledger (CA-style party ledger)
- A ledger per person or entity: all debits and credits, running net balance, and a "**Who owes whom**" view for friends and family lending, with settlement tracking.

### 8.7 Tax and compliance view (Indian FY)
- **Deduction tracker**: 80C (LIC, PPF, ELSS SIPs, tuition, home-loan principal tagged), 80D (health insurance), 80G (donations), HRA (rent paid with landlord ledger), 24(b) home-loan interest (if tagged), against limits.
- **Interest income summary** (savings vs FD) for 80TTA/80TTB and ITR schedules; TDS entries seen in statements.
- **High-value transaction watch**: cash deposits and withdrawals and large transactions that typically appear in AIS/SFT reporting, for awareness.
- Business vs personal tagging for professionals, with a GST-relevant expense listing.
- One-click **ITR working-paper export** (Excel).
- Disclaimer: this is an aid, not tax advice.

### 8.8 Budgets, goals and health
- Category budgets with pace tracking ("62% spent, 48% of month elapsed").
- Savings goals with projected completion date.
- **Financial health score** (0–100) from savings rate, emergency-fund months, commitment ratio, spend volatility and budget adherence, with the formula shown transparently.

### 8.9 Explorer and reports
- A full transaction explorer: virtualised table, saved filters, column chooser, multi-sort, inline edit and global search (`Ctrl+K`).
- Pivot view (category × month) with Excel-like export.
- **Monthly / annual PDF report** (print-styled page) and CSV/XLSX export.
- Data-quality panel: balance checks, coverage gaps, duplicate queue, review completeness.

---

## 9. Data privacy and security

- **Local only**: server binds to `127.0.0.1`. No outbound network calls, no telemetry, no CDNs. Fonts, icons and chart libraries are bundled. An automated test asserts zero external requests.
- **Encryption at rest (optional)**: database encrypted with a passphrase (SQLCipher). The app unlocks on start and auto-locks after inactivity.
- **Original files**: by default, parsed and *not* kept. Optionally archived in an encrypted folder.
- **PDF passwords** are used in memory only and never stored.
- **Masking**: account and card numbers are shown masked (`••1234`). A "privacy blur" hotkey hides amounts for screen-sharing.
- **Backups**: one-click encrypted backup and restore of the single `.db` file. Optional auto-backup to a folder of your choice (e.g. an external drive).
- **Full export and delete**: export everything as XLSX/JSON; "erase all data" removes the DB.

---

## 10. Design directions (from UI/UX Pro Max)

I generated these with the skill's `--design-system` search across five product queries. Three came back on target. For the other two, the skill's suggestion was off-fit (it returned handwritten or landing-page styles), so I kept its palette or layout output and replaced the typography. Those overrides are marked ✱. Open **`design-directions.html`** in this folder to see each one rendered as a mini dashboard.

| # | Direction | Mood | Palette (skill tokens) | Typography | Best for |
|---|---|---|---|---|---|
| 1 | **Obsidian Ledger** (Dark Swiss fintech) | Serious, trustworthy, Bloomberg-meets-private-bank | Slate `#0F172A` bg · amber `#F59E0B` primary · violet `#8B5CF6` accent · border `#334155` | IBM Plex Sans + Plex Mono for figures | Daily power use; long sessions |
| 2 | **Private Banking** (light luxury editorial) | Refined, calm, wealth-report feel | Stone `#FAFAF9` bg · ink `#1C1917` · gold `#A16207` accent · border `#D6D3D1` | Cormorant (headlines and big numbers) + Montserrat (UI) | Monthly reports; "my wealth" storytelling |
| 3 | **Audit Terminal** (data-dense, keyboard-first) | Precise, technical, zero-chrome | Near-black `#020617` · green `#22C55E` accent · slate panels | Fira Code (numbers, tables) + Fira Sans | Fast review sessions; CA power user |
| 4 | **Clarity** (light data-dense dashboard) | Clean, bright, approachable | `#F8FAFC` bg · royal blue `#1E40AF` · amber `#D97706` accent · border `#DBEAFE` | IBM Plex Sans ✱ | Everyday readability; printing |
| 5 | **Aurora Glass** (layered glassmorphism, dark) | Modern, vibrant, premium consumer fintech | Navy `#0F172A` · blue `#1E40AF`/`#3B82F6` · emerald `#059669` | Inter + JetBrains Mono ✱ (replaces the skill's Caveat/Quicksand) | Wow factor; showcase visuals |

**My recommendation: 1 (Obsidian Ledger) as the default theme, with 4 (Clarity) as its light mode.** They share a type system and layout (app shell with sidebar, filterable table and detail panel, which is the skill's recommended pattern for this product type), so dark/light switching is just a token swap. Direction 2's serif styling can be reused for the **PDF/print reports**, which gives the "private wealth report" feel exactly where it matters.

Rules applied in every direction (from the skill's priority list): 4.5:1 contrast, tabular numerals for all money, colour plus icon/sign for gains and losses (never colour alone), visible focus rings, `prefers-reduced-motion` respected, and SVG icons (no emoji).

---

## 11. Seed category taxonomy (editable)

- **Income**: Salary · Bonus · Business/Professional · Interest · Dividends · Rent received · Refunds & cashback · Reimbursements · Gifts received · Other
- **Housing**: Rent · Maintenance/society · Home-loan EMI · Repairs · Furnishing
- **Utilities**: Electricity · Water · Gas/LPG · Mobile · Broadband · DTH/OTT
- **Food**: Groceries · Online delivery · Dining out · Cafés
- **Transport**: Fuel · Cab/auto · Metro/rail · Flights · Parking/tolls (FASTag) · Vehicle service · Vehicle EMI
- **Shopping**: Online marketplaces · Clothing · Electronics · Home & kitchen
- **Health**: Pharmacy · Doctor/hospital · Diagnostics · Health insurance · Fitness
- **Insurance**: Life · Health · Vehicle · Term
- **Investments** (asset movement, not expense): SIP/Mutual funds · Stocks · PPF/EPF/NPS · FD/RD · Gold
- **Debt**: Credit card payment (transfer) · Personal-loan EMI · Interest & charges
- **Family & personal**: Education · Childcare · Household help · Personal care · Gifts given · Donations
- **Lifestyle**: Entertainment · Subscriptions · Travel & holidays · Hobbies
- **Banking**: Charges & fees · GST on charges · TDS · ATM cash withdrawal
- **Transfers** (excluded from P&L): Self-transfer · Wallet top-up · Lent/borrowed (tracked in party ledger)
- **Taxes**: Income tax / advance tax · Property tax · Other govt fees

---

## 12. Implementation plan

| Phase | Scope | Deliverable |
|---|---|---|
| **0. Foundations** | Repo, FastAPI + React scaffold, SQLite schema and migrations, design tokens for the chosen direction, `start.bat` | App shell opens locally, empty states |
| **1. Ingestion** | CSV/XLSX importer, PDF extraction, bank profiles for your banks, column-mapping wizard, balance validation, dedupe, import report, undo import | Your real statements import cleanly with checks |
| **2. Categorisation engine** | Narration grammars, fingerprinting, merchant dictionary, cascade with confidence and reasons, recurring / self-transfer / reversal detection, seed taxonomy | Auto-categorisation with explanations |
| **3. Review workspace** | Tabs and statuses, grouping, bulk actions, inline category creation, rule builder with live preview, history and revert, progress, shortcuts | Full review workflow |
| **4. Core dashboard** | Global filters, Overview, Cash flow, Spending, Explorer, drill-downs, live refresh | Daily-usable analytics |
| **5. Advanced analytics** | Recurring and commitments, income, party ledger, tax view, budgets and goals, forecast, anomalies, health score | Premium analyst features |
| **6. Hardening** | Encryption, backup/restore, reports (PDF/XLSX), privacy blur, performance (50k+ txns), test suite with anonymised samples, optional `.exe` packaging | Release-ready local app |

Each phase ends with a working build you can try, so priorities can be adjusted between phases.

---

## 13. What I need from you to start

1. **Approval** of the approach (B: local web app) and a design direction (or a mix).
2. **Your banks and cards**, e.g. HDFC savings, ICICI credit card, and which formats you usually download (PDF/XLS/CSV).
3. **One sample statement per bank/format.** Ideally anonymise it, or I can build an anonymiser as the first tool so real data never needs to leave your machine or be edited by hand. This is the single biggest factor in parser quality.
4. Whether you want the optional local Naive Bayes layer, or a strictly rule-based system.
5. Whether Python 3.12 is acceptable as a one-time install (it appears to already be present on this machine).
