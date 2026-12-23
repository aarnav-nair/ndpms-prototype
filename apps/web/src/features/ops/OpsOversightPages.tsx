import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST, formatUnits } from "../../lib/format";
import { MonitoringAndMomentumPanel } from "../../components/MonitoringAndMomentumPanel";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type {
  AuditEventItem,
  CashLedgerItem,
  ComplianceAlertItem,
  ComplianceRuleItem,
  FeeCalculationItem,
  FeeScheduleItem,
  GrievanceItem,
  HoldingItem,
  PortfolioAlertItem,
  PortfolioItem,
  StatementItem,
  UserSummary,
} from "../../types/api";

export function OpsHoldingsPage() {
  const { id = "" } = useParams();
  const portQ = useQuery({ queryKey: ["portfolio", id], queryFn: () => apiFetch<PortfolioItem>(`/portfolios/${id}`) });
  const holdQ = useQuery({ queryKey: ["holdings", id], queryFn: () => apiFetch<HoldingItem[]>(`/portfolios/${id}/holdings`) });
  const cashQ = useQuery({ queryKey: ["cash-ledger", id], queryFn: () => apiFetch<CashLedgerItem[]>(`/portfolios/${id}/cash-ledger`) });

  if (portQ.isLoading || holdQ.isLoading) return <LoadingState />;
  if (portQ.error) return <ErrorBanner message={(portQ.error as Error).message} />;
  const p = portQ.data!;
  const latestCash = cashQ.data?.[0]?.balance_after_inr || "0";

  return (
    <div>
      <PageHeader
        title={`${p.name} (${p.portfolio_code})`}
        subtitle={`Client: ${p.client_name} · Segregated Cash Balance: ${formatINR(latestCash)} · Synthetic Valuation`}
        actions={
          <Link
            to="/ops/portfolios/new"
            className="rounded-lg border border-[var(--border-strong)] bg-white px-3.5 py-2 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
          >
            Create Rebalance Proposal
          </Link>
        }
      />
      <Card title="Settled Holdings (Updated Only From Executed/Partial Fills)" className="mb-6">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Instrument</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3 text-right">Units</th>
                <th className="py-2 pr-3 text-right">Avg Cost</th>
                <th className="py-2 pr-3 text-right">Synthetic Price</th>
                <th className="py-2 pr-3 text-right">Current Value</th>
                <th className="py-2 text-right">Unrealized P&L</th>
              </tr>
            </thead>
            <tbody>
              {(holdQ.data || []).map((h) => (
                <tr key={h.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3">
                    <span className="font-mono font-semibold">{h.instrument_code}</span> — {h.instrument_name}
                  </td>
                  <td className="py-2.5 pr-3 font-mono text-[11px]">{h.execution_channel}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{formatUnits(h.units)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{formatINR(h.avg_cost_inr)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{formatINR(h.current_price_inr)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums font-semibold">{formatINR(h.current_value_inr)}</td>
                  <td className="py-2.5 text-right tabular-nums">
                    {formatINR(h.unrealized_pnl_inr)} ({h.absolute_return_pct}%)
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <MonitoringAndMomentumPanel portfolioId={id} isStaffView={true} />

      <Card title="Client-Wise Cash Ledger" className="mt-6">
        <div className="space-y-2 text-xs">
          {(cashQ.data || []).map((c) => (
            <div key={c.id} className="flex flex-wrap justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-2">
              <div>
                <span className="font-semibold">{c.entry_type}</span> — {c.description}
                <div className="text-[11px] text-[var(--ink-muted)]">{formatIST(c.created_at)}</div>
              </div>
              <div className="text-right tabular-nums">
                <div className="font-semibold">{formatINR(c.amount_inr)}</div>
                <div className="text-[11px] text-[var(--ink-muted)]">Bal: {formatINR(c.balance_after_inr)}</div>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsFeesPage() {
  const qc = useQueryClient();
  const [periodDays, setPeriodDays] = useState("90");
  const [portId, setPortId] = useState("");
  const [schedId, setSchedId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const schedQ = useQuery({ queryKey: ["fee-schedules"], queryFn: () => apiFetch<FeeScheduleItem[]>("/fees/schedules") });
  const calcQ = useQuery({ queryKey: ["fee-calcs"], queryFn: () => apiFetch<FeeCalculationItem[]>("/fees/calculations") });
  const portsQ = useQuery({ queryKey: ["portfolios"], queryFn: () => apiFetch<PortfolioItem[]>("/portfolios") });

  const calcMut = useMutation({
    mutationFn: () =>
      apiFetch<FeeCalculationItem>("/fees/preview-calculate", {
        method: "POST",
        body: JSON.stringify({
          portfolio_id: portId || portsQ.data?.[0]?.id,
          fee_schedule_id: schedId || schedQ.data?.[0]?.id,
          period_days: Number(periodDays),
          post_to_ledger: true,
        }),
      }),
    onSuccess: (res) => {
      setMsg(`Calculated & posted fee ${formatINR(res.fee_amount_inr)}.`);
      qc.invalidateQueries({ queryKey: ["fee-calcs"] });
    },
  });

  if (schedQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Fee Schedules & Ledger"
        subtitle="0% upfront fees enforced (Reg 15(3)(b)); configurable PRIM fixed cap (1.00% p.a. per PR 59/2026)."
      />
      {msg && <SuccessBanner message={msg} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 mb-6">
        <Card title="Configured Demo Fee Schedules">
          <div className="space-y-3 text-xs">
            {(schedQ.data || []).map((s) => (
              <div key={s.id} className="rounded-lg border border-[var(--border-subtle)] p-3">
                <div className="font-semibold">{s.name} ({s.code})</div>
                <div className="mt-1 tabular-nums text-[var(--ink-secondary)]">
                  Fixed: {s.fixed_annual_rate_pct}% p.a. · Perf: {s.performance_fee_pct}% · Upfront: {s.upfront_fee_pct}% · Exit Load: {s.exit_load_pct}%
                </div>
                <div className="mt-1 text-[11px] text-[var(--ink-muted)]">{s.notes}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Calculate & Accrue Fee">
          <div className="space-y-3 text-xs">
            <select
              value={portId || portsQ.data?.[0]?.id || ""}
              onChange={(e) => setPortId(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
            >
              {(portsQ.data || []).map((p) => (
                <option key={p.id} value={p.id}>{p.portfolio_code} — {p.client_name}</option>
              ))}
            </select>
            <select
              value={schedId || schedQ.data?.[0]?.id || ""}
              onChange={(e) => setSchedId(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
            >
              {(schedQ.data || []).map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
            <input
              type="number"
              value={periodDays}
              onChange={(e) => setPeriodDays(e.target.value)}
              className="w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              aria-label="Fee period days"
            />
            <button
              type="button"
              onClick={() => calcMut.mutate()}
              className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
            >
              Calculate & Post Demo Fee
            </button>
          </div>
        </Card>
      </div>

      <Card title="Fee Calculation History">
        <div className="space-y-2 text-xs">
          {(calcQ.data || []).map((fc) => (
            <div key={fc.id} className="flex flex-wrap justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-2">
              <div>
                <div className="font-medium">{fc.formula_text}</div>
                <div className="text-[11px] text-[var(--ink-muted)]">{formatIST(fc.calculated_at)}</div>
              </div>
              <div className="font-semibold tabular-nums">{formatINR(fc.fee_amount_inr)}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsCompliancePage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const alertsQ = useQuery({ queryKey: ["compliance-alerts"], queryFn: () => apiFetch<ComplianceAlertItem[]>("/compliance/alerts") });
  const portAlertsQ = useQuery({ queryKey: ["portfolio-alerts-all"], queryFn: () => apiFetch<PortfolioAlertItem[]>("/compliance/portfolio-alerts") });
  const rulesQ = useQuery({ queryKey: ["compliance-rules"], queryFn: () => apiFetch<ComplianceRuleItem[]>("/compliance/rules") });
  const scanAllMut = useMutation({
    mutationFn: () => apiFetch("/portfolios/monitor/scan", { method: "POST" }),
    onSuccess: () => {
      setMsg("All active portfolios scanned for drawdown & volatility alerts.");
      qc.invalidateQueries({ queryKey: ["portfolio-alerts-all"] });
    },
  });
  const resolvePortAlertMut = useMutation({
    mutationFn: ({ pid, aid }: { pid: string; aid: string }) =>
      apiFetch(`/portfolios/${pid}/alerts/${aid}/resolve`, {
        method: "PATCH",
        body: JSON.stringify({ resolution_notes: "Resolved by Compliance review in demo." }),
      }),
    onSuccess: () => {
      setMsg("Portfolio monitoring alert resolved.");
      qc.invalidateQueries({ queryKey: ["portfolio-alerts-all"] });
    },
  });

  const resolveMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/compliance/alerts/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "RESOLVED", resolution_notes: "Reviewed by Compliance in demo." }),
      }),
    onSuccess: () => {
      setMsg("Alert marked RESOLVED.");
      qc.invalidateQueries({ queryKey: ["compliance-alerts"] });
    },
  });

  if (alertsQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Compliance Alerts & Prudential Rules"
        subtitle="Alert-based monitoring per Reg 17(1)(j). Configurable thresholds reflect awaited SEBI circulars."
      />
      {msg && <SuccessBanner message={msg} />}

      <Card title="Compliance Exceptions" className="mb-6">
        <div className="space-y-3 text-xs">
          {(alertsQ.data || []).map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3">
              <div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={a.severity} />
                  <StatusBadge status={a.status} />
                  <span className="font-mono font-semibold">{a.rule_code}</span>
                </div>
                <div className="mt-1 text-[var(--ink-primary)]">{a.message}</div>
              </div>
              {a.status === "OPEN" && (
                <button
                  type="button"
                  onClick={() => resolveMut.mutate(a.id)}
                  className="rounded-lg border border-[var(--border-strong)] px-3 py-1.5 font-semibold hover:bg-[var(--bg-subtle)]"
                >
                  Resolve
                </button>
              )}
            </div>
          ))}
        </div>
      </Card>

      <Card
        title="Portfolio Drawdown & Volatility Alerts"
        subtitle="Non-discretionary risk monitoring alerts (zero automated trading)."
        className="mb-6"
        actions={
          <button
            type="button"
            disabled={scanAllMut.isPending}
            onClick={() => scanAllMut.mutate()}
            className="rounded-lg border border-[var(--border-strong)] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
          >
            {scanAllMut.isPending ? "Scanning..." : "Scan All Portfolios"}
          </button>
        }
      >
        <div className="space-y-2.5 text-xs">
          {(portAlertsQ.data || []).map((pa) => (
            <div key={pa.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3">
              <div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={pa.severity} />
                  <StatusBadge status={pa.status} />
                  <span className="font-mono font-semibold">{pa.portfolio_code}</span>
                  <span className="text-[var(--ink-muted)]">{pa.client_name}</span>
                </div>
                <div className="mt-1">{pa.message}</div>
              </div>
              {pa.status === "OPEN" && (
                <button
                  type="button"
                  onClick={() => resolvePortAlertMut.mutate({ pid: pa.portfolio_id, aid: pa.id })}
                  className="rounded-lg border border-[var(--border-strong)] px-3 py-1.5 font-semibold hover:bg-[var(--bg-subtle)]"
                >
                  Resolve Alert
                </button>
              )}
            </div>
          ))}
        </div>
      </Card>

      <Card title="Active Rule Matrix">
        <div className="space-y-2 text-xs">
          {(rulesQ.data || []).map((r) => (
            <div key={r.code} className="flex flex-wrap justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-2">
              <div>
                <div className="font-semibold">{r.name} (<code>{r.code}</code>)</div>
                <div className="text-[11px] text-[var(--ink-muted)]">{r.source_citation}</div>
              </div>
              <div className="font-mono font-semibold">{r.threshold_value}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsGrievancesPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const grvQ = useQuery({ queryKey: ["grievances"], queryFn: () => apiFetch<GrievanceItem[]>("/grievances") });

  const resolveMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch(`/grievances/${id}/events`, {
        method: "POST",
        body: JSON.stringify({ status_after: "RESOLVED", note: "Resolved within 21-calendar-day SLA (Demo)." }),
      }),
    onSuccess: () => {
      setMsg("Grievance resolved.");
      qc.invalidateQueries({ queryKey: ["grievances"] });
    },
  });

  if (grvQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Grievance Redressal Queue"
        subtitle="Tracked against the 21-calendar-day regulatory SLA (Reg 6(3) & Reg 16(14))."
      />
      {msg && <SuccessBanner message={msg} />}
      <Card title="Grievances">
        <div className="space-y-3 text-xs">
          {(grvQ.data || []).map((g) => (
            <div key={g.id} className="rounded-lg border border-[var(--border-subtle)] p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold">{g.grievance_code}</span>
                  <StatusBadge status={g.status} />
                  <span className="text-[var(--ink-muted)]">SLA Due: {formatIST(g.sla_due_at)}</span>
                </div>
                {g.status !== "RESOLVED" && g.status !== "CLOSED" && (
                  <button
                    type="button"
                    onClick={() => resolveMut.mutate(g.id)}
                    className="rounded-lg bg-[var(--accent-primary)] px-3 py-1 font-semibold text-white"
                  >
                    Mark Resolved
                  </button>
                )}
              </div>
              <div className="mt-1.5 font-semibold">{g.subject}</div>
              <div className="mt-0.5 text-[var(--ink-secondary)]">{g.description}</div>
              {g.events.length > 0 && (
                <div className="mt-3 space-y-1.5 border-t border-[var(--border-subtle)] pt-2">
                  {g.events.map((ev) => (
                    <div key={ev.id} className="flex justify-between text-[11px] text-[var(--ink-muted)]">
                      <span>[{ev.status_after}] {ev.note}</span>
                      <span>{formatIST(ev.created_at)}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsReportsPage() {
  const qc = useQueryClient();
  const [portId, setPortId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const stmtsQ = useQuery({ queryKey: ["statements"], queryFn: () => apiFetch<StatementItem[]>("/statements") });
  const portsQ = useQuery({ queryKey: ["portfolios"], queryFn: () => apiFetch<PortfolioItem[]>("/portfolios") });

  const genMut = useMutation({
    mutationFn: () =>
      apiFetch<StatementItem>("/statements/generate", {
        method: "POST",
        body: JSON.stringify({ portfolio_id: portId || portsQ.data?.[0]?.id, period_label: "Q3 FY2026-27 (Demo)" }),
      }),
    onSuccess: (r) => {
      setMsg(`Generated demo statement ${r.report_code}.`);
      qc.invalidateQueries({ queryKey: ["statements"] });
    },
  });

  const downloadReport = async (id: string, code: string) => {
    const text = await apiFetch<string>(`/statements/${id}/download`);
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${code}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (stmtsQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Periodic Client Statements & Reports"
        subtitle="Reg 24(1) portfolio composition, transactions, fees & synthetic disclaimer export."
      />
      {msg && <SuccessBanner message={msg} />}

      <Card title="Generate New Demo Statement" className="mb-6">
        <div className="flex flex-wrap gap-3 items-center">
          <select
            value={portId || portsQ.data?.[0]?.id || ""}
            onChange={(e) => setPortId(e.target.value)}
            className="rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
          >
            {(portsQ.data || []).map((p) => (
              <option key={p.id} value={p.id}>{p.portfolio_code} — {p.client_name}</option>
            ))}
          </select>
          <button
            type="button"
            onClick={() => genMut.mutate()}
            className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
          >
            Generate Statement
          </button>
        </div>
      </Card>

      <Card title="Generated Statements">
        <div className="space-y-2 text-xs">
          {(stmtsQ.data || []).map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-2.5">
              <div>
                <span className="font-mono font-semibold">{s.report_code}</span> · {s.period_label} ·{" "}
                <span className="text-[var(--ink-muted)]">{formatIST(s.generated_at)}</span>
              </div>
              <button
                type="button"
                onClick={() => downloadReport(s.id, s.report_code)}
                className="rounded-lg border border-[var(--border-strong)] px-3 py-1 font-medium hover:bg-[var(--bg-subtle)]"
              >
                Download Statement
              </button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsAuditPage() {
  const [filter, setFilter] = useState("");
  const q = useQuery({
    queryKey: ["audit-events", filter],
    queryFn: () => apiFetch<{ items: AuditEventItem[]; total: number }>(`/audit-events?action=${encodeURIComponent(filter)}`),
  });

  if (q.isLoading) return <LoadingState />;
  if (q.error) return <ErrorBanner message={(q.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Immutable Audit Trail"
        subtitle="Append-only application audit log (zero edit/delete APIs). Production requires WORM storage & NTP sync."
      />
      <Card
        title={`Events (${q.data?.total || 0})`}
        actions={
          <input
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by action..."
            className="rounded-lg border border-[var(--border-strong)] px-3 py-1.5 text-xs"
          />
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Timestamp (IST)</th>
                <th className="py-2 pr-3">Role</th>
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Entity</th>
                <th className="py-2">Correlation ID</th>
              </tr>
            </thead>
            <tbody>
              {(q.data?.items || []).map((e) => (
                <tr key={e.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2 pr-3 text-[var(--ink-muted)]">{formatIST(e.created_at)}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{e.actor_role}</td>
                  <td className="py-2 pr-3 font-semibold">{e.action}</td>
                  <td className="py-2 pr-3">{e.entity_type} ({e.entity_id.slice(0, 8)})</td>
                  <td className="py-2 font-mono text-[11px] text-[var(--ink-muted)]">{e.correlation_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

export function OpsSettingsPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const usersQ = useQuery({ queryKey: ["admin-users"], queryFn: () => apiFetch<UserSummary[]>("/admin/users") });
  const settingsQ = useQuery({ queryKey: ["admin-settings"], queryFn: () => apiFetch<{ key: string; value: string; description: string }[]>("/admin/settings") });

  const toggleSettingMut = useMutation({
    mutationFn: ({ key, value }: { key: string; value: string }) =>
      apiFetch(`/admin/settings/${key}`, { method: "PATCH", body: JSON.stringify({ value }) }),
    onSuccess: () => {
      setMsg("Demo setting updated.");
      qc.invalidateQueries({ queryKey: ["admin-settings"] });
    },
  });

  if (settingsQ.isLoading) return <LoadingState />;
  if (settingsQ.error) return <ErrorBanner message={(settingsQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Admin, RBAC Users & Configurable Rules"
        subtitle="Role separation enforced server-side (Reg 27(3): Portfolio Manager and Compliance are distinct roles)."
      />
      {msg && <SuccessBanner message={msg} />}

      <Card title="Demo Configuration Settings" className="mb-6">
        <div className="space-y-3 text-xs">
          {(settingsQ.data || []).map((s) => (
            <div key={s.key} className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)]/60 pb-2.5">
              <div>
                <div className="font-mono font-semibold">{s.key}</div>
                <div className="text-[var(--ink-muted)]">{s.description}</div>
              </div>
              <div className="flex items-center gap-2">
                <span className="font-mono font-semibold">{s.value}</span>
                {s.key === "ALLOW_SIF_IN_MVP" && (
                  <button
                    type="button"
                    onClick={() => toggleSettingMut.mutate({ key: s.key, value: s.value === "true" ? "false" : "true" })}
                    className="rounded border border-[var(--border-strong)] px-2.5 py-1 font-medium hover:bg-[var(--bg-subtle)]"
                  >
                    Toggle
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>

      {usersQ.data && (
        <Card title="Registered Demo Users & Roles">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Email</th>
                  <th className="py-2 pr-3">Roles</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody>
                {usersQ.data.map((u) => (
                  <tr key={u.id} className="border-b border-[var(--border-subtle)]/60">
                    <td className="py-2 pr-3 font-semibold">{u.full_name}</td>
                    <td className="py-2 pr-3 font-mono">{u.email}</td>
                    <td className="py-2 pr-3">{u.roles.join(", ")}</td>
                    <td className="py-2"><StatusBadge status={u.is_active ? "ACTIVE" : "INACTIVE"} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
