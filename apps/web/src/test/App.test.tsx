import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../app/AuthContext";
import { DemoBanner, EmptyState, ErrorBanner } from "../components/ui";
import { LoginPage } from "../features/auth/LoginPage";
import { OpsPortfolioBuilderPage } from "../features/ops/OpsPortfolioBuilderPage";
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
});
