export interface UserSummary {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_synthetic: boolean;
  roles: string[];
  client_id: string | null;
  created_at: string;
}

export interface ClientItem {
  id: string;
  client_code: string;
  user_id: string | null;
  full_name: string;
  client_type: string;
  synthetic_pan: string;
  city: string;
  onboarding_status: string;
  is_accredited_investor: boolean;
  is_synthetic: boolean;
  created_at: string;
  updated_at: string;
}

export interface KycCase {
  id: string;
  client_id: string;
  status: string;
  pan_verified: boolean;
  kra_checked: boolean;
  aml_screened: boolean;
  bank_verified: boolean;
  demat_verified: boolean;
  reviewer_notes: string;
  reviewed_at: string | null;
  created_at: string;
  documents: { id: string; doc_type: string; synthetic_ref: string; status: string; uploaded_at: string }[];
}

export interface RiskProfile {
  id: string;
  client_id: string;
  score: number;
  risk_category: string;
  horizon_years: number;
  investment_objective: string;
  liquidity_need: string;
  goals_json?: string;
  monthly_income_inr?: string;
  monthly_expense_inr?: string;
  existing_assets_inr?: string;
  liabilities_inr?: string;
  emergency_fund_months?: number;
  loss_tolerance_pct?: string;
  experience_years?: number;
  risk_capacity_score?: number;
  risk_appetite_score?: number;
  expected_return_range?: string;
  max_equity_pct?: string;
  max_tactical_etf_pct?: string;
  guardrail_notes?: string;
  questionnaire_json?: string;
  assessed_at: string;
}

export interface MandateVersion {
  id: string;
  mandate_id: string;
  version_no: number;
  approval_mode: string;
  min_investment_inr: string;
  max_single_instrument_pct: string;
  max_associate_amc_pct: string;
  allowed_channels: string;
  allow_sif: boolean;
  status: string;
  accepted_by_investor_at: string | null;
  created_at: string;
}

export interface ClientDetail extends ClientItem {
  email: string | null;
  phone_masked: string | null;
  address_line: string | null;
  latest_kyc: KycCase | null;
  latest_risk_profile: RiskProfile | null;
  active_mandate: MandateVersion | null;
  agreements_accepted_count: number;
  agreements_required_count: number;
}

export interface AgreementVersion {
  id: string;
  agreement_id: string;
  code: string;
  title: string;
  category: string;
  version_no: number;
  content_markdown: string;
  content_hash: string;
  effective_from: string;
  accepted: boolean;
  accepted_at: string | null;
}

export interface InstrumentItem {
  id: string;
  code: string;
  name: string;
  instrument_type: string;
  product_category: string;
  amc_name: string;
  plan_type: string;
  is_direct_plan: boolean;
  is_associate_amc: boolean;
  is_sif: boolean;
  execution_channel: string;
  risk_label: string;
  min_order_inr: string;
  lot_size: number;
  expense_ratio_pct: string;
  is_active: boolean;
  is_synthetic: boolean;
  latest_price_inr: string | null;
  latest_priced_at: string | null;
  etf_selection_status?: string | null;
  etf_is_excluded?: boolean | null;
  etf_rationale?: string | null;
}

export interface PortfolioItem {
  id: string;
  portfolio_code: string;
  client_id: string;
  client_name: string;
  mandate_version_id: string;
  name: string;
  currency: string;
  initial_investment_inr: string;
  high_water_mark_inr?: string;
  last_value_inr?: string;
  current_drawdown_pct?: string;
  volatility_30d_pct?: string;
  benchmark_tracking_error_pct?: string;
  last_monitored_at?: string | null;
  status: string;
  created_at: string;
  allocations: {
    id: string;
    instrument_id: string;
    instrument_code: string;
    instrument_name: string;
    execution_channel: string;
    target_pct: string;
  }[];
}

export interface HoldingItem {
  id: string;
  portfolio_id: string;
  instrument_id: string;
  instrument_code: string;
  instrument_name: string;
  execution_channel: string;
  units: string;
  avg_cost_inr: string;
  invested_cost_inr: string;
  current_price_inr: string;
  current_value_inr: string;
  unrealized_pnl_inr: string;
  absolute_return_pct: string;
  updated_at: string;
}

