# Third-Party Integrations & Vendor Landscape

> **Research As-Of Date:** 15 December 2026  
> **Important Note:** In the local prototype, **no live third-party integrations exist**. All external rails are abstracted behind deterministic simulation adapters (`MUTUAL_FUND_RTA_SIMULATOR`, `ETF_EXCHANGE_SIMULATOR`). Access notes below distinguish publicly documented developer programs from closed/contract-only institutional rails.

---

## 1. Integration Matrix by Asset Rail & Function

| Function | Real-World Counterparties (India) | Access Model (Public Docs vs. Contract-Only) | Required Regulatory Prerequisite | Prototype Simulator Equivalent |
| :--- | :--- | :--- | :--- | :--- |
| **Direct MF Order Routing & Reverse Feeds** | **BSE StAR MF** (ICCL), **NSE NMF II** (NCL), **MFU (MF Utilities)**, **CAMS / KFintech** RTAs, **MFCentral** | **Closed / Contract-Only** (API specs/SFTP/SOAP/REST shared only after member/SEBI registration & NDA onboarding). | SEBI PM registration + AMC/RTA or Exchange MF Member onboarding | `MUTUAL_FUND_RTA_SIMULATOR` (NAV-based fractional unit fills) |
| **ETF Order Execution** | SEBI-registered **Stock Brokers** (NSE / BSE CM segment), Broker OMS/FIX/REST APIs (e.g., institutional broker APIs) | **Contract-Only / Member-Gated** (Broker empanelment + exchange algo/API approval). | SEBI PM registration + Client Trading/Demat DDPI/IMA authorization (`PR 59/2026 1.2.2.1.4`) | `ETF_EXCHANGE_SIMULATOR` (integer share/lot fills) |
| **Custody & Depository** | SEBI-registered **Custodians** (NSDL/CDSL DPs, clearing custodians) | **Contract-Only** (Institutional custody agreement, STP/ISO-20022/SFTP feeds). | Mandatory under `Reg 19` (unless SEBI exempts SoA MFs for PRIM) | Internal `Holding` + `CashLedgerEntry` client-wise ledger |
| **Client Bank & Fund Settlement** | Scheduled Commercial Banks (`Reg 16(9)`) — Escrow/Pool & Virtual Accounts, NPCI NACH / Payment Aggregators | **Contract-Only** (Corporate banking API / host-to-host SFTP + RBI-compliant POA if debiting client bank per `PR 59/2026 1.2.2.1.4`). | SEBI PM registration + Bank KYC + RBI POA compliance | Synthetic `CashLedgerEntry` deposits/debits |
| **KYC, AML & Sanctions** | **KRAs** (CVL, NDML, CAMS KRA, Karvy KRA, NSE KRA), **CKYCR** (CERSAI), AML/PEP screening vendors | **Contract-Only** (SEBI-registered intermediary code required to fetch/modify KRA/CKYC records). | SEBI PM registration + FIU-IND RE registration | Synthetic `KycCase` / `KycDocument` checklist |
| **eSign & Digital Contracting** | UIDAI-licensed **ASPs / ESPs** (Aadhaar eSign, eStamping via SHCIL/NeSL) | **Commercial Contract + Public Specs** (ESP APIs documented for contracted business entities; Aadhaar eSign requires ASP onboarding). | Legal entity + Aadhaar ASP/ESP agreement + state e-stamp compliance | In-app click-wrap demo acceptance + versioned SHA-256 snapshot |
| **Market Data & NAV Feeds** | **AMFI NAVAll** (public daily end-of-day MF NAV text feed), **NSE/BSE** licensed market data vendors, RTA feed files | AMFI EOD NAV file is **public**; real-time/intraday ETF quotes & redistribution require **commercial exchange data vendor licenses**. | Exchange data license for live ETF quotes | Static/deterministic `DEMO-*` `InstrumentPrice` table |
| **Notifications & Storage** | Email/SMS (DLT-registered in India under TRAI), WORM/Object Storage (India-region cloud per DPDP/CERT-In/CSCRF) | Public developer APIs + DLT registration (India telecom) + CSCRF vendor diligence/NDA. | TRAI DLT entity registration; CSCRF cloud compliance | In-app `NotificationEvent` table |

---

## 2. Recommended Integration Sequence for Production Readiness (Post-SEBI Approval)

1. **Phase A — Legal & Custody Foundation:** Appointed Scheduled Commercial Bank (`Reg 16(9)`), SEBI-registered Custodian & DP (`Reg 19`), KRA/CKYCR & FIU-IND setup, and Aadhaar eSign/e-stamp ASP.
2. **Phase B — Market & RTA Connectivity:** Empanel NSE/BSE broker for ETFs + BSE StAR MF / NSE NMF II / MFU / CAMS-KFintech institutional feeds for Direct Mutual Funds; certify daily NAV, CAS/reverse-feed, and bank reconciliation jobs.
3. **Phase C — Security & Compliance Gate:** Complete CSCRF VAPT via CERT-In empaneled auditor, NTP sync to NIC/NPL, 180-day log retention in India, DPDP Rule 3/Rule 5 privacy notice & safeguards (effective 13 May 2027), and SEBI SI Portal reporting integration.
