import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { useAuth } from "../../app/auth-context";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST, formatUnits } from "../../lib/format";
import { MonitoringAndMomentumPanel } from "../../components/MonitoringAndMomentumPanel";
import { RiskQuestionnaireCard } from "../../components/RiskQuestionnaireCard";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatCard,
  StatusBadge,
  SuccessBanner,
} from "../../components/ui";
import type {
  AgreementVersion,
  CashLedgerItem,
  ClientDetail,
  GrievanceItem,
  HoldingItem,
  MandateVersion,
  OrderItem,
  PortfolioItem,
  ProposalItem,
  StatementItem,
} from "../../types/api";

const COLORS = ["#0d7a5f", "#0f172a", "#d97706", "#0284c7", "#64748b"];

interface InvestorSummary {
  client_id: string | null;
  client_code?: string;
  onboarding_status?: string;
  portfolios_count?: number;
  total_aum_inr?: string;
  unrealized_pnl_inr?: string;
  pending_approvals_count?: number;
}

export function PortalDashboardPage() {
  const sumQ = useQuery({ queryKey: ["dashboard-summary"], queryFn: () => apiFetch<InvestorSummary>("/dashboard/summary") });
  const propsQ = useQuery({ queryKey: ["proposals"], queryFn: () => apiFetch<ProposalItem[]>("/proposals") });

  if (sumQ.isLoading) return <LoadingState />;
  if (sumQ.error) return <ErrorBanner message={(sumQ.error as Error).message} />;
  const s = sumQ.data!;
  const pending = (propsQ.data || []).filter((p) => p.latest_version?.status === "SUBMITTED");

  return (
    <div>
      <PageHeader
        title="Investor Portal Overview"
        subtitle={`Client Code: ${s.client_code || "—"} · Non-Discretionary Direct MF & ETF Portfolio (Synthetic Demo)`}
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 mb-6">
        <StatCard label="Total Simulated AUM" value={formatINR(s.total_aum_inr)} hint="Holdings + segregated cash" accent />
        <StatCard label="Unrealized P&L (Demo)" value={formatINR(s.unrealized_pnl_inr)} hint="Synthetic valuation only" />
        <StatCard label="Pending Approvals" value={s.pending_approvals_count ?? 0} hint="Explicit per-proposal consent" />
        <StatCard label="Onboarding Status" value={s.onboarding_status || "—"} />
      </div>

      <Card
        title="Action Required: Pending Proposals"
        subtitle="Under ND-PMS, zero trades execute until you review and explicitly approve each proposal version."
      >
        {pending.length === 0 ? (
          <EmptyState title="No proposals awaiting approval" description="Your portfolio manager has no pending transaction proposals." />
        ) : (
          <div className="space-y-3">
            {pending.map((p) => (
              <div
                key={p.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50/50 p-3.5 text-xs"
              >
                <div>
                  <div className="font-semibold text-sm">{p.proposal_code} · v{p.current_version_no} — {p.title}</div>
                  <div className="text-[var(--ink-secondary)] mt-0.5">
                    Proposed Total: <span className="tabular-nums font-semibold">{formatINR(p.latest_version?.total_proposed_amount_inr)}</span>
                  </div>
                </div>
                <Link
                  to={`/portal/proposals/${p.id}`}
                  className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white"
                >
                  Review & Decide
                </Link>
              </div>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

export function PortalOnboardingPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const cid = user?.client_id || "";
  const clientQ = useQuery({
    queryKey: ["client", cid],
    enabled: Boolean(cid),
    queryFn: () => apiFetch<ClientDetail>(`/clients/${cid}`),
  });

  const submitKycMut = useMutation({
    mutationFn: () => apiFetch(`/clients/${cid}/kyc/submit`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: () => {
      setMsg("Synthetic KYC checklist submitted for Ops review.");
      qc.invalidateQueries({ queryKey: ["client", cid] });
    },
  });

  if (clientQ.isLoading) return <LoadingState />;
  if (clientQ.error) return <ErrorBanner message={(clientQ.error as Error).message} />;
  const c = clientQ.data!;

  return (
    <div>
      <PageHeader title="Profile & Synthetic KYC Status" subtitle="Demo onboarding checklist (no real PAN, Aadhaar, or KRA)." />
      {msg && <SuccessBanner message={msg} />}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Investor Profile">
          <dl className="space-y-2 text-xs">
            <div className="flex justify-between"><dt className="text-[var(--ink-muted)]">Name</dt><dd className="font-semibold">{c.full_name}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--ink-muted)]">Client Code</dt><dd className="font-mono">{c.client_code}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--ink-muted)]">Synthetic PAN</dt><dd className="font-mono">{c.synthetic_pan}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--ink-muted)]">City</dt><dd>{c.city}</dd></div>
            <div className="flex justify-between"><dt className="text-[var(--ink-muted)]">Onboarding Status</dt><dd><StatusBadge status={c.onboarding_status} /></dd></div>
          </dl>
        </Card>
        <Card title="Synthetic KYC Checklist">
          <div className="space-y-2 text-xs">
            <div className="flex justify-between"><span>Case Status</span><StatusBadge status={c.latest_kyc?.status || "NOT_STARTED"} /></div>
            <div className="flex justify-between"><span>PAN Format Check (Demo)</span><span>{c.latest_kyc?.pan_verified ? "Verified" : "Pending"}</span></div>
            <div className="flex justify-between"><span>KRA / AML Screening (Simulated)</span><span>{c.latest_kyc?.kra_checked ? "Verified" : "Pending"}</span></div>
            <div className="flex justify-between"><span>Bank & Demat Link (Demo)</span><span>{c.latest_kyc?.bank_verified ? "Verified" : "Pending"}</span></div>
          </div>
          {c.latest_kyc?.status === "NOT_STARTED" && (
            <button
              type="button"
              onClick={() => submitKycMut.mutate()}
              className="mt-4 rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
            >
              Submit Synthetic KYC Checklist
            </button>
          )}
        </Card>
      </div>
      <div className="mt-6">
        <RiskQuestionnaireCard clientId={cid} client={c} />
      </div>
    </div>
  );
}

export function PortalAgreementsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const cid = user?.client_id || "";

  const agQ = useQuery({
    queryKey: ["agreements", cid],
    enabled: Boolean(cid),
    queryFn: () => apiFetch<AgreementVersion[]>(`/clients/${cid}/agreements`),
  });
  const manQ = useQuery({
    queryKey: ["mandates", cid],
    enabled: Boolean(cid),
    queryFn: () => apiFetch<MandateVersion[]>(`/clients/${cid}/mandates`),
  });

  const acceptMut = useMutation({
    mutationFn: (ag: AgreementVersion) =>
      apiFetch(`/clients/${cid}/agreements/accept`, {
        method: "POST",
        body: JSON.stringify({
          agreement_version_id: ag.id,
          consent_text: `I acknowledge and accept ${ag.title} v${ag.version_no} for demo workflow.`,
        }),
      }),
    onSuccess: () => {
      setMsg("Demo agreement acceptance recorded.");
      qc.invalidateQueries({ queryKey: ["agreements", cid] });
    },
  });

  if (agQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Disclosures, Agreements & Mandate"
        subtitle="Demo templates only — not CA-certified Disclosure Documents or binding legal contracts."
      />
      {msg && <SuccessBanner message={msg} />}

      <div className="space-y-4 mb-6">
        {(agQ.data || []).map((ag) => (
          <Card key={ag.id} title={`${ag.title} (v${ag.version_no})`} actions={<StatusBadge status={ag.accepted ? "ACTIVE" : "OPEN"} />}>
            <pre className="whitespace-pre-wrap font-sans text-xs text-[var(--ink-secondary)] mb-3">{ag.content_markdown}</pre>
            {ag.accepted ? (
              <div className="text-xs font-medium text-emerald-700">Accepted on {formatIST(ag.accepted_at)}</div>
            ) : (
              <button
                type="button"
                onClick={() => acceptMut.mutate(ag)}
                className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white"
              >
                Acknowledge & Accept (Demo)
              </button>
            )}
          </Card>
        ))}
      </div>

      <Card title="Investment Mandate Versions">
        <div className="space-y-2 text-xs">
          {(manQ.data || []).map((m) => (
            <div key={m.id} className="flex flex-wrap justify-between gap-2 border-b border-[var(--border-subtle)]/60 py-2">
              <div>
                <strong>Version {m.version_no}</strong> · Approval Mode: <code>{m.approval_mode}</code> · Min Threshold:{" "}
                <span className="tabular-nums">{formatINR(m.min_investment_inr)}</span>
              </div>
              <StatusBadge status={m.status} />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function PortalPortfolioPage() {
  const portsQ = useQuery({ queryKey: ["portfolios"], queryFn: () => apiFetch<PortfolioItem[]>("/portfolios") });
  if (portsQ.isLoading) return <LoadingState />;
  if (portsQ.error) return <ErrorBanner message={(portsQ.error as Error).message} />;

  const ports = portsQ.data || [];
  if (!ports.length) return <EmptyState title="No portfolio yet" description="Your portfolio manager has not created a portfolio." />;

  const p = ports[0];
  const pieData = p.allocations.map((a) => ({ name: a.instrument_code, value: Number(a.target_pct) }));

  return (
    <div>
      <PageHeader
        title={p.name}
        subtitle={`Code: ${p.portfolio_code} · Initial Funding: ${formatINR(p.initial_investment_inr)} · Target Allocations`}
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Target Allocation Breakdown">
          <div className="h-60 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={85}>
                  {pieData.map((_, idx) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
        <Card title="Target Direct MF & ETF Instruments">
          <div className="space-y-2.5 text-xs">
            {p.allocations.map((a) => (
              <div key={a.id} className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] p-3">
                <div>
                  <div className="font-semibold">{a.instrument_code} — {a.instrument_name}</div>
                  <div className="text-[11px] text-[var(--ink-muted)] font-mono">{a.execution_channel}</div>
                </div>
                <div className="text-sm font-bold tabular-nums">{a.target_pct}%</div>
              </div>
            ))}
          </div>
        </Card>
      </div>
      <MonitoringAndMomentumPanel portfolioId={p.id} isStaffView={false} />
    </div>
  );
}

export function PortalApprovalsPage() {
  const propsQ = useQuery({ queryKey: ["proposals"], queryFn: () => apiFetch<ProposalItem[]>("/proposals") });
  if (propsQ.isLoading) return <LoadingState />;
  if (propsQ.error) return <ErrorBanner message={(propsQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Proposal Review & Approval Queue"
        subtitle="Explicit per-proposal confirmation required before any order can be generated."
      />
      <Card title="Your Proposals">
        <div className="space-y-3 text-xs">
          {(propsQ.data || []).map((p) => (
            <div key={p.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3.5">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold">{p.proposal_code} · v{p.current_version_no}</span>
                  <StatusBadge status={p.latest_version?.status || "DRAFT"} />
                </div>
                <div className="mt-1 font-medium">{p.title}</div>
                <div className="text-[var(--ink-muted)]">
                  Amount: <span className="tabular-nums font-semibold">{formatINR(p.latest_version?.total_proposed_amount_inr)}</span>
                </div>
              </div>
              <Link
                to={`/portal/proposals/${p.id}`}
                className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 font-semibold text-white"
              >
                Open Snapshot
              </Link>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function PortalProposalDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [confirmed, setConfirmed] = useState(false);
  const [confirmText, setConfirmText] = useState(
    "I have reviewed the exact instrument lines, assumed synthetic prices, and risk disclosures, and I explicitly direct execution."
  );
  const [rejectReason, setRejectReason] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const propQ = useQuery({
    queryKey: ["proposal", id],
    queryFn: () => apiFetch<ProposalItem>(`/proposals/${id}`),
  });

  const decideMut = useMutation({
    mutationFn: (decision: "APPROVED" | "REJECTED") =>
      apiFetch(`/proposals/${id}/instructions`, {
        method: "POST",
        body: JSON.stringify({
          proposal_version_id: propQ.data!.latest_version!.id,
          decision,
          confirmation_text: confirmText,
          rejection_reason: rejectReason,
        }),
      }),
    onSuccess: (_res, decision) => {
      setMsg(`Instruction recorded as ${decision} against immutable snapshot v${propQ.data!.current_version_no}.`);
      qc.invalidateQueries({ queryKey: ["proposal", id] });
      qc.invalidateQueries({ queryKey: ["proposals"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const revokeMut = useMutation({
    mutationFn: (instructionId: string) =>
      apiFetch(`/instructions/${instructionId}/revoke`, { method: "POST" }),
    onSuccess: () => {
      setMsg("Instruction revoked prior to order conversion. Zero orders can execute.");
      qc.invalidateQueries({ queryKey: ["proposal", id] });
      qc.invalidateQueries({ queryKey: ["proposals"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (propQ.isLoading) return <LoadingState />;
  if (propQ.error) return <ErrorBanner message={(propQ.error as Error).message} />;
  const p = propQ.data!;
  const latest = p.latest_version!;

  return (
    <div>
      <PageHeader
        title={`${p.proposal_code} (v${latest.version_no}) — ${p.title}`}
        subtitle={`Snapshot Hash: ${latest.snapshot_hash} · Mandate ID: ${latest.mandate_version_id}`}
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <Card title="Immutable Proposal & Risk Disclosure Snapshot" actions={<StatusBadge status={latest.status} />} className="mb-6">
        <p className="text-xs mb-3"><strong>Portfolio Manager Rationale:</strong> {latest.rationale}</p>
        <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 mb-3">
          <strong>Risk Disclosures:</strong> {latest.risk_disclosure_snapshot}
        </div>
        <div className="text-xs text-[var(--ink-secondary)] mb-4">
          <strong>Fee Snapshot:</strong> {latest.fee_impact_snapshot}
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Action</th>
                <th className="py-2 pr-3">Instrument</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3 text-right">Assumed Price</th>
                <th className="py-2 pr-3 text-right">Est. Units</th>
                <th className="py-2 text-right">Amount (INR)</th>
              </tr>
            </thead>
            <tbody>
              {latest.lines.map((ln) => (
                <tr key={ln.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2 pr-3 font-semibold">{ln.action}</td>
                  <td className="py-2 pr-3 font-medium">{ln.instrument_code} — {ln.instrument_name}</td>
                  <td className="py-2 pr-3 font-mono text-[11px]">{ln.execution_channel}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">{formatINR(ln.assumed_price_inr)}</td>
                  <td className="py-2 pr-3 text-right tabular-nums">{formatUnits(ln.estimated_units)}</td>
                  <td className="py-2 text-right tabular-nums font-semibold">{formatINR(ln.amount_inr)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {latest.status === "SUBMITTED" ? (
        <Card title="Explicit Client Direction (Non-Discretionary Consent)">
          <div className="space-y-4 text-xs">
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-[var(--accent-primary)]"
              />
              <span>
                I confirm that I have reviewed this exact proposal version <strong>v{latest.version_no}</strong>, its
                risk disclosures, and understand this is a simulated non-discretionary instruction.
              </span>
            </label>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Confirmation Statement</label>
              <input
                value={confirmText}
                onChange={(e) => setConfirmText(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-xs"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Rejection Reason (only if rejecting)</label>
              <input
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Optional reason if declining..."
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-xs"
              />
            </div>
            <div className="flex flex-wrap gap-3">
              <button
                type="button"
                disabled={!confirmed || decideMut.isPending}
                onClick={() => decideMut.mutate("APPROVED")}
                className="rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50"
              >
                Approve Exact Proposal v{latest.version_no}
              </button>
              <button
                type="button"
                disabled={decideMut.isPending}
                onClick={() => decideMut.mutate("REJECTED")}
                className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-2.5 text-xs font-semibold text-rose-800"
              >
                Reject Proposal
              </button>
            </div>
          </div>
        </Card>
      ) : latest.instruction ? (
        <Card title="Recorded Client Decision">
          <div className="text-xs space-y-2">
            <div><StatusBadge status={latest.instruction.status} /></div>
            <div className="pt-1">Confirmation: "{latest.instruction.confirmation_text}"</div>
            <div className="text-[var(--ink-muted)]">Recorded: {formatIST(latest.instruction.decided_at)}</div>
            {latest.instruction.status === "APPROVED" && !latest.instruction.has_orders && (
              <button
                type="button"
                disabled={revokeMut.isPending}
                onClick={() => revokeMut.mutate(latest.instruction!.id)}
                className="mt-2 rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-800"
              >
                Revoke Approval (Before Order Conversion)
              </button>
            )}
          </div>
        </Card>
      ) : null}
    </div>
  );
}

export function PortalTransactionsPage() {
  const ordersQ = useQuery({ queryKey: ["orders"], queryFn: () => apiFetch<OrderItem[]>("/orders") });
  if (ordersQ.isLoading) return <LoadingState />;
  if (ordersQ.error) return <ErrorBanner message={(ordersQ.error as Error).message} />;

  return (
    <div>
      <PageHeader title="Simulated Transactions & Orders" subtitle="Execution status across RTA and Exchange simulators." />
      <Card title="Order History">
        {!ordersQ.data?.length ? (
          <EmptyState title="No orders yet" description="Approved instructions converted by Operations will appear here." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3">Order</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Instrument</th>
                  <th className="py-2 pr-3 text-right">Ordered</th>
                  <th className="py-2 pr-3 text-right">Filled Units</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Ref</th>
                </tr>
              </thead>
              <tbody>
                {ordersQ.data.map((o) => (
                  <tr key={o.id} className="border-b border-[var(--border-subtle)]/60">
                    <td className="py-2 pr-3 font-mono font-semibold">{o.order_code}</td>
                    <td className="py-2 pr-3">{o.action}</td>
                    <td className="py-2 pr-3">{o.instrument_code}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatINR(o.ordered_amount_inr)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatUnits(o.filled_units)}</td>
                    <td className="py-2 pr-3"><StatusBadge status={o.status} /></td>
                    <td className="py-2 font-mono text-[11px]">{o.mock_external_ref || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}

export function PortalHoldingsPage() {
  const portsQ = useQuery({ queryKey: ["portfolios"], queryFn: () => apiFetch<PortfolioItem[]>("/portfolios") });
  const portId = portsQ.data?.[0]?.id || "";
  const holdQ = useQuery({
    queryKey: ["holdings", portId],
    enabled: Boolean(portId),
    queryFn: () => apiFetch<HoldingItem[]>(`/portfolios/${portId}/holdings`),
  });
  const cashQ = useQuery({
    queryKey: ["cash-ledger", portId],
    enabled: Boolean(portId),
    queryFn: () => apiFetch<CashLedgerItem[]>(`/portfolios/${portId}/cash-ledger`),
  });

  if (portsQ.isLoading || holdQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Holdings & Synthetic Performance"
        subtitle="Formula: Unrealized P&L = (Units × Latest Synthetic Price) − Invested Cost. Not actual market returns."
      />
      <Card title="Settled Holdings" className="mb-6">
        {!holdQ.data?.length ? (
          <EmptyState title="No settled holdings" description="Executed buy orders settle into client holdings here." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3">Instrument</th>
                  <th className="py-2 pr-3 text-right">Units</th>
                  <th className="py-2 pr-3 text-right">Avg Cost</th>
                  <th className="py-2 pr-3 text-right">Latest Price</th>
                  <th className="py-2 pr-3 text-right">Current Value</th>
                  <th className="py-2 text-right">Unrealized P&L</th>
                </tr>
              </thead>
              <tbody>
                {holdQ.data.map((h) => (
                  <tr key={h.id} className="border-b border-[var(--border-subtle)]/60">
                    <td className="py-2 pr-3 font-medium">{h.instrument_code} — {h.instrument_name}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatUnits(h.units)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatINR(h.avg_cost_inr)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatINR(h.current_price_inr)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums font-semibold">{formatINR(h.current_value_inr)}</td>
                    <td className="py-2 text-right tabular-nums">
                      {formatINR(h.unrealized_pnl_inr)} ({h.absolute_return_pct}%)
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card title="Segregated Cash Ledger">
        <div className="space-y-2 text-xs">
          {(cashQ.data || []).map((c) => (
            <div key={c.id} className="flex justify-between border-b border-[var(--border-subtle)]/60 py-2">
              <span>{c.entry_type} — {c.description}</span>
              <span className="tabular-nums font-semibold">{formatINR(c.amount_inr)} (Bal: {formatINR(c.balance_after_inr)})</span>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function PortalStatementsPage() {
  const stmtsQ = useQuery({ queryKey: ["statements"], queryFn: () => apiFetch<StatementItem[]>("/statements") });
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
      <PageHeader title="Portfolio Statements" subtitle="Periodic demo statements restricted to your client account." />
      <Card title="Available Statements">
        <div className="space-y-2 text-xs">
          {(stmtsQ.data || []).map((s) => (
            <div key={s.id} className="flex justify-between items-center border-b border-[var(--border-subtle)]/60 py-2.5">
              <span><strong>{s.report_code}</strong> · {s.period_label} · {formatIST(s.generated_at)}</span>
              <button
                type="button"
                onClick={() => downloadReport(s.id, s.report_code)}
                className="rounded-lg border border-[var(--border-strong)] px-3 py-1 font-medium hover:bg-[var(--bg-subtle)]"
              >
                Download
              </button>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function PortalGrievancesPage() {
  const qc = useQueryClient();
  const [subject, setSubject] = useState("");
  const [desc, setDesc] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const grvQ = useQuery({ queryKey: ["grievances"], queryFn: () => apiFetch<GrievanceItem[]>("/grievances") });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/grievances", {
        method: "POST",
        body: JSON.stringify({ category: "PORTFOLIO_OPERATIONS", subject, description: desc }),
      }),
    onSuccess: () => {
      setMsg("Grievance submitted (21-calendar-day SLA applied).");
      setSubject("");
      setDesc("");
      qc.invalidateQueries({ queryKey: ["grievances"] });
    },
  });

  if (grvQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader title="Grievances & Support" subtitle="21-calendar-day SLA tracking (SCORES / SMART ODR in production)." />
      {msg && <SuccessBanner message={msg} />}

      <Card title="Submit a Grievance" className="mb-6">
        <div className="space-y-3 text-xs">
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            placeholder="Subject"
            className="w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
          />
          <textarea
            rows={3}
            value={desc}
            onChange={(e) => setDesc(e.target.value)}
            placeholder="Describe your concern..."
            className="w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
          />
          <button
            type="button"
            disabled={!subject || !desc || createMut.isPending}
            onClick={() => createMut.mutate()}
            className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 font-semibold text-white disabled:opacity-50"
          >
            Submit Grievance
          </button>
        </div>
      </Card>

      <Card title="Your Grievances">
        <div className="space-y-2.5 text-xs">
          {(grvQ.data || []).map((g) => (
            <div key={g.id} className="rounded-lg border border-[var(--border-subtle)] p-3">
              <div className="flex justify-between">
                <span className="font-mono font-semibold">{g.grievance_code} — {g.subject}</span>
                <StatusBadge status={g.status} />
              </div>
              <div className="mt-1 text-[var(--ink-secondary)]">{g.description}</div>
              <div className="mt-1 text-[var(--ink-muted)]">SLA Due: {formatIST(g.sla_due_at)}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
