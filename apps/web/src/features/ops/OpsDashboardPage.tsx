import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../../lib/api";
import { formatINR } from "../../lib/format";
import { Card, ErrorBanner, LoadingState, PageHeader, StatCard, StatusBadge } from "../../components/ui";
import type { OrderItem, ProposalItem } from "../../types/api";

interface OpsSummary {
  clients_count: number;
  portfolios_count: number;
  total_simulated_aum_inr: string;
  pending_investor_approvals: number;
  approved_instructions_awaiting_orders: number;
  open_orders_count: number;
  executed_orders_count: number;
  open_compliance_alerts: number;
  open_grievances: number;
}

export function OpsDashboardPage() {
  const summaryQ = useQuery({
    queryKey: ["dashboard-summary"],
    queryFn: () => apiFetch<OpsSummary>("/dashboard/summary"),
  });
  const proposalsQ = useQuery({
    queryKey: ["proposals"],
    queryFn: () => apiFetch<ProposalItem[]>("/proposals"),
  });
  const ordersQ = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiFetch<OrderItem[]>("/orders"),
  });

  if (summaryQ.isLoading) return <LoadingState />;
  if (summaryQ.error) return <ErrorBanner message={(summaryQ.error as Error).message} />;
  const s = summaryQ.data!;

  const chartData = [
    { stage: "Pending Approval", count: s.pending_investor_approvals },
    { stage: "Ready for Order", count: s.approved_instructions_awaiting_orders },
    { stage: "Open Orders", count: s.open_orders_count },
    { stage: "Executed", count: s.executed_orders_count },
  ];

  return (
    <div>
      <PageHeader
        title="Operations Overview"
        subtitle="Non-discretionary PRIM pipeline across synthetic clients, instructions, simulated orders, and compliance."
        actions={
          <>
            <Link
              to="/ops/portfolios/new"
              className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[var(--accent-primary-hover)]"
            >
              Build Portfolio & Proposal
            </Link>
            <Link
              to="/ops/clients"
              className="rounded-lg border border-[var(--border-strong)] bg-white px-3.5 py-2 text-xs font-semibold text-[var(--ink-primary)] hover:bg-[var(--bg-subtle)]"
            >
              View Clients
            </Link>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 mb-6">
        <StatCard label="Simulated Total AUM" value={formatINR(s.total_simulated_aum_inr)} hint={`${s.portfolios_count} active portfolios`} accent />
        <StatCard label="Clients" value={s.clients_count} hint={`${s.pending_investor_approvals} proposals awaiting approval`} />
        <StatCard
          label="Ready to Convert"
          value={s.approved_instructions_awaiting_orders}
          hint={`${s.open_orders_count} created · ${s.executed_orders_count} executed orders`}
        />
        <StatCard
          label="Alerts & Grievances"
          value={`${s.open_compliance_alerts} / ${s.open_grievances}`}
          hint="Open compliance alerts / active grievances"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="ND-PMS Instruction & Order Pipeline" subtitle="Counts across explicit client approval and simulation stages">
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <XAxis dataKey="stage" tick={{ fontSize: 11, fill: "#475569" }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#475569" }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0d7a5f" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card
          title="Recent Proposals"
          subtitle="Immutable versioned proposals"
          actions={
            <Link to="/ops/proposals" className="text-xs font-medium text-[var(--accent-primary)] hover:underline">
              All proposals
            </Link>
          }
        >
          <div className="space-y-3">
            {(proposalsQ.data || []).slice(0, 4).map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3"
              >
                <div className="min-w-0">
                  <Link to={`/ops/proposals/${p.id}`} className="text-sm font-semibold text-[var(--ink-primary)] hover:underline">
                    {p.proposal_code} · v{p.current_version_no}
                  </Link>
                  <div className="truncate text-xs text-[var(--ink-secondary)]">
                    {p.client_name} — {p.title}
                  </div>
                </div>
                <StatusBadge status={p.latest_version?.status || "DRAFT"} />
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Card title="Recent Simulated Orders" className="mt-6">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Order</th>
                <th className="py-2 pr-3">Instrument</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3 text-right">Amount</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Ref</th>
              </tr>
            </thead>
            <tbody>
              {(ordersQ.data || []).slice(0, 6).map((o) => (
                <tr key={o.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3 font-medium">
                    <Link to="/ops/orders" className="text-[var(--accent-primary)] hover:underline">
                      {o.order_code}
                    </Link>
                  </td>
                  <td className="py-2.5 pr-3">{o.instrument_code}</td>
                  <td className="py-2.5 pr-3 text-[var(--ink-muted)]">{o.execution_channel}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{formatINR(o.ordered_amount_inr)}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={o.status} />
                  </td>
                  <td className="py-2.5 font-mono text-[11px] text-[var(--ink-muted)]">{o.mock_external_ref || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
