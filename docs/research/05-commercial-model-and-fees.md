# Commercial Model, Fee Rules & Billing Considerations

> **Research As-Of Date:** 15 December 2026  
> **Disclaimer:** Fee structures below distinguish binding 2026 Regulations from SEBI Board policy announcements awaiting circular text (`Reg 34`). **Not tax or legal advice.**

---

## 1. Regulatory Constraints on PMS & PRIM Fees

| Rule / Constraint | Legal Status (as of 15 Dec 2026) | Source | Impact on Product & Billing |
| :--- | :--- | :--- | :--- |
| **No Upfront Fees** | **Binding Law** (eff. 1 Apr 2027; already binding under 2020 Regs) | `Reg 15(3)(b)`, SEBI (PM) Regs 2026; `MC Para 6.1.3.1` | Zero onboarding/setup/upfront fees allowed directly or indirectly. |
| **No Return Guarantee** | **Binding Law** | `Reg 15(3)(a)` | Cannot assure/guarantee returns under any fee tier. |
| **Direct MF Plans Only / No Distribution Commission** | **Binding Law** (applies *mutatis mutandis* to PRIM via `Reg 29(2)`) | `Reg 17(1)(g)` | Must invest only in Direct Plans; **zero trail/upfront MF distribution fees** can be charged or received on client assets. |
| **Fixed Management Fee Cap ≤ 1.00% p.a. of AUM** | **SEBI Board-Approved Policy** (Circular under `Reg 34` awaited) | `PR No. 59/2026`, Item `1.2.1.5.2(vi)` | Prototype defaults `max_fixed_fee_pct = 1.00%` as configurable rule; must verify final `Reg 34` circular formula (daily average vs. month-end AUM, GST inclusivity). |
| **Performance Fee & High-Water Mark (HWM)** | **Binding Framework (2025 MC)** + **PR 59/2026 permits under PRIM** | `Reg 15(3)(a)`; `MC Para 6.1.3.6–6.1.3.9`; `PR 59/2026 1.2.1.5.2(vi)` | Allowed with explicit client consent; computed **≥ quarterly** only on net appreciation above previously achieved HWM, adjusted proportionately for interim inflows/withdrawals. |
| **Exit Load Waiver under PRIM** | **SEBI Board-Approved Policy** (Circular under `Reg 34` awaited) | `PR No. 59/2026`, Item `1.2.1.5.2(iv)` | Unlike general PMS (`3%/2%/1%` in yrs 1/2/3 under `MC Para 6.1.4.1`), PRIM is slated for **0% PMS exit load** (underlying AMC scheme exit loads, if any, still apply at scheme level!). |
| **Operating Expense Cap ≤ 0.50% p.a. (excl. brokerage & statutory levies)** | **2025 MC + PR 59/2026 (`1.2.2.1.7`)** | `MC Para 6.1.3.3`; `PR 59/2026` | Non-fee operating expenses (custody, RTA/bank/audit pass-throughs) capped at 0.50% p.a. of avg daily AUM; statutory levies (STT, stamp duty, GST, SEBI turnover) excluded per PR 59/2026. |
| **Associate Service Fee Cap (≤ 20%)** | **2025 MC (`Para 6.1.3.4`)** | `MC Para 6.1.3.4` | Broking/demat/custody charges paid to self/associates capped at 20% by value per associate per service per FY. |

---

## 2. Commercial Fee Options & Unit Economics Illustration (Synthetic)

Assuming average client AUM of **₹25,00,000** (minimum PRIM ticket) to **₹50,00,000**:

1. **Option A — Pure Fixed Management Fee (e.g., 0.75% p.a. or 1.00% p.a. max):**
   - Formula: `Fee = Average_Daily_AUM × Annual_Rate × (Days_in_Period / 365)`
   - At `0.75%` p.a. on ₹25,00,000 for 90 days: `25,00,000 × 0.0075 × (90 / 365) = ₹4,623.29` (before GST).
   - At `1.00%` p.a. on ₹25,00,000 for 365 days: `₹25,000.00 / year` (₹2,083/month).
   - *Takeaway:* Pure 1% fixed fees at ₹25L ticket yield modest revenue (~₹25k/client/yr), requiring digital automation (`Reg 17(1)(j)` / low ops cost) and scale (e.g., 500–1,000 clients = ₹125–250 Cr AUM = ₹1.25–2.50 Cr revenue) to break even against ₹2 Cr net worth, PO + CO salaries, custody, and CSCRF audit costs.
2. **Option B — Low Fixed Base + Performance Fee (Hybrid, e.g., 0.50% fixed + 10% profit share over hurdle/HWM):**
   - Requires clear HWM computation, hurdle-rate disclosure, and `Para 6.1.3A` Fee Calculation Tool preview.
   - *Open regulatory question:* Will SEBI's `Reg 34` circular cap total combined fee or only the fixed component (`PR 59/2026` says *"Fixed management fee capped at a maximum of 1%... The model of performance based fee is also permitted"*)?

---

## 3. GST, Tax & Double-Charging Questions for Professional Advisors

- **GST (18% on Portfolio Management Services):** Does the `1.00%` PR 59/2026 fee cap exclude GST (standard SEBI practice for statutory levies per `PR 59/2026 1.2.2.1.7`)? Confirm with tax/securities counsel.
- **No Double-Charging Principle:** When investing in MF/ETF units, clients already pay the **scheme's Direct Total Expense Ratio (TER)** inside the NAV. Under `Reg 17(1)(g)`, the PM **cannot** earn AMC commissions, and must clearly disclose both PMS management fees and underlying MF/ETF expense ratios in the Disclosure Document & Fee Tool (`Third Schedule Cl. 13`).
- **Capital Gains & TDS (`Reg 23(3)`):** Each rebalance/redemption triggers client-level short/long-term capital gains tax in the hands of the investor (equity MF/ETF vs. debt/gold MF taxation), plus TDS if NRI (`Income-tax Act, 2025` cited in `Reg 23(3)`). Prototype notes tax-lot implications as a future reporting requirement.