export interface CashLedgerItem {
  id: string;
  portfolio_id: string;
  entry_type: string;
  amount_inr: string;
  balance_after_inr: string;
  reference_type: string;
  reference_id: string;
  description: string;
  created_at: string;
}

export interface ClientInstructionItem {
  id: string;
  client_id: string;
  portfolio_id: string;
  proposal_version_id: string;
  mandate_version_id: string;
  investor_user_id: string;
  status: string;
  confirmation_text: string;
  confirmation_version: string;
  snapshot_hash: string;
  rejection_reason: string;
  expires_at: string;
  decided_at: string;
  revoked_at: string | null;
  has_orders: boolean;
}

export interface ProposalLineItem {
  id: string;
  instrument_id: string;
  instrument_code: string;
  instrument_name: string;
  action: string;
  target_allocation_pct: string;
  amount_inr: string;
  estimated_units: string;
  assumed_price_inr: string;
  price_timestamp: string;
  execution_channel: string;
  currency: string;
}

export interface ProposalVersionItem {
  id: string;
  proposal_id: string;
  version_no: number;
  mandate_version_id: string;
  status: string;
  is_rebalance: boolean;
  rationale: string;
  risk_disclosure_snapshot: string;
  fee_impact_snapshot: string;
  total_proposed_amount_inr: string;
  snapshot_hash: string;
  proposed_by_user_id: string;
  submitted_at: string | null;
  created_at: string;
  lines: ProposalLineItem[];
  instruction: ClientInstructionItem | null;
}

export interface ProposalItem {
  id: string;
  proposal_code: string;
  portfolio_id: string;
  portfolio_name: string;
  client_id: string;
  client_name: string;
  title: string;
  current_version_no: number;
  created_at: string;
  latest_version: ProposalVersionItem | null;
  versions: ProposalVersionItem[];
}

export interface OrderItem {
  id: string;
  order_code: string;
  client_id: string;
  portfolio_id: string;
  client_instruction_id: string;
  proposal_line_id: string;
  instrument_id: string;
  instrument_code: string;
  instrument_name: string;
  action: string;
  execution_channel: string;
  status: string;
  ordered_amount_inr: string;
  ordered_units: string;
  filled_amount_inr: string;
  filled_units: string;
  mock_external_ref: string;
  created_at: string;
  updated_at: string;
  events: { id: string; previous_status: string; new_status: string; message: string; created_at: string }[];
  executions: {
    id: string;
    external_ref: string;
    execution_channel: string;
    status: string;
    fill_price_inr: string;
    filled_units: string;
    fill_amount_inr: string;
    notes: string;
    executed_at: string;
  }[];
}

export interface FeeScheduleItem {
  id: string;
  code: string;
  name: string;
  fixed_annual_rate_pct: string;
  performance_fee_pct: string;
  upfront_fee_pct: string;
  exit_load_pct: string;
  is_active: boolean;
  notes: string;
}

export interface FeeCalculationItem {
  id: string;
  client_id: string;
  portfolio_id: string;
  fee_schedule_id: string;
  aum_basis_inr: string;
  rate_pct: string;
  period_days: number;
  formula_text: string;
  fee_amount_inr: string;
  calculated_at: string;
}

export interface ComplianceRuleItem {
  code: string;
  name: string;
  threshold_value: string;
  source_citation: string;
  is_enabled: boolean;
  updated_at: string;
}

export interface ComplianceAlertItem {
  id: string;
  rule_code: string;
  client_id: string | null;
  portfolio_id: string | null;
  severity: string;
  status: string;
  message: string;
  resolution_notes: string;
  created_at: string;
  resolved_at: string | null;
}

export interface GrievanceItem {
  id: string;
  grievance_code: string;
  client_id: string;
  category: string;
  subject: string;
  description: string;
  status: string;
  sla_due_at: string;
  created_at: string;
  closed_at: string | null;
  events: { id: string; status_after: string; note: string; created_at: string }[];
}

export interface StatementItem {
  id: string;
  report_code: string;
  client_id: string;
  portfolio_id: string;
  period_label: string;
  summary_json: string;
  generated_at: string;
}

