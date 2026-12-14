# Threat Model & Security Production-Readiness Gap Analysis

> **Scope:** Security analysis of the ND-PMS / PRIM local prototype (15 December 2026) and mandatory controls before any regulated production deployment.

---

## 1. Critical Assets & Trust Boundaries

1. **Client Instruction & Approval Integrity:** Binding proof that an investor approved an exact `ProposalVersion` + `MandateVersion` before any order was generated.
2. **Client-Wise Holdings & Cash Ledger:** Segregated ownership balances per client/portfolio.
3. **Audit Trail (`audit_events`):** Evidence of actor, transition, correlation ID, and timestamps.
4. **Investor PII / KYC Metadata:** Strictly synthetic in prototype; high-sensitivity personal data under DPDP Act 2023 & PMLA in production.

---

## 2. STRIDE Threats, Abuse Cases & Prototype Mitigations

| ID | Threat / Abuse Case | Attack Vector | Prototype Mitigation | Residual Risk & Required Production Upgrade |
| :-: | :--- | :--- | :--- | :--- |
| **T1** | **Unauthorized / Forged Order Execution** | Operations or malicious caller calls `/orders/convert` without investor approval, or against a `REJECTED`/`EXPIRED` instruction. | Server-side gate in `order_service` enforces `ClientInstruction.decision == 'APPROVED'`, `expires_at > now`, matching `snapshot_hash`, and `mandate.status == 'ACTIVE'`. | In production, require cryptographic Aadhaar eSign / FIDO2 step-up signature per instruction rather than session JWT alone. |
| **T2** | **Proposal Tampering After Approval (Bait-and-Switch)** | PM edits lines or amounts on a proposal after investor clicked Approve. | `ProposalVersion` rows are immutable once `SUBMITTED`; editing creates a new `vN+1` version and marks prior approval non-convertible (`SUPERSEDED`). `ClientInstruction` stores SHA-256 `snapshot_hash`. | Database triggers / row-level immutability enforcement in PostgreSQL. |
| **T3** | **Replay / Double-Order / Double-Booking Holdings** | Double-click or network retry posts `/convert-orders` or `/execute` twice. | Unique `idempotency_key` enforcement on order conversion & execution + status state-machine guard (`CREATED`→`EXECUTED` only once) inside ACID transaction. | Use PostgreSQL `SELECT ... FOR UPDATE` row locking + Redis/distributed idempotency cache under multi-worker deployment. |
| **T4** | **IDOR (Cross-Investor Data Exposure)** | Investor A guesses Investor B's `client_id`, `portfolio_id`, `proposal_id`, or `statement_id`. | Every client-scoped endpoint verifies `client.user_id == current_user.id` when caller holds `INVESTOR` role (`403 Forbidden`), tested in pytest & Playwright. | Regular automated IDOR fuzzing & CERT-In VAPT. |
| **T5** | **Privilege Escalation / Mass Assignment** | Investor sends `roles: ["ADMIN"]` or Compliance attempts to mutate client instruction status. | Strict Pydantic input DTOs disallow privileged fields; RBAC dependencies restrict admin/execution/compliance endpoints (`COMPLIANCE` has zero trade/approval mutation endpoints). | Short-lived tokens + refresh rotation + MFA for all internal staff. |
| **T6** | **Insider Abuse & Audit Tampering** | Staff deletes or edits `audit_events` to hide unauthorized activity. | Zero `PUT`/`PATCH`/`DELETE` routes on `audit_events`; append-only service helper. | Prototype SQLite/local DB admin can still edit rows directly. **Production requires:** streaming audit logs to WORM storage (S3 Object Lock) + SIEM + NIC/NPL NTP sync (CERT-In 180-day & SEBI 5-yr rule). |
| **T7** | **Brute Force / CSRF / XSS / Secret Leakage** | Credential stuffing on `/auth/login`, stolen JWT, or secret leak in repo. | Password hashing (PBKDF2/bcrypt), in-memory login rate limiter, strict CORS origins, React auto-escaping, `.env` excluded from git, zero real PII. | Production requires WAF, HttpOnly Secure SameSite cookies or OAuth2 PKCE + hardware KMS/Vault secret management. |

---

## 3. Mandatory Pre-Production Security Checklist

- Independent **CERT-In empaneled VAPT** and SEBI **CSCRF** tier classification/audit (`SEBI/HO/ITD-1/ITD_CSC_EXT/P/CIR/2024/113` & `2025/119`);
- **CERT-In 6-hour** cyber incident escalation runbook + **NIC/NPL NTP** time sync + **180-day** Indian ICT log retention;
- **DPDP Act 2023 & Rules 2025** (`13 May 2027` deadline): Consent notice (Rule 3), encryption/access safeguards (Rule 6), breach notification to DPBI/principals (Rule 7);
- Hardware/cloud **KMS** encryption for PAN/KYC/bank tokens, **WORM** audit archive, automated encrypted backups & DR drills;
- Third-party vendor security due diligence & NDAs (KRAs, Custodian, Broker, RTA/BSE StAR MF, eSign ASP).
