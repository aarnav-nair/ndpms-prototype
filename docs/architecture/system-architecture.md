# System Architecture

> **Date:** 15 December 2026  
> **Mode:** Local Monorepo Prototype (Single Backend + Dual-Experience Frontend)

---

## 1. C4 Context Diagram

```mermaid
flowchart TB
    Ops["Internal Staff\n(ADMIN, OPERATIONS, PORTFOLIO_MANAGER, COMPLIANCE)"]
    Inv["Simulated Investor\n(INVESTOR)"]
    subgraph Platform["ND-PMS / PRIM Operations Prototype (Localhost)"]
        Web["React + TypeScript SPA\n(Ops Console + Investor Portal)\napps/web (Vite)"]
        Api["FastAPI REST Service\n(/api/v1 + OpenAPI)\napps/api"]
        Sim["Deterministic Execution Simulator\n(MF RTA Simulator + ETF Exchange Simulator)"]
        Db[("Relational Database\nPostgreSQL 16 (Docker) /\nSQLite Local Fallback")]
    end

    Ops -->|HTTPS/HTTP + JWT| Web
    Inv -->|HTTPS/HTTP + JWT| Web
    Web -->|REST JSON + Idempotency-Key| Api
    Api --> Sim
    Api -->|SQLAlchemy 2 + Decimal| Db
```

---

## 2. Container & Module Responsibilities

| Container / Layer | Technology | Responsibilities |
| :--- | :--- | :--- |
| **`apps/web`** | React 19, TypeScript, Vite, Tailwind CSS, React Router, TanStack Query, React Hook Form + Zod, Recharts, Lucide | Serves both `/ops/*` (Internal Console) and `/portal/*` (Investor Portal) from one responsive SPA. Enforces UI route guards while treating server RBAC as authoritative. |
| **`apps/api`** | Python 3.14, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Implements `/api/v1` REST API, JWT auth + RBAC + object ownership checks, decimal-safe domain services, immutable proposal/instruction snapshot logic, idempotent order conversion, fee calculation, compliance rule evaluation, and append-only audit logging. |
| **`integrations/`** *(inside `apps/api`)* | Pure Python deterministic adapters | `MUTUAL_FUND_RTA_SIMULATOR` (fractional units at synthetic NAV) and `ETF_EXCHANGE_SIMULATOR` (integer share fills at synthetic market price). No network calls to external vendors. |
| **Database** | PostgreSQL 16 (`docker-compose.yml`) or SQLite (`ndpms_demo.db` local fallback) | Stores client-segregated records with foreign keys, unique constraints, fixed-precision `Numeric` columns, and UTC timestamps. |

---

## 3. Security Boundaries & Trust Zones

1. **Browser Boundary (Untrusted Client):** Any client can tamper with requests or switch routes. All role checks (`ADMIN`, `OPERATIONS`, `PORTFOLIO_MANAGER`, `COMPLIANCE`, `INVESTOR`) and investor-ownership checks (`client.user_id == current_user.id`) are enforced strictly server-side in FastAPI dependencies/services.
2. **API & Domain Boundary:** Pydantic v2 schemas reject mass-assignment of protected fields (`status`, `approved_by`, `filled_qty`, `snapshot_hash`). State transitions live exclusively in `services/` inside atomic DB transactions.
3. **Audit Boundary:** `audit_events` rows are insert-only via `audit_service.record(...)`; zero `PUT`/`PATCH`/`DELETE` endpoints exist for audit records. *(Production note: requires external WORM/append-only SIEM sink per CERT-In 180-day & SEBI 5-year retention rules.)*

---

## 4. Architecture Trade-Offs (1-Month MVP)

- **Single Modular Monolith vs. Microservices:** Chosen FastAPI modular domain services so instruction approval, order conversion, holding updates, and audit writes execute in a **single ACID transaction** without distributed-saga complexity.
- **PostgreSQL + SQLite Portability:** Because Docker/PostgreSQL is absent on the local Windows build environment, SQLAlchemy models avoid vendor-only dialects (using portable `Numeric`, `String(36)` UUIDs, and `DateTime(timezone=True)` + Alembic batch mode), enabling identical behavior across local SQLite and Docker PostgreSQL.
- **Per-Order Explicit Consent Default:** Conservative implementation matching `Reg 16(1)` pending SEBI's `Reg 34` circular; extendable later via `MandateVersion.approval_mode` if counsel confirms standing instructions.
