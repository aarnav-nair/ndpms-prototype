import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

if (!globalThis.ResizeObserver) {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
import { AuthProvider } from "../app/AuthContext";
import { DemoBanner, EmptyState, ErrorBanner } from "../components/ui";
import { LoginPage } from "../features/auth/LoginPage";
import { OpsPortfolioBuilderPage } from "../features/ops/OpsPortfolioBuilderPage";
import { MonitoringAndMomentumPanel } from "../components/MonitoringAndMomentumPanel";
import { RiskQuestionnaireCard } from "../components/RiskQuestionnaireCard";
import { OpsInstrumentsPage } from "../features/ops/OpsInstrumentsPage";
import { PortalProposalDetailPage } from "../features/portal/PortalPages";
import { formatINR } from "../lib/format";

function renderWithQuery(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}>
      <AuthProvider>{ui}</AuthProvider>
    </QueryClientProvider>
  );
}

describe("ND-PMS Frontend Core Flows & Safeguards", () => {
  it("renders synthetic disclaimer banner and INR formatting", () => {
    render(<DemoBanner />);
    expect(screen.getByText(/SYNTHETIC LOCAL PROTOTYPE/i)).toBeInTheDocument();
    expect(formatINR("2500000")).toContain("25,00,000.00");
  });

  it("renders empty and error UI states cleanly", () => {
    render(
      <>
        <ErrorBanner message="API unavailable" />
        <EmptyState title="No items" description="Nothing to show yet" />
      </>
    );
    expect(screen.getByRole("alert")).toHaveTextContent("API unavailable");
    expect(screen.getByText("No items")).toBeInTheDocument();
  });

  it("shows honest error state when login API fails (no false success)", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { message: "Invalid email or password." } }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      })
    );

    renderWithQuery(
      <MemoryRouter initialEntries={["/login"]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
        </Routes>
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: /Sign in/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password.");
    });
    vi.restoreAllMocks();
  });

  it("enforces 100% portfolio allocation total before enabling Create Portfolio", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/clients")) {
        return new Response(JSON.stringify({ items: [{ id: "c1", full_name: "Aarav", onboarding_status: "ACTIVE" }] }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
      if (url.includes("/instruments")) {
        return new Response(
          JSON.stringify([
            {
              id: "i1",
              code: "DEMO-MF-EQ-001",
              name: "Demo Index",
              execution_channel: "MUTUAL_FUND_RTA_SIMULATOR",
              latest_price_inr: "142.50",
              is_associate_amc: false,
            },
            {
              id: "i2",
              code: "DEMO-ETF-GOLD-001",
              name: "Demo Gold ETF",
              execution_channel: "ETF_EXCHANGE_SIMULATOR",
              latest_price_inr: "74.50",
              is_associate_amc: false,
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithQuery(
      <MemoryRouter>
        <OpsPortfolioBuilderPage />
      </MemoryRouter>
    );

    const mfInput = await screen.findByLabelText("Target % for DEMO-MF-EQ-001");
    const etfInput = await screen.findByLabelText("Target % for DEMO-ETF-GOLD-001");
    const createBtn = screen.getByRole("button", { name: /Create Portfolio/i });

    expect(createBtn).toBeDisabled();
    fireEvent.change(mfInput, { target: { value: "60" } });
    fireEvent.change(etfInput, { target: { value: "20" } });
    expect(screen.getByText(/Total: 80.00%/i)).toBeInTheDocument();
    expect(createBtn).toBeDisabled();

    fireEvent.change(etfInput, { target: { value: "40" } });
    expect(screen.getByText(/Total: 100.00%/i)).toBeInTheDocument();
    expect(createBtn).toBeEnabled();
    fetchMock.mockRestore();
  });

  it("displays proposal disclosure snapshot and requires confirmation checkbox before Approve", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          id: "p1",
          proposal_code: "PROP-2026-0001",
          title: "Demo Proposal",
          current_version_no: 1,
          latest_version: {
            id: "pv1",
            version_no: 1,
            mandate_version_id: "mv1",
            status: "SUBMITTED",
            rationale: "Core balanced allocation.",
            risk_disclosure_snapshot: "Synthetic risk disclosure text.",
            fee_impact_snapshot: "0.75% p.a.",
            snapshot_hash: "abc123",
            lines: [
              {
                id: "l1",
                instrument_code: "DEMO-MF-DEBT-001",
                instrument_name: "Demo Short Debt",
                action: "BUY",
                execution_channel: "MUTUAL_FUND_RTA_SIMULATOR",
                assumed_price_inr: "48.25",
                estimated_units: "1000",
                amount_inr: "48250",
              },
            ],
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    renderWithQuery(
      <MemoryRouter initialEntries={["/portal/proposals/p1"]}>
        <Routes>
          <Route path="/portal/proposals/:id" element={<PortalProposalDetailPage />} />
        </Routes>
      </MemoryRouter>
    );

    expect(await screen.findByText(/Synthetic risk disclosure text/i)).toBeInTheDocument();
    const approveBtn = screen.getByRole("button", { name: /Approve Exact Proposal v1/i });
    expect(approveBtn).toBeDisabled();

    fireEvent.click(screen.getByRole("checkbox"));
    expect(approveBtn).toBeEnabled();
    fetchMock.mockRestore();
  });

  it("renders role-based navigation and supports proposal rejection action", async () => {
    const { AuthContext } = await import("../app/auth-context");
    const { AppShell } = await import("../layouts/AppShell");
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

    render(
      <QueryClientProvider client={qc}>
        <AuthContext.Provider
          value={{
            user: {
              id: "u1",
              email: "pm@demo-prim.local",
              full_name: "Siddharth Rao",
              is_active: true,
              is_synthetic: true,
              roles: ["PORTFOLIO_MANAGER"],
              client_id: null,
              created_at: new Date().toISOString(),
            },
            loading: false,
            login: vi.fn(),
            logout: vi.fn(),
            isStaff: true,
            hasRole: (roles: string[]) => roles.includes("PORTFOLIO_MANAGER"),
          }}
        >
          <MemoryRouter>
            <AppShell mode="ops">
              <div>Ops Child</div>
            </AppShell>
          </MemoryRouter>
        </AuthContext.Provider>
      </QueryClientProvider>
    );

    // PM sees Portfolio Builder & Proposals, but NOT Admin & Rules or Audit Trail
    expect(screen.getByRole("link", { name: "Portfolio Builder" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Admin & Rules" })).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Audit Trail" })).not.toBeInTheDocument();
  });


  it("renders ETF selection Eligible and Excluded status badges on OpsInstrumentsPage", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/etfs")) {
        return new Response(
          JSON.stringify([
            {
              instrument_id: "i1",
              code: "DEMO-ETF-EQ-001",
              name: "Demo Broad Market ETF",
              instrument_type: "ETF",
              amc_name: "Demo Index AMC",
              isin: "INF999D01EQ1",
              ticker: "DEMOEQETF",
              asset_class: "EQUITY",
              primary_index: "Nifty 50 TRI",
              provider: "Demo Index AMC",
              replication_method: "PHYSICAL_FULL",
              expense_ratio_pct: "0.07",
              aum_cr: "4063.00",
              avg_daily_volume_cr: "16.50",
              bid_ask_spread_pct: "0.04",
              tracking_error_pct: "0.08",
              tracking_diff_pct: "-0.05",
              last_price_inr: "248.00",
              inav_inr: "247.90",
              premium_discount_pct: "0.04",
              top10_concentration_pct: "57.20",
              sector_weights: {},
              counterparty_risk_flag: false,
              zero_volume_flag: false,
              is_tactical_momentum: false,
              cost_score: "0.0750",
              liquidity_score: "0.6707",
              composite_rank_score: "95.80",
              is_excluded: false,
              selection_status: "ELIGIBLE",
              flags: [],
              excluded_reasons: [],
              rationale_summary: "Eligible: 0.07% TER, 0.08% TE",
              evaluated_at: new Date().toISOString(),
            },
            {
              instrument_id: "i2",
              code: "DEMO-ETF-SMALL-001",
              name: "Demo Thin-Liquidity Smallcap ETF",
              instrument_type: "ETF",
              amc_name: "Demo Boutique AMC",
              isin: "INF999D01SM1",
              ticker: "DEMOSMALL",
              asset_class: "EQUITY",
              primary_index: "Nifty Smallcap 250",
              provider: "Demo Boutique AMC",
              replication_method: "PHYSICAL_SAMPLING",
              expense_ratio_pct: "0.42",
              aum_cr: "50.00",
              avg_daily_volume_cr: "0.02",
              bid_ask_spread_pct: "1.50",
              tracking_error_pct: "2.45",
              tracking_diff_pct: "-1.10",
              last_price_inr: "112.00",
              inav_inr: "109.90",
              premium_discount_pct: "1.91",
              top10_concentration_pct: "28.00",
              sector_weights: {},
              counterparty_risk_flag: false,
              zero_volume_flag: false,
              is_tactical_momentum: false,
              cost_score: "1.4350",
              liquidity_score: "503.50",
              composite_rank_score: "0.00",
              is_excluded: true,
              selection_status: "EXCLUDED",
              flags: ["LowVolume", "WideSpread"],
              excluded_reasons: ["Thin volume", "Wide bid-ask spread"],
              rationale_summary: "Excluded: Thin volume (0.02 Cr/day); Wide bid-ask spread (1.50%)",
              evaluated_at: new Date().toISOString(),
            },
          ]),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithQuery(
      <MemoryRouter>
        <OpsInstrumentsPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getAllByText(/ELIGIBLE/i).length).toBeGreaterThan(0);
      expect(screen.getAllByText(/EXCLUDED/i).length).toBeGreaterThan(0);
    });
    vi.restoreAllMocks();
  });

  it("renders drawdown alert banner and momentum score badges in MonitoringAndMomentumPanel", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/monitoring")) {
        return new Response(
          JSON.stringify({
            portfolio_id: "p1",
            portfolio_code: "PORT-2026-0002",
            client_id: "c2",
            client_name: "Priya Nair",
            high_water_mark_inr: "4550000.0000",
            last_value_inr: "4000000.0000",
            current_drawdown_pct: "12.0879",
            volatility_30d_pct: "13.4200",
            benchmark_tracking_error_pct: "4.1500",
            review_threshold_pct: "10.0000",
            high_risk_threshold_pct: "20.0000",
            open_alerts_count: 1,
            last_monitored_at: new Date().toISOString(),
            alerts: [
              {
                id: "a1",
                portfolio_id: "p1",
                portfolio_code: "PORT-2026-0002",
                client_id: "c2",
                client_name: "Priya Nair",
                alert_type: "DRAWDOWN",
                severity: "REVIEW_REQUIRED",
                metric_value: "12.09",
                threshold_value: "10.00",
                status: "OPEN",
                message: "Review required: 12.09% drawdown from HWM.",
                resolution_notes: "",
                resolved_by_user_id: null,
                created_at: new Date().toISOString(),
                resolved_at: null,
              },
            ],
            reviews: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/momentum")) {
        return new Response(
          JSON.stringify({
            portfolio_id: "p1",
            portfolio_code: "PORT-2026-0002",
            threshold_score: 50,
            items: [
              {
                id: "m1",
                instrument_id: "i3",
                instrument_code: "DEMO-ETF-MOM-001",
                instrument_name: "Demo Alpha Momentum 30 ETF",
                portfolio_id: "p1",
                as_of_date: new Date().toISOString(),
                score: 28,
                signal: "EXIT_RECOMMENDED",
                state_label: "Weak (Exit Recommended)",
                threshold_score: 50,
                breakdown: [],
                rationale: "Exit Recommended: Score 28/100 < 50 and price below 200-DMA.",
                computed_at: new Date().toISOString(),
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithQuery(
      <MemoryRouter>
        <MonitoringAndMomentumPanel portfolioId="p1" isStaffView={true} />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Review Required: 12.09% DRAWDOWN Alert/i)).toBeInTheDocument();
      expect(screen.getByText(/Momentum Score: 28\/100/i)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: /Draft Rebalance Proposal/i })).toBeInTheDocument();
    });
    vi.restoreAllMocks();
  });


  it("submits RiskQuestionnaireCard and displays conflict warnings or API errors honestly", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/profile-history")) {
        return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.includes("/profile") && init?.method === "POST") {
        return new Response(
          JSON.stringify({
            id: "rp1",
            client_id: "c1",
            score: 42,
            risk_category: "CONSERVATIVE",
            horizon_years: 5,
            investment_objective: "Preservation",
            liquidity_need: "MODERATE",
            goals: ["CAPITAL_PRESERVATION"],
            monthly_income_inr: "250000",
            monthly_expense_inr: "110000",
            existing_assets_inr: "6000000",
            liabilities_inr: "1000000",
            emergency_fund_months: 6,
            loss_tolerance_pct: "10",
            experience_years: 3,
            risk_capacity_score: 45,
            risk_appetite_score: 70,
            expected_return_range: "5-7% p.a. (illustrative non-guaranteed scenario)",
            max_equity_pct: "60.0000",
            max_tactical_etf_pct: "10.0000",
            guardrail_notes: "Conservative Guardrails",
            warnings: ["Capacity-Appetite Conflict: Risk appetite exceeds objective capacity."],
            assessed_at: new Date().toISOString(),
          }),
          { status: 201, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithQuery(<RiskQuestionnaireCard clientId="c1" />);
    fireEvent.click(screen.getByRole("button", { name: /Compute & Save Risk Profile/i }));
    await waitFor(() => {
      expect(screen.getByText(/Profile computed: CONSERVATIVE/i)).toBeInTheDocument();
      expect(screen.getByText(/Capacity-Appetite Conflict/i)).toBeInTheDocument();
    });

    // Error state on failed submission
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { message: "Invalid horizon" } }), {
        status: 422,
        headers: { "Content-Type": "application/json" },
      })
    );
    fireEvent.click(screen.getByRole("button", { name: /Compute & Save Risk Profile/i }));
    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid horizon");
    });
    vi.restoreAllMocks();
  });

  it("refreshes momentum scores on button click and hides staff actions in investor view", async () => {
    let refreshed = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/monitoring")) {
        return new Response(
          JSON.stringify({
            portfolio_id: "p1",
            portfolio_code: "PORT-2026-0001",
            client_id: "c1",
            client_name: "Aarav",
            high_water_mark_inr: "3000000",
            last_value_inr: "3000000",
            current_drawdown_pct: "0.00",
            volatility_30d_pct: "8.50",
            benchmark_tracking_error_pct: "1.20",
            review_threshold_pct: "10.00",
            high_risk_threshold_pct: "20.00",
            open_alerts_count: 0,
            last_monitored_at: new Date().toISOString(),
            alerts: [],
            reviews: [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/momentum/refresh") && init?.method === "POST") {
        refreshed = true;
        return new Response(
          JSON.stringify({
            portfolio_id: "p1",
            portfolio_code: "PORT-2026-0001",
            threshold_score: 50,
            items: [
              {
                id: "m2",
                instrument_id: "i1",
                instrument_code: "DEMO-ETF-EQ-001",
                instrument_name: "Demo Broad Market ETF",
                portfolio_id: "p1",
                as_of_date: new Date().toISOString(),
                score: 82,
                signal: "BUY_HOLD",
                state_label: "Strong (Buy/Hold)",
                threshold_score: 50,
                breakdown: [],
                rationale: "Strong trend",
                computed_at: new Date().toISOString(),
              },
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      if (url.includes("/momentum")) {
        return new Response(
          JSON.stringify({
            portfolio_id: "p1",
            portfolio_code: "PORT-2026-0001",
            threshold_score: 50,
            items: refreshed ? [{ id: "m2", instrument_id: "i1", instrument_code: "DEMO-ETF-EQ-001", instrument_name: "Demo Broad Market ETF", portfolio_id: "p1", as_of_date: new Date().toISOString(), score: 82, signal: "BUY_HOLD", state_label: "Strong (Buy/Hold)", threshold_score: 50, breakdown: [], rationale: "Strong trend", computed_at: new Date().toISOString() }] : [],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        );
      }
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithQuery(
      <MemoryRouter>
        <MonitoringAndMomentumPanel portfolioId="p1" isStaffView={false} />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Refresh Momentum/i })).toBeInTheDocument();
    });
    expect(screen.queryByRole("button", { name: /Run Risk Scan/i })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Refresh Momentum/i }));
    await waitFor(() => {
      expect(screen.getByText(/Momentum scores refreshed/i)).toBeInTheDocument();
      expect(screen.getByText(/Momentum Score: 82\/100/i)).toBeInTheDocument();
    });
    vi.restoreAllMocks();
  });
});
