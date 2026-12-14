# Open Questions, Working Assumptions & Counsel Action Register

> **Research As-Of Date:** 15 December 2026  
> **Rule:** Unresolved legal interpretations are **not** hardcoded as definitive compliance rules in the prototype. Instead, configurable parameters and conservative product defaults are used.

---

## 1. Company & Business Unknowns (Internal Stakeholder Decisions)

| ID | Unknown | Working Assumption Used | Why It Matters | Who Can Answer | Impact If Wrong | Prototype Default |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **UQ-01** | Entity legal status, incorporation, & existing licences | New corporate entity seeking standalone PRIM-only registration (Route A) | Determines whether ₹2 Cr vs. ₹5 Cr net worth applies & whether MFD/IA segregation triggers | Management / Company Secretary | If an existing PM or MFD/AMC group entity, Route B or segregation rules apply | Configurable demo org settings |
| **UQ-02** | Available capital & runway | Assumes ≥ ₹2 Cr net worth + ₹20L liquid assets + ops runway can be arranged by Apr 2027 | Mandatory under `Reg 31(1)(iii)` at application and continuously | Founders / CFO | Cannot obtain PRIM-only registration; must explore Tech Vendor / IFM partnership | Displayed in readiness checklist only |
| **UQ-03** | Principal Officer & separate Compliance Officer candidates | Two distinct individuals meeting `Reg 31(2)` & `Reg 27(3)` will be hired | `Reg 27(3)` prohibits PO from doubling as CO | HR / Founders | Registration rejection under `Reg 3(3)` | Demo accounts model separate `PORTFOLIO_MANAGER` & `COMPLIANCE` roles |
| **UQ-04** | Group / associate AMC or MFD relationships | Assumed none in demo; configurable `is_associate_amc` flag & 25% cap | Triggers `Reg 15(1)(c)` prior consent & `PR 59/2026` 25% associate AMC cap | Founders / Legal | Unflagged breaches violate conflict rules | Configurable `max_associate_amc_pct = 25.00%` + alert engine |
| **UQ-05** | Exact meaning manager intended by "semi-registered ND-PMS" | Treated as colloquial reference to IFM affiliation or Tech Vendor under a registered PM | "Semi-registered" does not exist in SEBI law; acting without registration is illegal | Hiring Manager / Product Lead | Severe SEBI enforcement risk under Sec. 12(1) SEBI Act | Explicitly flagged as non-existent legal status in docs & UI banner |

---

## 2. Unresolved Regulatory Questions for Securities Counsel / SEBI

| ID | Regulatory Question | Competing Interpretations / Ambiguity | Source Reference | Prototype Default |
| :-: | :--- | :--- | :--- | :--- |
| **LQ-01** | **Non-Discretionary Standing Mandate vs. Per-Order Consent under PRIM:** Does `Reg 16(1)` ("in accordance with the directions of the client") require explicit approval per order/rebalance, or can a signed mandate authorize rule-based rebalancing? | Text allows client directions via `Third Schedule Cl. 3`; conservative reading requires explicit transaction-level approval to avoid crossing into Discretionary PMS. | `Reg 2(1)(w)`, `Reg 16(1)`, `3rd Sch. Cl. 3`, `Reg 34` | **Strict per-proposal / per-order explicit investor approval** with immutable snapshot. |
| **LQ-02** | **Awaited `Reg 30(1)` & `Reg 34` Circulars:** When will SEBI notify the PRIM registration form, 1% fee cap text, 25% associate AMC cap, exit load waiver, and MFD–PRIM segregation rules? | Currently documented in Board `PR 59/2026`, not yet codified into binding circulars. | `Reg 30(1)`, `Reg 34`, `PR 59/2026 1.2.1.5` | Parameters stored in `compliance_rules` / `fee_schedules` as **configurable demo defaults**, marked unverified until circular release. |
| **LQ-03** | **Custodian Requirement (`Reg 19`) for SoA Direct Mutual Funds:** Must a PRIM PM appoint a custodian if holding only SoA MF units, or only for Demat ETFs/Demat MFs? | `Reg 29(2)` omits `Reg 19` from its exemptions, meaning custodian appointment textually applies unless SEBI clarifies otherwise. | `Reg 19`, `Reg 29(2)`, `Reg 34` | Custody & channel metadata modeled separately for RTA MF vs. Exchange ETF; production blocker flagged. |
| **LQ-04** | **Accredited Investor Exemption on ₹25L PRIM Ticket:** Does `Reg 16(4)` (exempting Accredited Investors from minimum ticket) extend to `Reg 33(1)` (₹25L PRIM minimum)? | `Reg 29(2)(f)` excludes `Reg 16(3)` but leaves `Reg 16(4)` intact, yet `Reg 33(1)` states ₹25L flatly without an AI carve-out. | `Reg 16(4)`, `Reg 29(2)(f)`, `Reg 33(1)` | Enforce configurable `min_investment_inr = 2500000` (₹25L) by default, with explicit override flag/alert. |
| **LQ-05** | **Decision-Making Employees under PRIM (`Reg 4(b)(iii)`):** Do junior investment staff under a PRIM-only PM need 5 years general PO experience (`4(b)(i)`) or 2 years PRIM PO experience (`31(2)`)? | `Reg 29(2)(b)` excludes `4(b)(i)-(ii)` but not `4(b)(iii)`. | `Reg 4(b)(iii)`, `Reg 29(2)(b)`, `Reg 31(2)` | Logged for counsel review before hiring team. |
| **LQ-06** | **Combined Fee Cap & GST Treatment:** Does the 1% fixed cap under PR 59/2026 exclude GST (18%) and how does it interact with optional performance fees? | PR 59/2026 says *"Fixed management fee capped at a maximum of 1%... performance based fee is also permitted."* | `PR 59/2026 1.2.1.5.2(vi)`, `Reg 15(3)` | Fee preview shows explicit rate, basis, formula, and disclaimer noting GST/circular verification pending. |
| **LQ-07** | **IFM Commercial & Operational Rules (`Reg 2(1)(n)`):** Exact onboarding, APMI database, revenue-share, and exit-option mechanics. | Awaited SEBI circular. | `Reg 2(1)(n)`, `PR 59/2026 1.2.1.7` | IFM route documented as infeasible for standalone launch today; excluded from MVP runtime. |
