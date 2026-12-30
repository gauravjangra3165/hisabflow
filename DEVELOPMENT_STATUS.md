# HisabFlow — Development Status

## Checkpoint Summary

| Checkpoint | Scope | Status |
| --- | --- | --- |
| Checkpoint 1 | Project setup, backend foundation, responsive UI shell, docs | **Completed & Verified** |
| Checkpoint 2 | Authentication, RBAC, multi-tenant business isolation, 20 SQLAlchemy models, Alembic migrations, frontend auth UI | **Completed & Verified** |
| Checkpoint 3 | Customer management, invoice automation, Decimal GST calculations, lifecycle rules, ReportLab PDF generation | **Completed & Verified** |
| Checkpoint 4 | Payment management, partial/full/multi payments, receipts, statements, overdue tracking, audit-safe voiding, WhatsApp reminders | **Completed & Verified** |
| Checkpoint 5 | Expense management, vendor tracking, receipt attachments, double-entry bookkeeping, chart of accounts, ledgers, P&L & trial balance reports | **Completed & Verified** (waiting for approval before Checkpoint 6) |
| Checkpoint 6–8 | Cash flow analytics, GST reports, AI financial assistant | Pending user approval |

---

## Checkpoint 5 — Completed Work

### 1. Database Migration (`0003_expenses_bookkeeping`)
- Extended `expenses` (`backend/app/models/expenses.py`):
  - `expense_number` (`String(64)`, unique per business — sequential `EXP-YYYY-0001`).
  - `paid_at` (`Date`), `cgst_amount`, `sgst_amount`, `igst_amount` (`Numeric(18, 2)`).
  - `is_cogs` (`Boolean`) for Cost of Goods Sold vs Operating Expense separation in P&L.
  - `is_archived` (`Boolean`, indexed with `business_id`), `archived_at`, `archive_reason` for audit-safe soft archive.
- Extended `journal_entries` (`backend/app/models/accounting.py`):
  - `reverses_entry_id` (`FK -> journal_entries.id`, named `fk_journal_entries_reverses_entry_id`, `ON DELETE SET NULL`).
  - `idempotency_key` (`String(160)`, unique per business — guarantees zero double-counting of automated postings).
  - Composite index `ix_journal_entries_business_source`.
- Verified `upgrade head` → `downgrade 0002_payment_tracking` → `upgrade head` round-trip and applied to local `backend/hisabflow_dev.db`.

### 2. Double-Entry Accounting Engine & Receipt Storage (`backend/app/services/`)
- `accounting.py`:
  - Auto-seeds a 22-account Indian SMB **Chart of Accounts** (`1000`–`5900`) per business idempotently.
  - Strictly enforces balanced double-entry postings (`sum(debits) == sum(credits)`, `total > 0`, ≥ 2 lines, no negative lines, no dual-sided lines, tenant-scoped accounts).
  - Idempotent automatic postings for:
    - Invoice finalization (`Dr AR / Cr Revenue / Cr Output CGST, SGST, IGST`)
    - Invoice cancellation reversal (blocks cancellation if active non-voided payments exist)
    - Payment receipt (`Dr Cash or Bank / Cr AR`)
    - Payment void reversal (`Dr AR / Cr Cash or Bank`)
    - Expense recognition (`Dr Expense or COGS + Input GST if ITC eligible / Cr Accounts Payable`)
    - Expense settlement / payment (`Dr Accounts Payable / Cr Cash or Bank`)
    - Expense edit/correction (reverses old entry + posts corrected entry) and archive/reversal
- `storage.py`:
  - Safe local receipt upload storage under `backend/uploads/{business_id}/receipts/` (git-ignored) with MIME validation (`PDF`, `PNG`, `JPG`, `WEBP`), 10 MB limit, path-traversal protection, and SHA-256 checksum stored in `Document`.

