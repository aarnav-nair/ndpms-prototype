import type { ReactNode } from "react";

const TONES: Record<string, string> = {
  ACTIVE: "bg-emerald-50 text-emerald-800 border-emerald-200",
  VERIFIED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  APPROVED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  EXECUTED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  RESOLVED: "bg-emerald-50 text-emerald-800 border-emerald-200",
  CLOSED: "bg-slate-100 text-slate-700 border-slate-200",
  SUBMITTED: "bg-amber-50 text-amber-800 border-amber-200",
  IN_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  KYC_IN_REVIEW: "bg-amber-50 text-amber-800 border-amber-200",
  IN_PROGRESS: "bg-amber-50 text-amber-800 border-amber-200",
  PARTIALLY_EXECUTED: "bg-amber-50 text-amber-800 border-amber-200",
  WARNING: "bg-amber-50 text-amber-800 border-amber-200",
  OPEN: "bg-amber-50 text-amber-800 border-amber-200",
  CREATED: "bg-sky-50 text-sky-800 border-sky-200",
  DRAFT: "bg-slate-100 text-slate-700 border-slate-200",
  SUPERSEDED: "bg-slate-100 text-slate-500 border-slate-200",
  REJECTED: "bg-rose-50 text-rose-800 border-rose-200",
  FAILED: "bg-rose-50 text-rose-800 border-rose-200",
  CANCELLED: "bg-rose-50 text-rose-800 border-rose-200",
  REVOKED: "bg-rose-50 text-rose-800 border-rose-200",
  HIGH: "bg-rose-50 text-rose-800 border-rose-200",
};

export function StatusBadge({ status }: { status: string }) {
  const cls = TONES[status] || "bg-slate-100 text-slate-700 border-slate-200";
  return (
    <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${cls}`}>
      {status.replace(/_/g, " ")}
    </span>
  );
}

export function DemoBanner() {
  return (
    <div
      role="status"
      className="border-b border-amber-300 bg-amber-50 px-4 py-2 text-xs text-amber-950 flex flex-wrap items-center justify-between gap-2"
    >
      <div className="font-medium">
        SYNTHETIC LOCAL PROTOTYPE: All clients, DEMO-* Mutual Funds/ETFs, NAVs, KYC, and executions are simulated.
      </div>
      <div className="text-amber-800">
        Not SEBI-registered or approved · Research as of 15 Dec 2026 (2026 Regs effective 1 Apr 2027)
      </div>
    </div>
  );
}

export function StatCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string;
  value: string | number;
  hint?: string;
  accent?: boolean;
}) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-4 shadow-xs">
      <div className="text-xs font-medium uppercase tracking-wide text-[var(--ink-muted)]">{label}</div>
      <div
        className={`mt-1.5 text-2xl font-semibold tabular-nums ${
          accent ? "text-[var(--accent-primary)]" : "text-[var(--ink-primary)]"
        }`}
      >
        {value}
      </div>
      {hint && <div className="mt-1 text-xs text-[var(--ink-secondary)]">{hint}</div>}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-[var(--ink-primary)]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-[var(--ink-secondary)]">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Card({
  title,
  subtitle,
  actions,
  children,
  className = "",
}: {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      className={`rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-xs ${className}`}
    >
      {(title || actions) && (
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-5 py-3.5">
          <div>
            {title && <h2 className="text-sm font-semibold text-[var(--ink-primary)]">{title}</h2>}
            {subtitle && <p className="text-xs text-[var(--ink-muted)]">{subtitle}</p>}
          </div>
          {actions}
        </div>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function LoadingState({ label = "Loading synthetic records..." }: { label?: string }) {
  return (
    <div className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 text-center text-sm text-[var(--ink-secondary)]">
      {label}
    </div>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  return (
    <div
      role="alert"
      className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-900"
    >
      {message}
    </div>
  );
}

export function SuccessBanner({ message }: { message: string }) {
  return (
    <div
      role="status"
      className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
    >
      {message}
    </div>
  );
}

export function EmptyState({ title, description }: { title: string; description: string }) {
  return (
    <div className="rounded-xl border border-dashed border-[var(--border-strong)] bg-[var(--bg-subtle)]/50 p-8 text-center">
      <div className="text-sm font-medium text-[var(--ink-primary)]">{title}</div>
      <div className="mt-1 text-xs text-[var(--ink-secondary)]">{description}</div>
    </div>
  );
}
