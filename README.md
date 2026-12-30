# HisabFlow

AI-powered financial management SaaS for Indian small businesses, freelancers, and digital agencies.

HisabFlow is being developed across **8 checkpoints**. This repository is currently at **Checkpoint 1: Project Setup & Foundation**.


## Live Demo

- **Frontend:** [HisabFlow](https://hisabflow-ebon.vercel.app)
- **Backend API:** [Render Backend](https://hisabflow-backend.onrender.com)
- **API Documentation:** [Swagger UI](https://hisabflow-backend.onrender.com/docs)
- **Health Check:** [Backend Status](https://hisabflow-backend.onrender.com/health)

## Tech Stack

- **Frontend:** Next.js (App Router), React, TypeScript, Tailwind CSS
- **Backend:** Python, FastAPI, Pydantic Settings, SQLAlchemy 2.0
- **Database:** PostgreSQL (`psycopg` v3 driver)
- **Testing:** `pytest` (backend), TypeScript type-checking & Next.js production build (frontend)
- **Currency:** INR (`₹`)

## Project Structure

```text
hisabflow/
├── .env.example                 # Root environment variable reference (no secrets)
├── .gitignore
├── README.md
├── DEVELOPMENT_STATUS.md
├── backend/
│   ├── .env.example             # Backend environment variable template
│   ├── pyproject.toml           # pytest configuration
│   ├── requirements.txt         # Python dependencies
│   ├── app/
│   │   ├── main.py              # FastAPI app factory, CORS, exception handlers
│   │   ├── core/                # Settings, logging, error handlers
│   │   ├── db/                  # SQLAlchemy Base, engine, session, health check
│   │   ├── api/                 # API router & route handlers (/health, /api/v1/health)
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── models/              # Future SQLAlchemy ORM models
│   │   └── services/            # Future business logic services
│   └── tests/                   # pytest suite
└── frontend/
    ├── .env.example             # Frontend environment variable template
    ├── package.json
    ├── next.config.ts
    ├── tailwind.config.ts
    ├── tsconfig.json
    └── src/
        ├── app/                 # Next.js App Router pages (9 workspace routes)
        ├── components/          # Reusable UI, layout, health & settings components
        └── lib/                 # API client, navigation config, utilities
```

## Prerequisites

- **Node.js** 20+ (with `npm`)
- **Python** 3.11+
- **PostgreSQL** 14+ (optional for initial health check; required before database-backed checkpoints)

## Environment Configuration

Never commit real `.env` files or credentials to version control.

1. **Backend:** Copy `backend/.env.example` to `backend/.env` and update values as needed:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
   Key variables:
   - `APP_NAME` — API display name (default: `HisabFlow API`)
   - `APP_ENV` — environment name (default: `development`)
   - `LOG_LEVEL` — `INFO`, `DEBUG`, `WARNING`, `ERROR`
   - `DATABASE_URL` — PostgreSQL SQLAlchemy URL using `psycopg` v3, for example:
     `postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/hisabflow`
     Leave blank if PostgreSQL is not yet installed; `/health` will report `"not_configured"`.
   - `CORS_ORIGINS` — comma-separated allowed frontend origins (default: `http://localhost:3000,http://127.0.0.1:3000`)

2. **Frontend:** Copy `frontend/.env.example` to `frontend/.env.local`:
   ```powershell
   Copy-Item frontend\.env.example frontend\.env.local
   ```
   Key variable:
   - `NEXT_PUBLIC_API_BASE_URL` — base URL of the FastAPI server (default: `http://localhost:8000`)

## PostgreSQL Setup (Local)

If PostgreSQL is not yet installed on your machine:

1. Install PostgreSQL 14+ from https://www.postgresql.org/download/windows/ (or run a local PostgreSQL container with Docker).
2. Create a database named `hisabflow` and a dedicated database user with a strong password.
3. Set `DATABASE_URL` in `backend/.env`:
   ```env
   DATABASE_URL=postgresql+psycopg://YOUR_USER:YOUR_PASSWORD@localhost:5432/hisabflow
   ```
4. Restart the FastAPI server and check `http://localhost:8000/health` (or click **Re-check connection** on the Dashboard / Settings page).

> **Windows note:** If Windows Application Control / Smart App Control blocks `psycopg-binary`'s native `pq` DLL during import, either allow the DLL under your policy or configure a pure-Python PostgreSQL driver (such as `pg8000`) in Checkpoint 2.

## Running Database Migrations (Alembic)

Configure `DATABASE_URL` in `backend/.env` first (PostgreSQL recommended; for temporary local testing without PostgreSQL installed, you may use `sqlite:///./hisabflow_dev.db`).

From `HisabFlow/backend`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

## Running the Backend (FastAPI)

From `HisabFlow/backend`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

- Root metadata: `http://localhost:8000/`
- Health check: `http://localhost:8000/health`
- Versioned health check: `http://localhost:8000/api/v1/health`
- Interactive API docs: `http://localhost:8000/docs`

### Running Backend Tests

From `HisabFlow/backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Running the Frontend (Next.js)

From `hisabflow/frontend`:

```powershell
npm install
npm run dev
```

Open `http://localhost:3000` in your browser.

### Frontend Checks

From `hisabflow/frontend`:

```powershell
npm run typecheck
npm run build
```

## Available Routes (Through Checkpoint 5)

| Route | Page | Status |
| --- | --- | --- |
| `/login`, `/register`, `/forgot-password`, `/reset-password` | Auth | Implemented (session cookies + Bearer, scrypt hashing) |
| `/` | Dashboard | Protected shell + live `/health` status |
| `/customers`, `/customers/[id]` | Customers | Full CRUD, search, filter, archive/restore, GSTIN, balances, history & Statement PDF |
| `/invoices`, `/invoices/new`, `/invoices/[id]`, `/invoices/[id]/edit` | Invoices | Full CRUD (draft edit), Decimal GST engine, lifecycle rules, auto-JE, audit log, payments & PDF |
| `/payments` | Payments | Partial/full/multi payments, overdue tracking, auto-JE, void/reversal audit trail, Receipt PDF & WhatsApp reminders |
| `/expenses` | Expenses | Full CRUD, vendors, GST/ITC/COGS, receipt uploads, archive/reversal, monthly & category charts |
| `/bookkeeping` | Bookkeeping | Chart of accounts, double-entry journals & reversals, general ledger, sub-ledgers, P&L & trial balance |
| `/cash-flow` | Cash Flow | Empty state (upcoming checkpoint) |
| `/gst-reports` | GST Reports | Empty state (upcoming checkpoint) |
| `/settings` | Settings | Profile, business switcher/creator, change password, diagnostics & `.env` template |

## Security Notes

- No passwords, API keys, or database credentials are hardcoded.
- `.env` and `.env.local` are excluded in `.gitignore`.
- Database error responses never leak raw connection URLs or credentials.
