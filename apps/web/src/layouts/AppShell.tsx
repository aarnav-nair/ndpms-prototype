import { useState, type ReactNode } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Briefcase,
  CheckCircle2,
  ClipboardList,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  Landmark,
  Layers,
  LogOut,
  Menu,
  MessageSquareWarning,
  Settings,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import { useAuth } from "../app/auth-context";
import { DemoBanner } from "../components/ui";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  roles?: string[];
}

const OPS_NAV: NavItem[] = [
  { to: "/ops/dashboard", label: "Overview", icon: <BarChart3 className="h-4 w-4" /> },
  { to: "/ops/clients", label: "Clients", icon: <Users className="h-4 w-4" /> },
  { to: "/ops/onboarding", label: "Onboarding / KYC", icon: <ClipboardList className="h-4 w-4" /> },
  { to: "/ops/instruments", label: "Instruments", icon: <Layers className="h-4 w-4" /> },
  { to: "/ops/portfolios/new", label: "Portfolio Builder", icon: <Briefcase className="h-4 w-4" /> },
  { to: "/ops/proposals", label: "Proposals", icon: <FileText className="h-4 w-4" /> },
  { to: "/ops/approvals", label: "Approval Queue", icon: <CheckCircle2 className="h-4 w-4" /> },
  { to: "/ops/orders", label: "Orders & Simulator", icon: <Activity className="h-4 w-4" /> },
  { to: "/ops/fees", label: "Fees & Ledger", icon: <Landmark className="h-4 w-4" /> },
  { to: "/ops/compliance", label: "Compliance Alerts", icon: <AlertTriangle className="h-4 w-4" /> },
  { to: "/ops/grievances", label: "Grievances", icon: <MessageSquareWarning className="h-4 w-4" /> },
  { to: "/ops/reports", label: "Statements", icon: <FileSpreadsheet className="h-4 w-4" /> },
  { to: "/ops/audit", label: "Audit Trail", icon: <ShieldCheck className="h-4 w-4" />, roles: ["ADMIN", "COMPLIANCE", "OPERATIONS"] },
  { to: "/ops/settings", label: "Admin & Rules", icon: <Settings className="h-4 w-4" />, roles: ["ADMIN", "COMPLIANCE"] },
];

const PORTAL_NAV: NavItem[] = [
  { to: "/portal/dashboard", label: "Overview", icon: <BarChart3 className="h-4 w-4" /> },
  { to: "/portal/onboarding", label: "Profile & KYC", icon: <ClipboardList className="h-4 w-4" /> },
  { to: "/portal/agreements", label: "Agreements & Mandate", icon: <FileCheck2 className="h-4 w-4" /> },
  { to: "/portal/portfolio", label: "Portfolio & Targets", icon: <Briefcase className="h-4 w-4" /> },
  { to: "/portal/approvals", label: "Proposal Approvals", icon: <CheckCircle2 className="h-4 w-4" /> },
  { to: "/portal/transactions", label: "Transactions & Orders", icon: <Activity className="h-4 w-4" /> },
  { to: "/portal/holdings", label: "Holdings & Performance", icon: <Layers className="h-4 w-4" /> },
  { to: "/portal/statements", label: "Statements", icon: <FileSpreadsheet className="h-4 w-4" /> },
  { to: "/portal/grievances", label: "Grievances", icon: <MessageSquareWarning className="h-4 w-4" /> },
];

export function AppShell({ mode, children }: { mode: "ops" | "portal"; children: ReactNode }) {
  const { user, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = (mode === "ops" ? OPS_NAV : PORTAL_NAV).filter(
    (item) => !item.roles || hasRole(item.roles)
  );

  const renderNav = (onSelect?: () => void) => (
    <nav aria-label="Primary navigation" className="space-y-1 px-3 py-4">
      {navItems.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          onClick={onSelect}
          className={({ isActive }) =>
            `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              isActive
                ? "bg-[var(--accent-soft)] text-[var(--accent-primary)]"
                : "text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--ink-primary)]"
            }`
          }
        >
          {item.icon}
          <span>{item.label}</span>
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)]">
      <DemoBanner />

      <div className="flex flex-1">
        {/* Desktop Sidebar */}
        <aside className="hidden lg:flex lg:w-64 lg:flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="border-b border-[var(--border-subtle)] px-5 py-4">
            <div className="text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
              PRIM ND-PMS Demo
            </div>
            <div className="mt-0.5 text-sm font-bold text-[var(--ink-primary)]">
              {mode === "ops" ? "Operations Console" : "Investor Portal"}
            </div>
          </div>
          <div className="flex-1 overflow-y-auto">{renderNav()}</div>
          <div className="border-t border-[var(--border-subtle)] p-4 text-xs">
            <div className="font-semibold text-[var(--ink-primary)] truncate">{user?.full_name}</div>
            <div className="mt-0.5 text-[var(--ink-muted)]">{user?.roles.join(", ")}</div>
            <button
              type="button"
              onClick={() => {
                logout();
                navigate("/login");
              }}
              className="mt-3 flex w-full items-center justify-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-subtle)]"
            >
              <LogOut className="h-3.5 w-3.5" />
              Sign out
            </button>
          </div>
        </aside>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="fixed inset-0 z-50 flex lg:hidden">
            <div className="fixed inset-0 bg-slate-900/40" onClick={() => setMobileOpen(false)} />
            <div className="relative flex w-72 flex-col bg-[var(--bg-surface)] shadow-xl">
              <div className="flex items-center justify-between border-b border-[var(--border-subtle)] px-4 py-3.5">
                <div className="text-sm font-bold text-[var(--ink-primary)]">
                  {mode === "ops" ? "Operations Console" : "Investor Portal"}
                </div>
                <button
                  type="button"
                  aria-label="Close navigation"
                  onClick={() => setMobileOpen(false)}
                  className="rounded-md p-1 text-[var(--ink-secondary)]"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>
              <div className="flex-1 overflow-y-auto">{renderNav(() => setMobileOpen(false))}</div>
              <div className="border-t border-[var(--border-subtle)] p-4">
                <button
                  type="button"
                  onClick={() => {
                    logout();
                    navigate("/login");
                  }}
                  className="flex w-full items-center justify-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-3 py-2 text-xs font-medium text-[var(--ink-secondary)]"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  Sign out
                </button>
              </div>
            </div>
          </div>
        )}

        {/* Main Content */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="flex items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-3 lg:px-8">
            <div className="flex items-center gap-3">
              <button
                type="button"
                aria-label="Open navigation"
                onClick={() => setMobileOpen(true)}
                className="rounded-lg border border-[var(--border-subtle)] p-1.5 text-[var(--ink-primary)] lg:hidden"
              >
                <Menu className="h-5 w-5" />
              </button>
              <span className="text-xs font-medium text-[var(--ink-muted)]">
                Scope: Direct Mutual Funds, Index Funds & ETFs (SIF disabled)
              </span>
            </div>
            <div className="text-xs text-[var(--ink-secondary)] hidden sm:block">
              Currency: INR · Display TZ: Asia/Kolkata (IST)
            </div>
          </header>

          <main className="flex-1 px-4 py-6 lg:px-8 max-w-7xl w-full mx-auto">{children}</main>
        </div>
      </div>
    </div>
  );
}
