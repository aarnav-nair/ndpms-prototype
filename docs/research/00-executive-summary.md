# Executive Summary: Indian ND-PMS / PRIM Fintech Feasibility Study

> **Research As-Of Date:** 15 December 2026  
> **Disclaimer:** This document is regulatory and product feasibility research, **not legal advice** and not an endorsement of regulatory compliance. All prototype features use **100% synthetic data** (`DEMO-*` instruments) and **simulated execution**.

---

## 1. What the Company Is Trying to Build

The company is exploring a regulated Indian **Non-Discretionary Portfolio Management Service (ND-PMS)** technology and operations platform focused on a narrow, transparent investment universe:
- **Direct plans of Indian Mutual Funds** (including **Index Funds**); and
- **Exchange-Traded Funds (ETFs)**.

Historically, operating a SEBI-registered PMS required a ₹5 crore minimum net worth and a ₹50 lakh minimum investment per client (except for Accredited Investors under the SEBI (Portfolio Managers) Regulations, 2020), making a mutual-fund/ETF-only offering operationally heavy and economically constrained.

On **7 October 2026** (published in the Gazette of India on **8 October 2026**, uploaded on SEBI's website on **12 October 2026**), SEBI notified the **SEBI (Portfolio Managers) Regulations, 2026** (`F. No. SEBI/LAD-DOP/2026/322`), taking effect on **1 April 2027** and repealing the 2020 Regulations. Chapter VI (Regulations 29–34) introduces **PRIM** (*Portfolio Management Service Route for Investment in Mutual Fund units*), which lowers the minimum client ticket to **₹25 lakh** and creates a dedicated **PRIM-only registration tier** with a **₹2 crore** net worth requirement.

---

## 2. Recommended Working Regulatory Route & Why

| Route | Legal Basis | Min Net Worth | Min Client Ticket | Verdict for Company |
| :--- | :--- | :--- | :--- | :--- |
| **Route A (Primary Recommended):** New entity obtaining **PRIM-only Portfolio Manager registration** | Ch. VI, Regs 29–34, SEBI (PM) Regs 2026 (eff. 1 Apr 2027) | **₹2 crore** (≥10% / ₹20L in unencumbered liquid assets) | **₹25 lakh** | **Best fit** for a dedicated MF/ETF ND-PMS fintech targeting ₹25L+ clients, provided SEBI's implementing circulars (awaited) permit ND-PMS operation under PRIM-only registration. |
| **Route B (Alternative / Partner):** Existing SEBI-registered PM offering **PRIM as a segregated investment approach** | Reg 30(2), SEBI (PM) Regs 2026 | Existing PM's **₹5 crore** net worth | **₹25 lakh** (for the PRIM approach) | Viable faster go-to-market **if** the company acquires or partners as a technology vendor with a registered PM—but technology vendor status does **not** confer PMS registration. |
| **Route C (Individual/Strategy):** **Independent Fund Manager (IFM)** affiliated with a registered PM | Reg 2(1)(n), Reg 4(b)(iii), Reg 17(2)(a)(iii), SEBI (PM) Regs 2026 + PR 59/2026 | Host PM holds net worth; IFM meets PO qualifications | Per host PM / PRIM rules | **Not a standalone corporate license.** An IFM cannot hold client funds, cannot bill clients directly, must route orders through the host PM's infrastructure, and the host PM bears full liability. |

### Why Not Conflate Adjacent Licenses
- **Execution Only Platform (EOP Cat-1 / Cat-2):** Only facilitates execution/non-financial transactions in direct MF plans (no portfolio management, no ETF exchange management as PMS, no discretionary/non-discretionary advisory mandate). Cat-1 acts as AMC agent; Cat-2 acts as exchange stock broker.
- **Investment Adviser (IA):** Gives advice for a fee (subject to per-family fee caps / AUA caps and MITC rules under the Feb 6, 2026 IA Master Circular), requires explicit positive client consent for execution, and cannot manage portfolios under a PMS Investment Management Agreement.
- **"Semi-Registered ND-PMS":** **Does not exist** in Indian securities law. Under Section 12(1) of the SEBI Act, 1992 and the 2020/2026 PM Regulations, registration is binary (registered or unregistered). Possible business meanings (e.g., IFM affiliation, tech vendor under an existing PM, EOP, or pre-effective application) must never be treated as provisional permission to manage client portfolios.

---

## 3. What Is Known, Unknown, and Must Be Confirmed

### Verified Facts (as of 15 December 2026)
1. **Effective Date Gap:** The 2026 Regulations take effect **1 April 2027**. Until 31 March 2027, the **2020 Regulations** (₹5 crore net worth, ₹50 lakh client minimum, no PRIM chapter) remain operative law.
2. **₹25 Lakh Clue:** Regulation 33(1) establishes **₹25 lakh** as the **minimum investment per client** under PRIM—it is **not** company net worth (₹2 crore for PRIM-only), application fee (₹1 lakh), registration fee (₹10 lakh), or 3-year renewal fee (₹5 lakh).
3. **Permissible Instruments:** Regulation 32 permits **direct plans of Indian mutual funds, index funds, ETFs, and Specialized Investment Funds (SIFs)**. Our product intentionally restricts scope further to **direct MFs, index funds, and ETFs only** (SIFs excluded from MVP).
4. **Non-Discretionary Compatibility:** Textually, Chapter VI (`Reg 29(2)`) does **not** exclude the definition of Non-Discretionary Portfolio Manager (`Reg 2(1)(w)`), `Reg 16(1)`, or `Third Schedule Clause 3` (which specifically requires non-discretionary instruction terms). Thus ND-PMS + PRIM is textually compatible, subject to confirmation via awaited SEBI operational circulars under `Reg 30(1)` and `Reg 34`.
5. **Custodian Requirement (`Reg 19`):** `Reg 29(2)` does **not** exempt PRIM from `Reg 19` ("Every portfolio manager, other than a portfolio manager who provides only advisory services, shall appoint a custodian..."). Unless SEBI issues an exemption/clarification under `Reg 34` or `Reg 45`, custodian appointment applies to PRIM.
6. **Board Policy vs. Codified Rule Gap:** PR No. 59/2026 (24 Sep 2026) announced a **1% p.a. fixed management fee cap**, **25% cap on affiliated/associate AMC schemes**, **exit load waiver**, and **MFD–PRIM client segregation** (except accredited investors), plus 7 IFM safeguards. In the Gazette text (`Reg 34` and `Reg 2(1)(n)`), these are delegated to **"conditions as may be specified by the Board"**—meaning binding SEBI implementing circulars are still awaited as of 15 December 2026.

### Unknowns Requiring Employer & Legal Counsel Action
- Company legal entity status, existing promoter/group entities (e.g., whether an affiliate is an AMC or MFD), capital availability (₹2 Cr+ buffer plus operating runway), and staffing (Principal Officer + separate Compliance Officer per `Reg 27(3)`).
- Whether SEBI's forthcoming PRIM circulars will allow per-mandate standing instructions or strictly require per-order explicit consent for ND-PMS, and whether `Reg 16(4)` (Accredited Investor exemption from minimum ticket) extends to `Reg 33(1)`.
- Whether custodian appointment (`Reg 19`) will be relaxed for Statement-of-Account (SoA) direct mutual fund holdings vs. Demat ETFs.

---

## 4. Most Material Regulatory Risks

1. **Premature Activity Risk (Pre-Registration / Pre-1 April 2027):** Onboarding real clients, soliciting funds, publishing performance claims, or executing trades before obtaining a SEBI Certificate of Registration violates Section 12(1) of the SEBI Act, 1992.
2. **Board Decision vs. Binding Circular Risk:** Building business economics on PR 59/2026 items (e.g., 1% fee cap, exit load waiver, IFM fee sharing) before SEBI issues the binding circulars under `Reg 34` / `Reg 30(1)`.
3. **Instruction Integrity Risk in ND-PMS:** Executing any transaction without verifiable, immutable client direction bound to an exact proposal version and disclosures breaches `Reg 2(1)(w)` and `Reg 16(1)`.
4. **Custody, Segregation & Bank Account Risk:** Failing to maintain client-wise segregation (`Reg 16(8)`), separate Scheduled Commercial Bank account for client funds (`Reg 16(9)`), daily reconciliation (`PMS Master Circular Para 2.2.2.4`), or custodian appointment (`Reg 19`).
5. **Cyber & Privacy Readiness:** SEBI CSCRF (`2024/113`, `2025/119`), CERT-In 6-hour incident reporting (`20(3)/2022-CERT-In`), and DPDP Rules 2025 (`G.S.R. 846(E)` full fiduciary milestone **13 May 2027**).

---

## 5. What the Prototype Will and Will Not Demonstrate

| Demonstrated in Local Prototype | Explicitly Out of Scope (Not Production / Not Regulated) |
| :--- | :--- |
| Role-based Operations Console + Investor Portal sharing one FastAPI/SQLAlchemy backend | SEBI registration, real regulatory filings, or SEBI-approved legal templates |
| Synthetic KYC checklist, risk profile, demo agreement/mandate versioning | Live KRA/CKYC, UIDAI Aadhaar eSign, or PMLA/FIU-IND screening |
| Portfolio builder (`DEMO-*` MF Direct & ETF instruments), deterministic INR decimal math, configurable prudential/associate alerts | Live AMC/RTA (CAMS/KFintech/MFCentral), BSE StAR MF / NSE NMF II, broker, or DP/custodian APIs |
| Immutable proposal version snapshots + explicit per-order client approval + idempotent mock order/execution + client-wise holdings & cash ledger | Real money movement, bank POA, live NAV/market feeds, or tamper-proof WORM regulatory archiving |
| Configurable demo fee preview/ledger, compliance exception queue, 21-day SLA grievance tracker, append-only audit log | Audited financial statements, CA certifications, or statutory tax/GST filings |
