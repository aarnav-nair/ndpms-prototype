# API Specification (`/api/v1`)

> **Framework:** FastAPI + Pydantic v2  
> **OpenAPI Docs:** Served locally at `http://localhost:8000/docs` and `/openapi.json`  
> **Auth:** `Authorization: Bearer <JWT>` (short-lived HS256 token for local demo)

---

## 1. Standard Error Envelope & Headers

All 4xx/5xx responses return:
```json
{
  "error": {
    "code": "INSTRUCTION_NOT_APPROVED",
    "message": "Cannot convert proposal to orders without an active APPROVED client instruction.",
    "details": { "proposal_version_id": "..." },
    "correlation_id": "req-7f3d9a21"
  }
}
```
- **Idempotency:** `POST /api/v1/orders/convert` and `POST /api/v1/orders/{order_id}/execute` support `Idempotency-Key` header (persisted and checked atomically to prevent duplicate order creation or double execution).
- **Pagination & Filtering:** List endpoints support `?page=1&page_size=20&search=...&status=...&sort_by=...&sort_dir=desc`.

---

## 2. Endpoint Surface by Domain

### Auth & RBAC
- `POST /api/v1/auth/login` — Authenticate email/password, returns JWT + user profile/roles.
- `GET /api/v1/auth/me` — Current user, roles, and linked `client_id` (if `INVESTOR`).
- `GET /api/v1/admin/users` (`ADMIN`) / `POST /api/v1/admin/users` (`ADMIN`) / `PATCH /api/v1/admin/users/{id}/roles` (`ADMIN`).
- `GET /api/v1/admin/settings` (`ADMIN`, `COMPLIANCE`) / `PATCH /api/v1/admin/settings` (`ADMIN`).

### Clients, Synthetic KYC, Risk Profile, Agreements & Mandates
- `GET /api/v1/clients` (`ADMIN`, `OPERATIONS`, `PORTFOLIO_MANAGER`, `COMPLIANCE`) / `POST /api/v1/clients` (`ADMIN`, `OPERATIONS`)
- `GET /api/v1/clients/{client_id}` (Staff or owning `INVESTOR`)
- `GET /api/v1/clients/{client_id}/kyc` / `POST /api/v1/clients/{client_id}/kyc/submit` (`INVESTOR`, `OPERATIONS`) / `POST /api/v1/clients/{client_id}/kyc/review` (`ADMIN`, `OPERATIONS`)
- `POST /api/v1/clients/{client_id}/risk-profile` (`ADMIN`, `OPERATIONS`, `PORTFOLIO_MANAGER`, `INVESTOR`)
- `GET /api/v1/clients/{client_id}/agreements` / `POST /api/v1/clients/{client_id}/agreements/accept` (`INVESTOR`)
- `GET /api/v1/clients/{client_id}/mandates` / `POST /api/v1/clients/{client_id}/mandates` (`ADMIN`, `OPERATIONS`, `PORTFOLIO_MANAGER`)
- `POST /api/v1/clients/{client_id}/cash-deposits` (`ADMIN`, `OPERATIONS`) — Synthetic INR cash funding to segregated client ledger.

### Instruments & Portfolios
- `GET /api/v1/instruments` (All authenticated) / `POST /api/v1/instruments` (`ADMIN`, `PORTFOLIO_MANAGER`) / `PATCH /api/v1/instruments/{id}/price` (`ADMIN`, `PORTFOLIO_MANAGER`)
- `GET /api/v1/portfolios` (Staff or owning `INVESTOR`) / `POST /api/v1/portfolios` (`ADMIN`, `PORTFOLIO_MANAGER`, `OPERATIONS`)
- `GET /api/v1/portfolios/{id}` / `PUT /api/v1/portfolios/{id}/allocations` (`ADMIN`, `PORTFOLIO_MANAGER`)
- `GET /api/v1/portfolios/{id}/holdings` / `GET /api/v1/portfolios/{id}/cash-ledger` / `GET /api/v1/portfolios/{id}/valuations`

### Proposals & Non-Discretionary Client Instructions
- `GET /api/v1/proposals` (Staff or owning `INVESTOR`)
- `POST /api/v1/proposals` (`ADMIN`, `PORTFOLIO_MANAGER`) — Creates Proposal + `v1` lines.
- `POST /api/v1/proposals/{id}/revise` (`ADMIN`, `PORTFOLIO_MANAGER`) — Creates a **new immutable `ProposalVersion`** and supersedes prior pending/approved versions.
- `POST /api/v1/proposals/{id}/submit` (`ADMIN`, `PORTFOLIO_MANAGER`) — Validates KYC, active mandate, 100% allocation / direct-plan / prudential rules, locks version as `SUBMITTED`.
- `GET /api/v1/proposals/{id}` — Full version history, snapshot hash, lines, and instruction state.
- `GET /api/v1/instructions` (`ADMIN`, `OPERATIONS`, `COMPLIANCE`, `INVESTOR` own only)
- `POST /api/v1/proposals/{id}/instructions` (`INVESTOR` own only) — Submits explicit `APPROVED` or `REJECTED` decision with confirmation text against exact `version_id`; `POST /api/v1/instructions/{id}/revoke` (`INVESTOR` own only, before order conversion).

### Orders & Mock Execution
- `POST /api/v1/instructions/{instruction_id}/convert-orders` (`ADMIN`, `OPERATIONS`) — Requires `Idempotency-Key`; creates channel-split `Order` records only if instruction is `APPROVED`, unexpired, and matches active mandate.
- `GET /api/v1/orders` (Staff or owning `INVESTOR`) / `GET /api/v1/orders/{order_id}`
- `POST /api/v1/orders/{order_id}/execute` (`ADMIN`, `OPERATIONS`) — Body: `{"outcome": "EXECUTED" | "PARTIALLY_EXECUTED" | "FAILED" | "CANCELLED", "fill_ratio": "1.0"}` + `Idempotency-Key`.

### Fees, Compliance, Grievances, Statements & Audit
- `GET /api/v1/fees/schedules` / `GET /api/v1/fees/ledger` / `POST /api/v1/fees/preview-calculate`
- `GET /api/v1/compliance/rules` / `PATCH /api/v1/compliance/rules/{code}` (`ADMIN`, `COMPLIANCE`)
- `GET /api/v1/compliance/alerts` / `PATCH /api/v1/compliance/alerts/{id}` (`COMPLIANCE`, `ADMIN`)
- `GET /api/v1/grievances` / `POST /api/v1/grievances` (`INVESTOR`, `OPERATIONS`) / `POST /api/v1/grievances/{id}/events` (`COMPLIANCE`, `ADMIN`, `INVESTOR`)
- `GET /api/v1/statements` / `POST /api/v1/statements/generate` (`ADMIN`, `OPERATIONS`, `INVESTOR` own) / `GET /api/v1/statements/{id}/download`
- `GET /api/v1/audit-events` (`ADMIN`, `COMPLIANCE`, `OPERATIONS`) — Read-only, filterable, paginated.
- `GET /api/v1/dashboard/summary` (Role-tailored KPIs for Ops or Investor).
