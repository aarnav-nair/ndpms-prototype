# Operating Model & Customer Journey

> **Research As-Of Date:** 15 December 2026  
> **Scope:** Mutual-Fund Direct Plans, Index Funds, and ETFs under a Non-Discretionary PRIM model (synthetic local prototype workflow).

---

## 1. Operating Model & Functional Roles

1. **Investor (`INVESTOR`):** Completes KYC/onboarding, acknowledges Digital Disclosure Document + MITC + IMA + Investment Mandate, reviews exact proposal snapshots, issues explicit approvals/rejections, views holdings/valuations/statements, and raises grievances.
2. **Operations (`OPERATIONS`):** Manages client onboarding, synthetic KYC checklist verification, agreement/mandate readiness, order conversion from approved client instructions, settlement reconciliation, and statement publishing.
3. **Portfolio Manager (`PORTFOLIO_MANAGER`):** Under Principal Officer oversight, curates the `DEMO-*` MF/ETF universe, constructs target portfolios, runs allocation & constraint checks, and submits versioned proposals/rebalance plans.
4. **Compliance (`COMPLIANCE`):** Monitors alert-based prudential/mandate exceptions (`Reg 17(1)(j)`), reviews related-party/associate AMC thresholds, manages grievances within the 21-calendar-day SLA (`Reg 16(14)`), and inspects immutable audit logs.
5. **Admin (`ADMIN`):** Manages user accounts, RBAC role assignments, and configurable regulatory/fee parameters.

---

## 2. End-to-End Customer & Transaction Lifecycle

```mermaid
flowchart LR
    A["1. Invite & Register Investor"] --> B["2. KYC / AML Check (KRA/CKYC in Prod; Synthetic in Demo)"]
    B --> C["3. Risk Profile & Investment Objectives"]
    C --> D["4. Digital Disclosure Doc, MITC, IMA & Mandate v1"]
    D --> E["5. PM Builds Proposal v1 (Direct MF / ETF)"]
    E --> F{"6. Server-Side Mandate & Prudential Check"}
    F -- "Violation" --> G["Compliance Alert Raised"]
    F -- "Pass" --> H["7. Investor Reviews Exact Snapshot"]
    H -- "Reject / Expired" --> I["Closed (No Order Allowed)"]
    H -- "Approve (Immutable Instruction)" --> J["8. Ops Converts Instruction to Orders (Idempotent)"]
    J --> K{"9. Channel Split"}
    K -- "Direct MF / Index" --> L["MF RTA Simulator (NAV Units)"]
    K -- "ETF" --> M["Exchange Simulator (Integer Shares)"]
    L --> N["10. Execution & Settlement Update"]
    M --> N
    N --> O["11. Client Holdings, Cash Ledger, Valuation & Statements"]
```

---

## 3. Non-Discretionary Approval & Order Integrity Sequence

```mermaid
sequenceDiagram
    autonumber
    actor PM as Portfolio Manager
    participant API as FastAPI Domain Services
    participant DB as Relational DB + Audit Log
    actor INV as Investor
    actor OPS as Operations
    participant SIM as Mock RTA / Exchange Adapter

    PM->>API: Submit Proposal (Version vN)
    API->>DB: Validate Mandate vM & Prudential Rules; Lock ProposalVersion vN
    DB-->>API: ProposalVersion vN = SUBMITTED + AuditEvent
    INV->>API: Review Proposal vN + Risk Disclosures
    INV->>API: POST /instructions (APPROVE + explicit confirmation text)
    API->>DB: Persist ClientInstruction (immutable proposal_version_id, mandate_version_id, snapshot_hash) + AuditEvent
    OPS->>API: POST /orders/convert (Idempotency-Key)
    API->>DB: Verify APPROVED, unexpired, unused, idempotency unique; Create Orders
    OPS->>API: POST /orders/{id}/simulate-execute (Idempotency-Key)
    API->>SIM: Route to MUTUAL_FUND_RTA_SIMULATOR or ETF_EXCHANGE_SIMULATOR
    SIM-->>API: Fill result (EXECUTED / PARTIAL / FAILED / CANCELLED)
    API->>DB: Update Order, Execution, Holding (if filled), CashLedger, ValuationSnapshot + AuditEvent
```

---

## 4. Fund, Securities & Reconciliation Architecture

- **Fund Segregation (`Reg 16(9)`, `Master Circular Para 2.2`):** All client cash resides in a dedicated Scheduled Commercial Bank client pool account (or client-linked bank/custody account) with **strict client-wise sub-ledger accounting** and **daily reconciliation**. One client's cash can never fund another client's trade.
- **Asset Holding Separation (`Reg 16(8)`, `Reg 19`):**
  - **Direct Mutual Funds / Index Funds:** Held in client-specific folio(s) (SoA or Demat under Custodian/RTA feed), strictly direct plan (`Reg 17(1)(g)`).
  - **ETFs:** Held in client-specific Demat account (`NSDL`/`CDSL`) under Custodian oversight.
- **Rebalancing Discipline:** Any portfolio drift or rebalance recommendation generates a **new `ProposalVersion`** and requires **fresh explicit investor approval** before any order can be generated.
- **Grievance & Reporting Loop:** Complaints enter the grievance queue with automatic **21-calendar-day SLA** tracking (`Reg 16(14)`), escalating to SCORES / SMART ODR in production. Quarterly statements (`Reg 24(1)`) bundle holdings, transactions, expenses, fees, and compliance breaches.
