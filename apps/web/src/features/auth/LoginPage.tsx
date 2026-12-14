import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { useAuth } from "../../app/auth-context";
import { DemoBanner, ErrorBanner } from "../../components/ui";

const DEMO_ACCOUNTS = [
  { label: "Operations", email: "ops@demo-prim.local", role: "OPERATIONS" },
  { label: "Portfolio Mgr", email: "pm@demo-prim.local", role: "PORTFOLIO_MANAGER" },
  { label: "Compliance", email: "compliance@demo-prim.local", role: "COMPLIANCE" },
  { label: "Admin", email: "admin@demo-prim.local", role: "ADMIN" },
  { label: "Investor (Aarav)", email: "aarav.mehta@demo-investor.local", role: "INVESTOR" },
  { label: "Investor (Priya)", email: "priya.nair@demo-investor.local", role: "INVESTOR" },
];

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("ops@demo-prim.local");
  const [password, setPassword] = useState("DemoUser@2026!");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const u = await login(email.trim(), password);
      if (u.roles.includes("INVESTOR") && u.roles.length === 1) {
        navigate("/portal/dashboard");
      } else {
        navigate("/ops/dashboard");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col bg-[var(--bg-canvas)]">
      <DemoBanner />
      <div className="flex flex-1 items-center justify-center p-4">
        <div className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-sm">
          <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-[var(--accent-primary)]">
            <ShieldAlert className="h-4 w-4" />
            <span>Indian ND-PMS / PRIM Feasibility Prototype</span>
          </div>
          <h1 className="mt-2 text-xl font-bold text-[var(--ink-primary)]">Sign in to Local Demo</h1>
          <p className="mt-1 text-xs text-[var(--ink-secondary)]">
            Synthetic environment only. No real PAN, Aadhaar, KYC, or live orders.
          </p>

          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {error && <ErrorBanner message={error} />}
            <div>
              <label htmlFor="email" className="block text-xs font-medium text-[var(--ink-secondary)]">
                Demo Email
              </label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] bg-white px-3 py-2 text-sm focus:border-[var(--accent-primary)] focus:outline-none"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-xs font-medium text-[var(--ink-secondary)]">
                Demo Password
              </label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] bg-white px-3 py-2 text-sm focus:border-[var(--accent-primary)] focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-sm font-semibold text-white hover:bg-[var(--accent-primary-hover)] disabled:opacity-60"
            >
              {submitting ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-6 border-t border-[var(--border-subtle)] pt-4">
            <div className="text-xs font-medium text-[var(--ink-muted)] mb-2">
              Quick-fill Synthetic Role Accounts (Password: <code>DemoUser@2026!</code>)
            </div>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.email}
                  type="button"
                  onClick={() => {
                    setEmail(acc.email);
                    setPassword("DemoUser@2026!");
                  }}
                  className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)]/60 px-2.5 py-1.5 text-left text-xs hover:border-[var(--accent-primary)]"
                >
                  <div className="font-semibold text-[var(--ink-primary)]">{acc.label}</div>
                  <div className="truncate text-[10px] text-[var(--ink-muted)]">{acc.role}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