export interface AuditEventItem {
  id: string;
  actor_user_id: string | null;
  actor_role: string;
  action: string;
  entity_type: string;
  entity_id: string;
  previous_state: string;
  new_state: string;
  correlation_id: string;
  created_at: string;
}


export interface EtfEvaluationItem {
  instrument_id: string;
  code: string;
  name: string;
  instrument_type: string;
  amc_name: string;
  isin: string;
  ticker: string;
  asset_class: string;
  primary_index: string;
  provider: string;
  replication_method: string;
  expense_ratio_pct: string;
  aum_cr: string;
  avg_daily_volume_cr: string;
  bid_ask_spread_pct: string;
  tracking_error_pct: string;
  tracking_diff_pct: string;
  last_price_inr: string;
  inav_inr: string;
  premium_discount_pct: string;
  top10_concentration_pct: string;
  sector_weights: Record<string, number>;
  counterparty_risk_flag: boolean;
  zero_volume_flag: boolean;
  is_tactical_momentum: boolean;
  cost_score: string;
  liquidity_score: string;
  composite_rank_score: string;
  is_excluded: boolean;
  selection_status: string;
  flags: string[];
  excluded_reasons: string[];
  rationale_summary: string;
  evaluated_at: string;
}

export interface RiskProfileAssessment {
  id: string;
  client_id: string;
  score: number;
  risk_category: string;
  horizon_years: number;
  investment_objective: string;
  liquidity_need: string;
  goals: string[];
  monthly_income_inr: string;
  monthly_expense_inr: string;
  existing_assets_inr: string;
  liabilities_inr: string;
  emergency_fund_months: number;
  loss_tolerance_pct: string;
  experience_years: number;
  risk_capacity_score: number;
  risk_appetite_score: number;
  expected_return_range: string;
  max_equity_pct: string;
  max_tactical_etf_pct: string;
  guardrail_notes: string;
  warnings: string[];
  assessed_at: string;
}

export interface PortfolioAlertItem {
  id: string;
  portfolio_id: string;
  portfolio_code: string;
  client_id: string;
  client_name: string;
  alert_type: string;
  severity: string;
  metric_value: string;
  threshold_value: string;
  status: string;
  message: string;
  resolution_notes: string;
  resolved_by_user_id: string | null;
  created_at: string;
  resolved_at: string | null;
}

export interface PortfolioReviewItem {
  id: string;
  portfolio_id: string;
  client_id: string;
  review_cadence: string;
  period_label: string;
  portfolio_return_pct: string;
  drawdown_pct: string;
  summary_notes: string;
  reviewer_user_id: string;
  created_at: string;
}

export interface PortfolioMonitoringSummary {
  portfolio_id: string;
  portfolio_code: string;
  client_id: string;
  client_name: string;
  high_water_mark_inr: string;
  last_value_inr: string;
  current_drawdown_pct: string;
  volatility_30d_pct: string;
  benchmark_tracking_error_pct: string;
  review_threshold_pct: string;
  high_risk_threshold_pct: string;
  open_alerts_count: number;
  last_monitored_at: string | null;
  alerts: PortfolioAlertItem[];
  reviews: PortfolioReviewItem[];
}

export interface MomentumScoreComponent {
  indicator: string;
  value: string;
  points: number;
  note: string;
}

export interface MomentumSignalItem {
  id: string | null;
  instrument_id: string;
  instrument_code: string;
  instrument_name: string;
  portfolio_id: string | null;
  as_of_date: string | null;
  score: number;
  signal: string;
  state_label: string;
  price_inr: string | null;
  sma_50: string | null;
  sma_200: string | null;
  macd_line: string | null;
  macd_signal: string | null;
  macd_hist: string | null;
  rsi_14: string | null;
  adx_14: string | null;
  plus_di_14: string | null;
  minus_di_14: string | null;
  return_3m_pct: string | null;
  return_6m_pct: string | null;
  return_12m_pct: string | null;
  threshold_score: number;
  breakdown: MomentumScoreComponent[];
  rationale: string;
  computed_at: string;
}

export interface PortfolioMomentumResponse {
  portfolio_id: string;
  portfolio_code: string;
  threshold_score: number;
  items: MomentumSignalItem[];
}
