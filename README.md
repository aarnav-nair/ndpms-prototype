# Indian ND-PMS / PRIM Fintech Feasibility Study & Operations Prototype

> **LEGAL & SIMULATION DISCLAIMER:**  
> This repository contains regulatory feasibility research (as of **15 December 2026**) and a **local software prototype** using **100% synthetic data** (`DEMO-*` instruments, fake client profiles, simulated execution). It is **not** SEBI-registered, **not** legal advice, and **must not** be used for real client onboarding, investment advice, fund handling, or live order execution.

---

## Overview

This project investigates how an Indian fintech can build and operate a **Non-Discretionary Portfolio Management Service (ND-PMS)** focused strictly on **Direct Mutual Fund plans, Index Funds, and ETFs** under SEBI's **PRIM** (*Portfolio Management Service Route for Investment in Mutual Fund Units*, Chapter VI of the *SEBI (Portfolio Managers) Regulations, 2026*, effective **1 April 2027**).

It includes:
- **Research & Architecture Pack (`docs/`):** Source-backed regulatory analysis (`00`–`08`), PRD, compliance-to-control matrix, C4 architecture, Mermaid ERD, OpenAPI spec, threat model, ADRs, demo script, and verification report.
- **FastAPI Backend (`apps/api/`):** Role-based `/api/v1` REST API, SQLAlchemy 2 + Alembic migrations, immutable proposal/instruction snapshot workflow, idempotent order conversion, deterministic decimal holdings/cash/fee ledgers, dual-channel simulators (`MUTUAL_FUND_RTA_SIMULATOR` and `ETF_EXCHANGE_SIMULATOR`), and append-only audit log.
- **React Operations Console & Investor Portal (`apps/web/`):** Responsive React + TypeScript + Tailwind + Recharts UI serving internal staff (`/ops/*`) and investors (`/portal/*`).

---

## Prerequisites

- **Python 3.12+** (verified on `3.14.0`)
- **Node.js 20+** and **npm** (verified on `v24.13.0` / `npm 11.6.2`)
- **Optional:** Docker Desktop (for PostgreSQL 16 via `docker-compose.yml`). If Docker is unavailable, the backend runs seamlessly on its **local SQLite fallback** (`ndpms_demo.db`).

---

## Quick Start (Windows PowerShell)

### 1. Environment Configuration
```powershell
Copy-Item .env.example .env
```
*(To use PostgreSQL via Docker instead of SQLite, run `docker compose up -d` and uncomment the `postgresql+psycopg://...` `DATABASE_URL` in `.env`.)*

### 2. Backend Setup, Migration & Demo Seed
```powershell
cd apps\api
python -m pip install -r requirements.txt
python -m alembic upgrade head
cd ..\..
python scripts\seed_demo_data.py
```
To reset and re-seed from scratch at any time:
```powershell
python scripts\reset_demo_data.py
```

### 3. Run Backend API
```powershell
cd apps\api
python -m uvicorn app.main:app --reload --port 8000
```
- OpenAPI Swagger Docs: `http://127.0.0.1:8000/docs`

### 4. Run Frontend App (New Terminal)
```powershell
cd apps\web
npm install
npm run dev
```
- App URL: `http://localhost:5173`

---

## Synthetic Demo Accounts

All seeded logins share the local demo password `DemoUser@2026!` (stored hashed in DB):

| Email | Role | Purpose |
| :--- | :--- | :--- |
| `admin@demo-prim.local` | `ADMIN` | System configuration, user/RBAC admin, full oversight |
| `ops@demo-prim.local` | `OPERATIONS` | Client onboarding, KYC verification, order conversion & execution simulation |
| `pm@demo-prim.local` | `PORTFOLIO_MANAGER` | `DEMO-*` instruments, portfolio builder, versioned proposals |
| `compliance@demo-prim.local` | `COMPLIANCE` | Prudential alerts, 21-day SLA grievances, immutable audit trail |
| `aarav.mehta@demo-investor.local` | `INVESTOR` | Primary demo investor (active KYC & mandate, ready for proposal approval) |
| `priya.nair@demo-investor.local` | `INVESTOR` | Second seeded investor (used to verify strict cross-investor IDOR isolation) |
| `rohan.kulkarni@demo-investor.local` | `INVESTOR` | Onboarding-in-progress investor (synthetic KYC `IN_REVIEW`) |

---

## Running Tests & Quality Gates

```powershell
# Backend tests & linter
cd apps\api
python -m pytest -v
python -m ruff check .
python -m ruff format --check .

# Frontend lint, typecheck, unit tests & production build
cd ..\web
npm run lint
npm run typecheck
npm run test
npm run build
```

---

## Key Documentation Links

- [Executive Summary](docs/research/00-executive-summary.md)
- [Regulatory Landscape (15 Dec 2026)](docs/research/01-regulatory-landscape.md)
- [PRIM Eligibility Checklist](docs/research/02-prim-eligibility-and-registration-checklist.md)
- [Source Register](docs/research/07-source-register.md) & [Open Questions](docs/research/08-open-questions-and-assumptions.md)
- [Product Requirements](docs/requirements/product-requirements.md) & [Compliance Matrix](docs/requirements/compliance-to-control-matrix.md)
- [System Architecture](docs/architecture/system-architecture.md) | [Database Design](docs/architecture/database-design.md) | [Threat Model](docs/architecture/threat-model.md)
- [Demo Script](docs/implementation/demo-script.md) | [Test Plan & Results](docs/implementation/test-plan-and-results.md)

- [ETF Selection, Risk Profiling, Monitoring & Momentum Methodology](docs/research/09-etf-momentum-and-risk-methodology.md)
