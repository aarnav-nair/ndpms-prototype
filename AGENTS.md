# Developer & Architecture Guidelines

## 1. Project Identity & Critical Guardrails
- **Project:** Indian ND-PMS / PRIM Operations Platform Feasibility Research & Local Prototype.
- **Regulatory Reality:** Local demonstration only. Not SEBI-approved, not production-ready. Never store real PAN, Aadhaar, bank accounts, phone numbers, emails, or KYC files.
- **Instrument Scope:** Synthetic `DEMO-*` Direct Mutual Funds, Index Funds, and ETFs only. Keep SIFs disabled in MVP unless explicitly toggled for future-scope demos.

## 2. Architecture & Domain Invariants
- **Backend (`apps/api`):** Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic.
  - All money/rate math uses `decimal.Decimal` (`Numeric(18, 4)` INR, `Numeric(18, 6)` units). Never use binary `float`.
  - All DB timestamps stored in UTC; displayed in `Asia/Kolkata`.
  - **RBAC + IDOR:** Every endpoint enforces role checks and investor ownership (`client.user_id == current_user.id`).
  - **Non-Discretionary Gate:** Orders cannot be created without an `APPROVED`, unexpired `ClientInstruction` bound to `(proposal_version_id, mandate_version_id, snapshot_hash)`. Editing a proposal forks a new immutable version.
  - **Idempotency & Ledger:** `convert-orders` and `execute` require `Idempotency-Key` and run inside ACID transactions. Only `EXECUTED` / `PARTIALLY_EXECUTED` fills mutate `Holding` and `CashLedgerEntry`.
  - **Audit Trail:** `audit_events` is append-only (zero update/delete routes).
- **Frontend (`apps/web`):** React + TypeScript + Vite + Tailwind CSS + TanStack Query + React Hook Form + Zod + Recharts + Lucide.
  - Serves Ops Console (`/ops/*`) and Investor Portal (`/portal/*`).
  - Light-first financial aesthetic; `tabular-nums` for INR figures; prominent synthetic demo banner.

## 3. Standard Commands (Windows PowerShell)
- **Backend Setup & Migrate:** `cd apps/api; python -m alembic upgrade head`
- **Seed / Reset Demo Data:** `python scripts/seed_demo_data.py` / `python scripts/reset_demo_data.py`
- **Run API:** `cd apps/api; python -m uvicorn app.main:app --reload --port 8000`
- **Run Web:** `cd apps/web; npm run dev`
- **Backend Checks:** `cd apps/api; python -m pytest -v; python -m ruff check .`
- **Frontend Checks:** `cd apps/web; npm run lint; npm run typecheck; npm run test; npm run build`
