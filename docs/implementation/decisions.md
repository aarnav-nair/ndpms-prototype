# Architecture Decision Records (ADRs)

## ADR-001: Dual-Database Portability (PostgreSQL Primary + SQLite Local Fallback)
- **Context:** The target stack specifies PostgreSQL 16 via Docker Compose, while the local Windows verification environment lacks Docker and PostgreSQL (`psql`).
- **Decision:** Define `docker-compose.yml` + `psycopg` for PostgreSQL 16 **and** ensure all SQLAlchemy 2 models, Alembic migrations (`render_as_batch=True`), and `Decimal`/`DateTime(timezone=True)` types run cleanly on local SQLite (`ndpms_demo.db`) with foreign-key enforcement (`PRAGMA foreign_keys=ON`).
- **Consequence:** Zero divergence in schema or business logic; migrations and full E2E verification run immediately on Windows without Docker while preserving instant Docker PostgreSQL parity.

## ADR-002: Immutable Proposal Versioning & Per-Order Explicit Client Consent
- **Context:** Under `Reg 2(1)(w)`, `Reg 16(1)`, and `Third Schedule Cl. 3` of SEBI (PM) Regs 2026, ND-PMS must act strictly on client directions, while SEBI's `Reg 34` PRIM circulars are awaited.
- **Decision:** Default to **explicit per-proposal / per-order approval** bound to an immutable `(ProposalVersion, MandateVersion, snapshot_hash)`. Editing a proposal forks a new version (`vN+1`) and invalidates prior approvals for order conversion.
- **Consequence:** Highest regulatory safety margin for an ND-PMS demo; future standing-mandate models can be introduced via `MandateVersion.approval_mode` only after legal review.

## ADR-003: Fixed-Precision Decimal Arithmetic Everywhere
- **Context:** Binary floating-point (`float`) introduces rounding drift in INR currency, unit allocation, and AUM fee calculations.
- **Decision:** Use Python `decimal.Decimal` in all services/schemas and SQLAlchemy `Numeric(18, 4)` (INR/rates) and `Numeric(18, 6)` (MF/ETF units) with explicit `ROUND_HALF_UP`.
- **Consequence:** Deterministic ledger balances and exact reconciliation across proposals, orders, executions, holdings, and fees.

## ADR-004: Channel-Split Deterministic Simulator (`MUTUAL_FUND_RTA_SIMULATOR` vs. `ETF_EXCHANGE_SIMULATOR`)
- **Context:** Direct MFs execute at daily NAV with fractional units via RTA/Exchange MF platforms, whereas ETFs execute on stock exchanges in integer unit lots.
- **Decision:** Model `execution_channel` on every `Instrument` and `Order`, routing simulated fills through channel-specific rules (`lot_size=1` integer truncation + cash residual for ETFs vs. fractional units up to 4–6 decimals for Direct MFs).
- **Consequence:** Faithfully models real-world operational differences between MF SoA/RTA and ETF exchange/Demat execution without making any external network calls.

## ADR-005: Unified React + Vite SPA Serving Ops Console and Investor Portal
- **Context:** Operations staff and investors share the same underlying clients, proposals, instructions, orders, holdings, and statements.
- **Decision:** Build one FastAPI backend (`/api/v1`) and one React + TypeScript + Tailwind SPA with role-aware route groups (`/ops/*` vs. `/portal/*`) and strict server-side RBAC + ownership checks.
- **Consequence:** Consistent design system, shared Zod/API types, and zero drift between internal and investor views.
