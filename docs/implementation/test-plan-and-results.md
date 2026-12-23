# Test Plan & Verification Results

> **Verification Date:** 15 December 2026  
> **Target Environment:** Windows 11, Python 3.14.0, Node v24.13.0, npm 11.6.2, SQLite local fallback (`ndpms_demo.db`), Microsoft Edge (Playwright Core)

---

## 1. Test Strategy & Executed Gates

| Gate | Command | Scope & Results | Status |
| :--- | :--- | :--- | :--- |
| **Backend Unit & API Integration (`pytest`)** | `cd apps\api && python -m pytest -v` | **10 passed in 48.51s** (`test_login_success_and_failure`, `test_unauthenticated_blocked`, `test_rbac_role_boundaries`, `test_investor_idor_isolation`, `test_onboarding_kyc_risk_profile_and_mandate_lifecycle`, `test_idempotent_order_conversion_execution_holdings_fees_and_audit`, `test_partial_and_cancelled_executions`, `test_allocation_validation_sif_blocking_and_compliance_alerts`, `test_immutable_snapshot_revision_invalidates_prior_approval_and_blocks_unapproved_orders`, `test_expired_instruction_and_unverified_kyc_proposal_submission_blocked`). | **PASSED** |
| **Backend Lint & Format (`ruff`)** | `cd apps\api && python -m ruff check . && python -m ruff format --check .` | 48 Python files checked; 0 lint errors, 0 formatting issues. | **PASSED** |
| **Clean DB Migration & Seed** | `python scripts\reset_demo_data.py` | Clean `alembic upgrade head` (`44839402e64a_initial_schema`) + deterministic seed (`clients=3, instruments=6, portfolios=2`). | **PASSED** |
| **Frontend Typecheck (`tsc`)** | `cd apps\web && npm run typecheck` | `tsc --noEmit` completed with 0 errors. | **PASSED** |
| **Frontend Lint (`eslint`)** | `cd apps\web && npm run lint` | 0 errors, 0 warnings. | **PASSED** |
| **Frontend Unit/Component (`vitest`)** | `cd apps\web && npm run test` | **6 passed in 755ms** (banner & INR formatting, empty/error states, failed login error handling, 100% allocation sum enforcement, proposal snapshot & consent checkbox gate, role-based navigation visibility). | **PASSED** |
| **Frontend Production Build (`vite build`)** | `cd apps\web && npm run build` | `tsc -b && vite build` succeeded cleanly with 0 chunk-size warnings (`dist/` built in 3.99s). | **PASSED** |
| **Live Browser E2E (Playwright + MS Edge)** | `node apps\web\e2e\run-e2e.mjs` (against live `uvicorn :8000` + `vite :5173`) | **E2E_ALL_PASSED**: Ops login → Aarav client/mandate check → Mobile viewport (`390x844`) drawer → PM portfolio/proposal submit → Investor Aarav explicit approval → Investor Priya cross-tenant `403` IDOR block → Ops order conversion → Mock execution (`EXECUTED`) → `/ops/orders/:id` lifecycle timeline → Audit trail verification; **0 browser console errors, 0 uncaught page errors, 0 backend 5xx responses**. | **PASSED** |

---

## 2. Unrun / Deferred Checks (Environment Constraints)

1. **Docker PostgreSQL 16 Verification:** Not executed on this machine because `docker` and `psql` are not installed locally (`docker-compose.yml` and `psycopg` driver are configured; runtime verification used the documented SQLite fallback `ndpms_demo.db`).
   - Exact command for Docker-enabled hosts: `docker compose up -d && cd apps\api && python -m alembic upgrade head && python ..\..\scripts\seed_demo_data.py && python -m pytest -v`


## Extended Quantitative & Governance Test Coverage (Dec 2026)

- **`test_etf_selection.py`:** Verifies ETF Fit/Efficiency/Tradability scoring, hard-exclusion of thin-liquidity/wide-spread ETFs (`DEMO-ETF-SMALL-001`), 422 blocking in portfolio allocation, and RBAC restriction on re-evaluation.
- **`test_risk_profiling_and_guardrails.py`:** Verifies cross-investor IDOR blocking, `CONSERVATIVE` (60% equity / 10% tactical cap) vs `MODERATELY_CONSERVATIVE` (80% equity / 20% tactical cap) classification, 422 enforcement on equity cap breach, and assessment history persistence.
- **`test_monitoring_and_alerts.py`:** Verifies simulated drawdown alert detection, RBAC on alert resolution, monthly internal review logging, and quarterly statement enrichment with `risk_monitoring` and `high_water_mark_inr`.
- **`test_momentum_strategy.py`:** Verifies `DATA_UNAVAILABLE` safe failure (< 200 bars), uptrend (`BUY_HOLD`/`HOLD`), breakdown (`EXIT_RECOMMENDED` < 50), and `GET/POST /momentum` API snapshot history.
- **Frontend Vitest (`App.test.tsx`):** Added component tests for ETF `ELIGIBLE`/`EXCLUDED` badges on `OpsInstrumentsPage` and drawdown alert + momentum `EXIT_RECOMMENDED` badge rendering in `MonitoringAndMomentumPanel`.
