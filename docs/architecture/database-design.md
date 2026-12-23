# Database Design

> **Engine Support:** PostgreSQL 16 (primary `docker-compose.yml`) and SQLite (`ndpms_demo.db` portable fallback).  
> **Financial Arithmetic:** All INR amounts use `Numeric(18, 4)`; quantities/units use `Numeric(18, 6)`; percentages/rates use `Numeric(8, 4)`. **Never binary `FLOAT`.**  
> **Timestamps:** Stored in UTC (`DateTime(timezone=True)`); formatted in UI as `Asia/Kolkata` (`IST`).

---

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    users ||--o{ user_roles : has
    roles ||--o{ user_roles : assigned
    users ||--o| clients : owns
    clients ||--o{ client_contacts : has
    clients ||--o{ kyc_cases : undergoes
    kyc_cases ||--o{ kyc_documents : includes
    clients ||--o{ risk_profiles : assessed
    clients ||--o{ agreement_acceptances : signs
    agreements ||--o{ agreement_versions : versions
    agreement_versions ||--o{ agreement_acceptances : accepted_in
    clients ||--o{ investment_mandates : defines
    investment_mandates ||--o{ mandate_versions : versions

    clients ||--o{ portfolios : owns
    portfolios ||--o{ portfolio_allocations : targets
    instruments ||--o{ portfolio_allocations : allocated
    instruments ||--o{ instrument_prices : priced_at

    portfolios ||--o{ proposals : receives
    proposals ||--o{ proposal_versions : versions
    proposal_versions ||--o{ proposal_lines : contains
    proposal_versions ||--o{ client_instructions : approved_by
    mandate_versions ||--o{ client_instructions : governs

    client_instructions ||--o{ orders : generates
    orders ||--o{ order_events : logs
    orders ||--o{ executions : fills
    portfolios ||--o{ holdings : holds
    portfolios ||--o{ cash_ledger_entries : records
    portfolios ||--o{ valuation_snapshots : valued_at

    portfolios ||--o{ fee_calculations : billed
    fee_schedules ||--o{ fee_calculations : applies
    fee_calculations ||--o{ fee_ledger_entries : posts
    portfolios ||--o{ statement_reports : exports

    compliance_rules ||--o{ compliance_alerts : triggers
    clients ||--o{ compliance_alerts : flagged_on
    clients ||--o{ grievances : raises
    grievances ||--o{ grievance_events : tracks
    users ||--o{ audit_events : performs
```

---

## 2. Core Table Specifications & Invariants

| Domain | Tables | Key Columns & Constraints |
| :--- | :--- | :--- |
| **Identity & RBAC** | `users`, `roles`, `user_roles` | `users.email` (unique), `password_hash`, `is_active`; `roles.name` (`ADMIN`, `OPERATIONS`, `PORTFOLIO_MANAGER`, `COMPLIANCE`, `INVESTOR`); composite PK on `user_roles`. |
| **Client & Onboarding** | `clients`, `client_contacts`, `kyc_cases`, `kyc_documents`, `risk_profiles` | `clients.client_code` (unique `DEMO-CLI-*`), `user_id` (FK, nullable for staff-created invite, unique per investor), `onboarding_status`, `is_accredited_investor` (default False), `is_synthetic` (`True`). `kyc_cases.status` (`NOT_STARTED`, `IN_REVIEW`, `VERIFIED`, `REJECTED`). `risk_profiles.score`, `risk_category`, `horizon_years`. |
| **Agreements & Mandates** | `agreements`, `agreement_versions`, `agreement_acceptances`, `investment_mandates`, `mandate_versions` | `agreement_versions` (`code`: `DISCLOSURE_DOC` / `MITC` / `IMA`, `version_no`, `content_markdown`, `content_hash`). `mandate_versions` (`version_no`, `approval_mode='PER_ORDER'`, `min_investment_inr`, `max_single_instrument_pct`, `max_associate_amc_pct`, `allowed_channels`, `status='ACTIVE'`). |
| **Instruments** | `instruments`, `instrument_prices` | `instruments.code` (unique `DEMO-*`), `name`, `instrument_type` (`MF_DIRECT`, `INDEX_FUND_DIRECT`, `ETF`), `amc_name`, `is_direct_plan`, `is_associate_amc`, `execution_channel` (`MUTUAL_FUND_RTA_SIMULATOR`, `ETF_EXCHANGE_SIMULATOR`), `lot_size`, `min_order_inr`, `risk_label`. `instrument_prices` (`nav_or_price_inr`, `priced_at`). |
| **Portfolios & Proposals** | `portfolios`, `portfolio_allocations`, `proposals`, `proposal_versions`, `proposal_lines` | `portfolios` (`client_id`, `mandate_version_id`, `initial_investment_inr`, `status`). `portfolio_allocations` (`target_pct` summing to `100.0000`). `proposal_versions` (`proposal_id`, `version_no`, `mandate_version_id`, `status`: `DRAFT`/`SUBMITTED`/`APPROVED`/`REJECTED`/`SUPERSEDED`, `rationale`, `risk_disclosure_snapshot`, `snapshot_hash`, `is_rebalance`). `proposal_lines` (`instrument_id`, `action`: `BUY`/`SELL`, `amount_inr`, `estimated_units`, `assumed_price_inr`, `price_timestamp`). |
| **Client Instructions** | `client_instructions` | `proposal_version_id`, `mandate_version_id`, `investor_user_id`, `decision` (`APPROVED`/`REJECTED`/`REVOKED`), `confirmation_text`, `snapshot_hash`, `expires_at`, `decided_at`, `converted_at`. Unique constraint on `(proposal_version_id, investor_user_id)` prevents duplicate conflicting decisions. |
| **Orders & Execution** | `orders`, `order_events`, `executions` | `orders` (`client_instruction_id`, `proposal_line_id`, `idempotency_key` unique per instruction/line, `execution_channel`, `status`: `CREATED`/`SENT`/`EXECUTED`/`PARTIALLY_EXECUTED`/`FAILED`/`CANCELLED`, `ordered_amount_inr`, `ordered_units`, `filled_units`, `filled_amount_inr`). `executions` (`order_id`, `external_ref`, `fill_price_inr`, `filled_units`, `fill_amount_inr`, `status`, `executed_at`). |
| **Client-Wise Ledger** | `holdings`, `cash_ledger_entries`, `valuation_snapshots` | `holdings` unique on `(portfolio_id, instrument_id)` (`units`, `avg_cost_inr`, `invested_cost_inr`). `cash_ledger_entries` (`portfolio_id`, `entry_type`: `DEPOSIT`/`ORDER_DEBIT`/`ORDER_CREDIT`/`FEE_DEBIT`, `amount_inr`, `balance_after_inr`, `reference_id`). `valuation_snapshots` (`portfolio_id`, `holdings_value_inr`, `cash_balance_inr`, `total_aum_inr`, `unrealized_pnl_inr`, `valued_at`). |
| **Fees, Compliance, Grievances & Audit** | `fee_schedules`, `fee_calculations`, `fee_ledger_entries`, `statement_reports`, `compliance_rules`, `compliance_alerts`, `grievances`, `grievance_events`, `audit_events`, `notification_events`, `system_settings` | `fee_schedules` (`fixed_rate_pct`, `upfront_fee_pct=0`, `performance_fee_pct`). `grievances` (`sla_due_at = created_at + 21 days`, `status`). `audit_events` (append-only: `actor_user_id`, `actor_role`, `action`, `entity_type`, `entity_id`, `previous_state`, `new_state`, `correlation_id`, `created_at`). |

---

## 3. Data Classification & Retention Plan (Production Reference)

- **Class 1 (PII / KYC):** Stored strictly synthetic in prototype; in production encrypted at rest (KMS), KRA/CKYC tokenized, masked in logs, subject to DPDP Rules 2025 (`13 May 2027`) erasure/notice rules & PMLA 5-year post-cessation hold.
- **Class 2 (Financial Instructions, Ledger & Audit):** Retained minimum **5 years** (`Reg 22`, SEBI PM Regs 2026); production requires immutable WORM object storage + CERT-In 180-day ICT log retention in India.


---

## 4. ETF Due Diligence, Risk Profiling, Monitoring & Momentum Extensions

- **`etf_universe` & `etf_scorecards`:** Stores ETF Fit/Efficiency/Tradability metrics (`isin`, `ticker`, `asset_class`, `primary_index`, `aum_cr`, `avg_daily_volume_cr`, `bid_ask_spread_pct`, `tracking_error_pct`, `inav_inr`, `premium_discount_pct`, `sector_weights_json`, `is_tactical_momentum`) and computed `cost_score`, `liquidity_score`, `composite_rank_score`, `is_excluded`, `selection_status`, and `rationale_summary`.
- **`risk_profiles` extensions:** Stores questionnaire financial/behavioral inputs (`goals_json`, `monthly_income_inr`, `monthly_expense_inr`, `existing_assets_inr`, `liabilities_inr`, `emergency_fund_months`, `loss_tolerance_pct`, `experience_years`), computed `risk_capacity_score`, `risk_appetite_score`, `expected_return_range`, `max_equity_pct`, and `max_tactical_etf_pct`.
- **`portfolios` monitoring columns + `portfolio_alerts` + `portfolio_reviews`:** Tracks `high_water_mark_inr`, `last_value_inr`, `current_drawdown_pct`, `volatility_30d_pct`, `benchmark_tracking_error_pct`, open/closed alerts, and monthly/quarterly review notes.
- **`momentum_signals`:** Append-only history of computed 0?100 momentum scores (`BUY_HOLD`, `HOLD`, `WEAK`, `EXIT_RECOMMENDED`, `DATA_UNAVAILABLE`), `sma_50`, `sma_200`, `macd_line`, `macd_signal`, `macd_hist`, `rsi_14`, `adx_14`, `plus_di_14`, `minus_di_14`, `return_3m_pct`, `return_6m_pct`, `return_12m_pct`, and itemized `breakdown_json`.
