# Product Requirements Document (PRD): ND-PMS / PRIM Operations Platform (Local Prototype)

> **Version:** 1.0 (MVP Prototype)  
> **Date:** 15 December 2026  
> **Scope Notice:** Demonstrates an Indian mutual-fund & ETF non-discretionary PMS workflow using **100% synthetic data** (`DEMO-*` instruments) and **simulated execution**. Not SEBI-approved or production-ready.

---

## 1. Personas & RBAC Matrix

| Role | Primary Experience | Key Responsibilities | Hard Server-Side Restrictions |
| :--- | :--- | :--- | :--- |
| `ADMIN` | Operations Console | User/role administration, configurable demo rules & fee schedules, full operational oversight. | Cannot mutate/delete immutable `AuditEvent` records or execute orders without valid client instruction. |
| `OPERATIONS` | Operations Console | Client onboarding, synthetic KYC checklist verification, agreement/mandate facilitation, converting approved instructions to orders, running mock execution, generating statements. | Cannot alter client approval snapshots or resolve compliance policy overrides unilaterally. |
| `PORTFOLIO_MANAGER` | Operations Console | Manage `DEMO-*` instrument catalog & prices, build portfolios, create/revise & submit proposals/rebalance versions. | Cannot approve proposals on behalf of investors, cannot convert unapproved proposals to orders. |
| `COMPLIANCE` | Operations Console | Review prudential/mandate exceptions, acknowledge/escalate alerts, manage grievances (21-day SLA), inspect audit trail. | **Cannot silently alter client instructions or execute trades.** |
| `INVESTOR` | Investor Portal | Complete profile/KYC inputs, review/accept demo Disclosure Document/MITC/IMA & Mandate, inspect exact proposal snapshots, **approve/reject** proposals, view holdings/cash/statements, submit grievances. | Strictly isolated to **their own** client record, portfolios, proposals, instructions, holdings, statements, and grievances (`403` / `404` on any other investor's IDs). |

---

## 2. Core User Stories & Acceptance Criteria

### US-1: Synthetic Client Onboarding, KYC & Mandate Execution
- **Flow:** Operations invites/creates an investor → Investor signs in → Profile & synthetic KYC checklist completed (`NOT_STARTED → IN_REVIEW → VERIFIED`) → Risk profile recorded (`CONSERVATIVE` / `MODERATE` / `GROWTH`) → Demo Disclosure Document + MITC + IMA & Mandate v1 accepted (`ACCEPTED` with timestamp & version ID).
- **Acceptance Criteria:** Proposals cannot be submitted for clients without `VERIFIED` synthetic KYC and an `ACTIVE` accepted Agreement + Mandate version.

### US-2: Portfolio Construction & Versioned Proposal Submission
- **Flow:** Portfolio Manager selects `DEMO-*` direct MF/Index/ETF instruments → Builds target allocations totaling **100.00%** (within configurable tolerance, or explicit cash buffer if configured, default strict 100%) → Enters buy/sell lines, rationale, & risk disclosures → Submits Proposal `v1`.
- **Validation Rules:**
  - Only `DIRECT` MF plans, Index Funds, or ETFs allowed (`is_direct_plan == true` for MF; SIF disabled by default in MVP).
  - Minimum investment check against configurable `min_client_investment_inr` (default ₹25,00,000, creating a `ComplianceAlert` if below threshold unless override logged).
  - Associate AMC exposure check against configurable `max_associate_amc_pct` (default 25.00%, creating a `ComplianceAlert` if exceeded).
  - Server-side `Decimal` arithmetic (`ROUND_HALF_UP`).

### US-3: Immutable Non-Discretionary Investor Approval
- **Flow:** Investor views exact `ProposalVersion` (instrument, channel, action, INR amount/units, synthetic NAV/price + timestamp, fee schedule preview, mandate version, rationale, risk disclosures) → Checks explicit confirmation statement → Clicks **Approve** or **Reject**.
- **Invariants:**
  - Approval creates a `ClientInstruction` bound to `(proposal_version_id, mandate_version_id, snapshot_hash, confirmation_text, expires_at)`.
  - Editing a proposal creates `ProposalVersion v2` and marks prior approvals superseded/invalidated for `v2`; fresh client approval is required.
  - Approval endpoint is idempotent on `(proposal_version_id, investor_id)` and rejects stale/already-decided instructions cleanly.

### US-4: Idempotent Order Conversion & Deterministic Mock Execution
- **Flow:** Operations opens `APPROVED` instruction → Clicks **Convert to Simulated Orders** (with `Idempotency-Key`) → System generates channel-split orders (`MUTUAL_FUND_RTA_SIMULATOR` vs. `ETF_EXCHANGE_SIMULATOR`) → Operations runs simulation (`EXECUTED`, `PARTIALLY_EXECUTED`, `FAILED`, or `CANCELLED`).
- **Invariants:**
  - Blocked (`409`/`422`) if instruction is `PENDING`, `REJECTED`, `EXPIRED`, or `REVOKED`.
  - Duplicate `Idempotency-Key` or already-converted instruction cannot create duplicate orders.
  - `EXECUTED` / `PARTIALLY_EXECUTED` updates `Holding`, `CashLedgerEntry`, and `ValuationSnapshot` **exactly once** inside a DB transaction; `FAILED` / `CANCELLED` never changes holdings.

### US-5: Holdings, Valuation, Fees, Statements, Grievances & Audit
- **Holdings & Gain/Loss:** Clearly labels synthetic valuation: `Current Value = Units × Latest Synthetic Price`, `Unrealized P&L = Current Value - Cost Basis`, `Absolute Return % = (Unrealized P&L / Cost Basis) × 100`.
- **Fee Ledger:** Configurable demo schedule (default `0.75%` p.a. ≤ `1.00%` PR cap, `0%` upfront), displaying `AUM Basis × Rate × (Days / 365)` formula.
- **Rebalancing:** Generates a **new** proposal version—never executes automatic trades.
- **Grievances & Audit:** 21-calendar-day SLA badge on grievances; append-only `AuditEvent` stream filterable by entity, actor, and correlation ID.

---

## 3. Functional & Non-Functional Requirements

- **NFR-1 (Financial Precision):** Zero binary floats (`float`) in monetary/unit calculations; `Decimal` (`Numeric(18, 4)` INR, `Numeric(18, 6)` units).
- **NFR-2 (Timezone):** Store all timestamps in UTC; display in `Asia/Kolkata` (`IST`, UTC+05:30).
- **NFR-3 (Security & Privacy):** Bcrypt/PBKDF2 password hashing, JWT Bearer auth, server-side RBAC + object-level ownership checks, restrictive CORS, rate-limiting on auth, zero real PII.
- **NFR-4 (Accessibility & UX):** Light-first warm neutral theme, `tabular-nums`, keyboard focus states, responsive desktop/tablet/mobile layouts, loading/empty/error/confirmation states.

---

## 4. In-Scope vs. Out-of-Scope

- **In Scope:** End-to-end synthetic ND-PMS workflow across 17 Ops screens & 10 Investor screens, configurable compliance/fee rules, dual-channel execution simulator, deterministic ledger, statement export (JSON/CSV/printable HTML), pytest/vitest/Playwright suite.
- **Out of Scope:** SIF instruments (future flag only), live KRA/CKYC/eSign/RTA/exchange/broker/custodian/bank integrations, real tax/GST computation, multi-currency/foreign securities, production WORM audit storage.