### 3. Backend APIs (`backend/app/api/routes/`)
- `vendors.py` — `GET/POST /api/v1/businesses/{business_id}/vendors` with real billed/paid/payable balances.
- `expenses.py` — CRUD, search & multi-filter (`category`, `vendor_id`, `payment_method`, `status`, `archive_state`, date range), `GET /reports` (total, tax, ITC, paid/unpaid, category-wise, monthly), `POST /{id}/mark-paid`, `POST /{id}/archive` (reverses accounting & removes inward `GSTRecord`), `POST /{id}/receipts` (upload), `GET /{id}/receipts/{doc_id}` (tenant-scoped download).
- `bookkeeping.py` — `GET/POST /accounts`, `GET /summary` (Revenue, COGS, Gross Profit, Operating Expenses, Total Expenses, Net Profit, Monthly Expenses, Trial Balance check), `GET/POST /journal-entries`, `POST /journal-entries/{id}/reverse`, `GET /general-ledger` (filter by account/date, running balance), `GET /ledgers/{sales|purchases|expenses|payments}`, `GET /customer-balances`, `GET /vendor-balances`.
- Wired `invoices.py` and `payments.py` to post/reverse journal entries automatically and blocked cancelling invoices that still have active non-voided payments (`409`).

### 4. Frontend UI (`frontend/`)
- `src/app/expenses/page.tsx` — KPI summary cards, category-wise horizontal bar chart, monthly column chart, search & filters, receipt attachment links, **Mark Paid**, **Edit/Correct** (audit reason), and **Archive & Reverse** modal.
- `src/components/expenses/expense-form-modal.tsx` — add/edit modal with inline quick-add vendor, GST rate, ITC/IGST/COGS toggles, payment method/status, correction reason, and optional receipt file upload.
- `src/app/bookkeeping/page.tsx` — P&L & Trial Balance KPI banner (`Trial Balance Balanced` badge), Chart of Accounts (+ custom account modal), Journal Entries (+ balanced manual entry modal & reverse modal), General Ledger (account filter + running balance), Sub-Ledgers (`Sales`, `Purchases`, `Expenses`, `Payments`), and Customer/Vendor Balances.
- Extended `src/lib/api.ts` with typed clients for all Checkpoint 5 endpoints.

---

## Verification Executed

1. **Backend `pytest`** (`backend/.venv/Scripts/python.exe -m pytest`):
   - **Result:** `32 passed, 23 warnings in 30.92s`
   - Checkpoint 5 suite (`tests/test_expenses_and_bookkeeping.py`) verified:
     - Full double-entry cycle (invoice → idempotent re-post guard → partial payment → cancel-with-payment blocked `409` → COGS ITC expense paid → OpEx unpaid AP → mark paid)
     - Exact P&L & Trial Balance (`Revenue 10,000`, `COGS 2,000`, `Gross Profit 8,000`, `OpEx 1,000`, `Total Expenses 3,000`, `Net Profit 7,000`, balanced trial balance, exact account balances)
     - Sub-ledgers (`sales`, `purchases`, `expenses`, `payments`), customer & vendor balances
     - Expense edit/correction reverses old JE & posts new JE (total stays `1,500`, zero double-counting)
     - Receipt upload/download (`image/png`) + disallowed MIME rejected (`400`)
     - Expense archive reverses accounting entries and deletes inward `GSTRecord`
     - Unbalanced manual journal entry rejected (`400`); balanced entry posted & reversed
     - Finalized unpaid invoice cancellation reverses revenue back to `0`
     - Cross-business tenant isolation on expenses, vendors, receipts, accounts, journal entries, and reports (`403`/`400`)
   - Non-blocking warnings: `StarletteDeprecationWarning` (`httpx` vs `httpx2`) and Alembic `path_separator` notice.
2. **Frontend TypeScript & Production Build** (`npm run typecheck` + `npm run build`):
   - **Result:** Passed — 0 errors, all 17 static & dynamic routes compiled.
3. **Live Server Smoke Test** (FastAPI `:8004` + Next.js `:3004`):
   - `/health` (`200`), all Checkpoint 5 OpenAPI routes present, and HTTP `200` on `/expenses`, `/bookkeeping`, `/payments`, `/invoices`, `/customers`, and `/`.

---

## Known Limitations

1. **PostgreSQL not installed locally:** Running against `backend/hisabflow_dev.db` (SQLite) for local testing. Run `alembic upgrade head` against PostgreSQL once installed (and resolve `psycopg-binary` DLL policy or switch to `pg8000` on Windows).
2. **Receipt files stored on local disk:** Saved inside `backend/uploads/` (git-ignored). Object storage (S3/R2/GCS) can be swapped in behind `app/services/storage.py` for multi-instance cloud deployments.
3. **Previously recorded Checkpoint 3/4 entries:** If `hisabflow_dev.db` already had invoices/payments created before Checkpoint 5, they predate automatic journal posting; new invoices, payments, and expenses post double-entry journals automatically.

---

## Next Step
Waiting for user approval before starting **Checkpoint 6**.
