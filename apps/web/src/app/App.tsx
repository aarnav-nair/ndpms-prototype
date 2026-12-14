import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./AuthContext";
import { useAuth } from "./auth-context";
import { LoadingState } from "../components/ui";
import { LoginPage } from "../features/auth/LoginPage";
import { OpsClientDetailPage } from "../features/ops/OpsClientDetailPage";
import { OpsClientsPage } from "../features/ops/OpsClientsPage";
import { OpsDashboardPage } from "../features/ops/OpsDashboardPage";
import { OpsInstrumentsPage } from "../features/ops/OpsInstrumentsPage";
import { OpsMandatePage } from "../features/ops/OpsMandatePage";
import { OpsOnboardingPage } from "../features/ops/OpsOnboardingPage";
import { OpsApprovalsPage, OpsOrderDetailPage, OpsOrdersPage } from "../features/ops/OpsOrdersAndApprovalsPages";
import {
  OpsAuditPage,
  OpsCompliancePage,
  OpsFeesPage,
  OpsGrievancesPage,
  OpsHoldingsPage,
  OpsReportsPage,
  OpsSettingsPage,
} from "../features/ops/OpsOversightPages";
import { OpsPortfolioBuilderPage } from "../features/ops/OpsPortfolioBuilderPage";
import { OpsProposalDetailPage, OpsProposalsPage } from "../features/ops/OpsProposalsPage";
import {
  PortalAgreementsPage,
  PortalApprovalsPage,
  PortalDashboardPage,
  PortalGrievancesPage,
  PortalHoldingsPage,
  PortalOnboardingPage,
  PortalPortfolioPage,
  PortalProposalDetailPage,
  PortalStatementsPage,
  PortalTransactionsPage,
} from "../features/portal/PortalPages";
import { AppShell } from "../layouts/AppShell";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 10_000 } },
});

function ProtectedRoute({
  allowedMode,
  children,
}: {
  allowedMode: "ops" | "portal";
  children: ReactNode;
}) {
  const { user, loading, isStaff } = useAuth();
  if (loading) return <LoadingState />;
  if (!user) return <Navigate to="/login" replace />;
  if (allowedMode === "ops" && !isStaff) return <Navigate to="/portal/dashboard" replace />;
  if (allowedMode === "portal" && isStaff && !user.roles.includes("INVESTOR")) {
    return <Navigate to="/ops/dashboard" replace />;
  }
  return <AppShell mode={allowedMode}>{children}</AppShell>;
}

function HomeRedirect() {
  const { user, loading, isStaff } = useAuth();
  if (loading) return <LoadingState />;
  if (!user) return <Navigate to="/login" replace />;
  return <Navigate to={isStaff ? "/ops/dashboard" : "/portal/dashboard"} replace />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/" element={<HomeRedirect />} />

      {/* Internal Operations Console */}
      <Route path="/ops/dashboard" element={<ProtectedRoute allowedMode="ops"><OpsDashboardPage /></ProtectedRoute>} />
      <Route path="/ops/clients" element={<ProtectedRoute allowedMode="ops"><OpsClientsPage /></ProtectedRoute>} />
      <Route path="/ops/clients/:id" element={<ProtectedRoute allowedMode="ops"><OpsClientDetailPage /></ProtectedRoute>} />
      <Route path="/ops/clients/:id/mandate" element={<ProtectedRoute allowedMode="ops"><OpsMandatePage /></ProtectedRoute>} />
      <Route path="/ops/onboarding" element={<ProtectedRoute allowedMode="ops"><OpsOnboardingPage /></ProtectedRoute>} />
      <Route path="/ops/instruments" element={<ProtectedRoute allowedMode="ops"><OpsInstrumentsPage /></ProtectedRoute>} />
      <Route path="/ops/portfolios/new" element={<ProtectedRoute allowedMode="ops"><OpsPortfolioBuilderPage /></ProtectedRoute>} />
      <Route path="/ops/portfolios/:id/holdings" element={<ProtectedRoute allowedMode="ops"><OpsHoldingsPage /></ProtectedRoute>} />
      <Route path="/ops/proposals" element={<ProtectedRoute allowedMode="ops"><OpsProposalsPage /></ProtectedRoute>} />
      <Route path="/ops/proposals/:id" element={<ProtectedRoute allowedMode="ops"><OpsProposalDetailPage /></ProtectedRoute>} />
      <Route path="/ops/approvals" element={<ProtectedRoute allowedMode="ops"><OpsApprovalsPage /></ProtectedRoute>} />
      <Route path="/ops/orders" element={<ProtectedRoute allowedMode="ops"><OpsOrdersPage /></ProtectedRoute>} />
      <Route path="/ops/orders/:id" element={<ProtectedRoute allowedMode="ops"><OpsOrderDetailPage /></ProtectedRoute>} />
      <Route path="/ops/fees" element={<ProtectedRoute allowedMode="ops"><OpsFeesPage /></ProtectedRoute>} />
      <Route path="/ops/compliance" element={<ProtectedRoute allowedMode="ops"><OpsCompliancePage /></ProtectedRoute>} />
      <Route path="/ops/grievances" element={<ProtectedRoute allowedMode="ops"><OpsGrievancesPage /></ProtectedRoute>} />
      <Route path="/ops/reports" element={<ProtectedRoute allowedMode="ops"><OpsReportsPage /></ProtectedRoute>} />
      <Route path="/ops/audit" element={<ProtectedRoute allowedMode="ops"><OpsAuditPage /></ProtectedRoute>} />
      <Route path="/ops/settings" element={<ProtectedRoute allowedMode="ops"><OpsSettingsPage /></ProtectedRoute>} />

      {/* Investor Portal */}
      <Route path="/portal/dashboard" element={<ProtectedRoute allowedMode="portal"><PortalDashboardPage /></ProtectedRoute>} />
      <Route path="/portal/onboarding" element={<ProtectedRoute allowedMode="portal"><PortalOnboardingPage /></ProtectedRoute>} />
      <Route path="/portal/agreements" element={<ProtectedRoute allowedMode="portal"><PortalAgreementsPage /></ProtectedRoute>} />
      <Route path="/portal/portfolio" element={<ProtectedRoute allowedMode="portal"><PortalPortfolioPage /></ProtectedRoute>} />
      <Route path="/portal/approvals" element={<ProtectedRoute allowedMode="portal"><PortalApprovalsPage /></ProtectedRoute>} />
      <Route path="/portal/proposals/:id" element={<ProtectedRoute allowedMode="portal"><PortalProposalDetailPage /></ProtectedRoute>} />
      <Route path="/portal/transactions" element={<ProtectedRoute allowedMode="portal"><PortalTransactionsPage /></ProtectedRoute>} />
      <Route path="/portal/holdings" element={<ProtectedRoute allowedMode="portal"><PortalHoldingsPage /></ProtectedRoute>} />
      <Route path="/portal/statements" element={<ProtectedRoute allowedMode="portal"><PortalStatementsPage /></ProtectedRoute>} />
      <Route path="/portal/grievances" element={<ProtectedRoute allowedMode="portal"><PortalGrievancesPage /></ProtectedRoute>} />

      <Route path="*" element={<HomeRedirect />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
