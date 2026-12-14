# Demonstration Script (5–8 Minutes)

> **Purpose:** Walks a stakeholder through the complete Indian **ND-PMS / PRIM** local prototype workflow using seeded synthetic data (`DEMO-*` instruments, fake investors, simulated RTA/Exchange execution).

---

## Pre-Demo Reset (Clean State)
```powershell
python scripts\reset_demo_data.py
```
Start both servers in separate terminals:
- Terminal 1: `cd apps\api; python -m uvicorn app.main:app --port 8000`
- Terminal 2: `cd apps\web; npm run dev`

Open `http://localhost:5173`. Notice the **persistent amber synthetic-demo banner** confirming this is a non-SEBI-registered local prototype.

---

## Step 1: Operations Overview & Client Onboarding (1.5 min)
1. Click **Operations (`ops@demo-prim.local`)** quick-fill button → **Sign in**.
2. Inspect **Operations Overview**: Simulated Total AUM (`₹70,23,857.14`), pipeline bar chart, recent proposals, and orders.
3. Open **Onboarding / KYC**: show `DEMO-CLI-0001` (`Aarav Mehta`, `ACTIVE`), `DEMO-CLI-0002` (`Priya Nair`, `ACTIVE`), and `DEMO-CLI-0003` (`Rohan Kulkarni`, `KYC_IN_REVIEW`).
4. Click **Clients** → **Detail** on Aarav Mehta → **Risk Profile & Mandate**: show `PER_ORDER` approval mode, ₹25,00,000 minimum investment rule (`Reg 33(1)`), and 25% associate AMC cap (`PR 59/2026`).

## Step 2: Instrument Catalogue & Portfolio Builder (1.5 min)
1. Open **Instruments**: show `DEMO-MF-EQ-001`, `DEMO-MF-DEBT-001` (`MUTUAL_FUND_RTA_SIMULATOR`), `DEMO-ETF-EQ-001`, `DEMO-ETF-GOLD-001` (`ETF_EXCHANGE_SIMULATOR`), and `DEMO-MF-FLEX-001` (Associate AMC flag). Point out `DEMO-SIF-EQ-001` is **excluded** by default in MVP scope.
2. Open **Portfolio Builder**: adjust weights to show live **100.00% allocation sum enforcement** (button disables whenever total ≠ 100%).
3. Open **Proposals** → click **Inspect** on `PROP-2026-0001` (`Tranche 2 Deployment: ₹10,00,000`, status `SUBMITTED`). Note the immutable `snapshot_hash` and the **Fork New Version** control (editing never mutates an approved snapshot in place).

## Step 3: Investor Portal — Explicit Non-Discretionary Approval (2 min)
1. Click **Sign out** → quick-fill **Investor (Aarav)** (`aarav.mehta@demo-investor.local`) → **Sign in**.
2. Notice the portal switches to `/portal/dashboard` with Aarav's segregated AUM (`₹30,23,857.14`) and **Pending Approval** alert.
3. Click **Review & Decide** on `PROP-2026-0001`:
   - Review rationale, risk disclosures, fee snapshot, Direct MF (`DEMO-MF-DEBT-001`) + ETF (`DEMO-ETF-GOLD-001`) lines, and assumed synthetic prices.
   - Check the explicit confirmation checkbox and click **Approve Exact Proposal v1**.

## Step 4: Operations — Idempotent Order Conversion & Mock Execution (1.5 min)
1. Sign out → sign back in as **Operations** (`ops@demo-prim.local`).
2. Open **Approval Queue**: locate Aarav's `APPROVED` instruction → click **Convert to Simulated Orders**.
3. Open **Orders & Simulator**:
   - Execute `DEMO-MF-DEBT-001` (`MUTUAL_FUND_RTA_SIMULATOR`) via **Simulate Execute** → settles fractional NAV units.
   - Optionally demonstrate **Fail** on `DEMO-ETF-GOLD-001` (`ETF_EXCHANGE_SIMULATOR`) to prove failed orders **never** alter holdings or debit client cash.
4. Open Aarav's **Holdings & Cash Ledger** (`/ops/clients` → Aarav → click `PORT-2026-0001`): verify holdings and cash updated **exactly once**.

## Step 5: Compliance, Grievances, Statements & Immutable Audit Trail (1 min)
1. Open **Compliance Alerts** (shows associate AMC warning) and **Grievances** (21-calendar-day SLA per `Reg 16(14)`).
2. Open **Statements** → **Generate Statement** → **Download Statement** (`.txt` summary with synthetic disclaimer).
3. Open **Audit Trail** (`/ops/audit`): verify timestamped IST entries for `CLIENT_INSTRUCTION_APPROVED`, `INSTRUCTION_CONVERTED_TO_ORDERS`, `ORDER_EXECUTED`, and `STATEMENT_GENERATED`.
