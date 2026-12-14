import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { apiFetch, newIdempotencyKey } from "../../lib/api";
import { formatINR, formatIST, formatUnits } from "../../lib/format";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type { ProposalItem } from "../../types/api";

export function OpsProposalsPage() {
  const q = useQuery({
    queryKey: ["proposals"],
    queryFn: () => apiFetch<ProposalItem[]>("/proposals"),
  });
  if (q.isLoading) return <LoadingState />;
  if (q.error) return <ErrorBanner message={(q.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Proposals & Immutable Versions"
        subtitle="Non-discretionary proposals; editing any proposal creates a new version requiring fresh investor approval."
        actions={
          <Link
            to="/ops/portfolios/new"
            className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white"
          >
            New Proposal
          </Link>
        }
      />
      <Card title="All Proposals">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Code</th>
                <th className="py-2 pr-3">Client / Portfolio</th>
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Latest Ver</th>
                <th className="py-2 pr-3 text-right">Amount</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {(q.data || []).map((p) => (
                <tr key={p.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3 font-mono font-semibold">{p.proposal_code}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-medium">{p.client_name}</div>
                    <div className="text-[11px] text-[var(--ink-muted)]">{p.portfolio_name}</div>
                  </td>
                  <td className="py-2.5 pr-3">{p.title}</td>
                  <td className="py-2.5 pr-3">v{p.current_version_no}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">
                    {formatINR(p.latest_version?.total_proposed_amount_inr)}
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={p.latest_version?.status || "DRAFT"} />
                  </td>
                  <td className="py-2.5">
                    <Link to={`/ops/proposals/${p.id}`} className="font-medium text-[var(--accent-primary)] hover:underline">
                      Inspect
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

export function OpsProposalDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [reviseRationale, setReviseRationale] = useState("");

  const propQ = useQuery({
    queryKey: ["proposal", id],
    queryFn: () => apiFetch<ProposalItem>(`/proposals/${id}`),
  });

  const submitMut = useMutation({
    mutationFn: () => apiFetch(`/proposals/${id}/submit`, { method: "POST" }),
    onSuccess: () => {
      setMsg("Proposal submitted to investor portal for explicit approval.");
      qc.invalidateQueries({ queryKey: ["proposal", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const reviseMut = useMutation({
    mutationFn: () => {
      const lv = propQ.data!.latest_version!;
      return apiFetch(`/proposals/${id}/revise`, {
        method: "POST",
        body: JSON.stringify({
          rationale: reviseRationale || `${lv.rationale} (Revised)`,
          risk_disclosure_snapshot: lv.risk_disclosure_snapshot,
          is_rebalance: true,
          lines: lv.lines.map((ln) => ({
            instrument_id: ln.instrument_id,
            action: ln.action,
            target_allocation_pct: ln.target_allocation_pct,
            amount_inr: ln.amount_inr,
          })),
        }),
      });
    },
    onSuccess: () => {
      setMsg("Created new DRAFT proposal version; prior approvals superseded.");
      setReviseRationale("");
      qc.invalidateQueries({ queryKey: ["proposal", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const convertMut = useMutation({
    mutationFn: (instructionId: string) =>
      apiFetch(`/instructions/${instructionId}/convert-orders`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey("conv"),
      }),
    onSuccess: () => {
      setMsg("Approved instruction converted into simulated orders.");
      qc.invalidateQueries({ queryKey: ["proposal", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (propQ.isLoading) return <LoadingState />;
  if (propQ.error) return <ErrorBanner message={(propQ.error as Error).message} />;
  const p = propQ.data!;
  const latest = p.latest_version;

  return (
    <div>
      <PageHeader
        title={`${p.proposal_code} — ${p.title}`}
        subtitle={`Client: ${p.client_name} · Portfolio: ${p.portfolio_name} · Current Version: v${p.current_version_no}`}
        actions={
          latest?.status === "DRAFT" ? (
            <button
              type="button"
              onClick={() => submitMut.mutate()}
              className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
            >
              Submit Version v{latest.version_no}
            </button>
          ) : latest?.instruction && latest.instruction.status === "APPROVED" && !latest.instruction.has_orders ? (
            <button
              type="button"
              onClick={() => convertMut.mutate(latest.instruction!.id)}
              className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
            >
              Convert Approved Instruction to Orders
            </button>
          ) : undefined
        }
      />

      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      {latest && (
        <Card
          title={`Version v${latest.version_no} Snapshot`}
          subtitle={`Snapshot Hash: ${latest.snapshot_hash} · Mandate ID: ${latest.mandate_version_id}`}
          actions={<StatusBadge status={latest.status} />}
          className="mb-6"
        >
          <p className="text-xs text-[var(--ink-primary)] mb-3">
            <strong>Rationale:</strong> {latest.rationale}
          </p>
          <p className="text-xs text-[var(--ink-secondary)] mb-4 rounded-lg bg-[var(--bg-subtle)] p-3">
            <strong>Risk Disclosure Snapshot:</strong> {latest.risk_disclosure_snapshot}
          </p>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 pr-3">Instrument</th>
                  <th className="py-2 pr-3">Channel</th>
                  <th className="py-2 pr-3 text-right">Target %</th>
                  <th className="py-2 pr-3 text-right">Assumed Price</th>
                  <th className="py-2 pr-3 text-right">Est. Units</th>
                  <th className="py-2 text-right">Amount (INR)</th>
                </tr>
              </thead>
              <tbody>
                {latest.lines.map((ln) => (
                  <tr key={ln.id} className="border-b border-[var(--border-subtle)]/60">
                    <td className="py-2 pr-3 font-semibold">{ln.action}</td>
                    <td className="py-2 pr-3">
                      <span className="font-mono font-medium">{ln.instrument_code}</span> — {ln.instrument_name}
                    </td>
                    <td className="py-2 pr-3 font-mono text-[11px]">{ln.execution_channel}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{ln.target_allocation_pct}%</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatINR(ln.assumed_price_inr)}</td>
                    <td className="py-2 pr-3 text-right tabular-nums">{formatUnits(ln.estimated_units)}</td>
                    <td className="py-2 text-right tabular-nums font-semibold">{formatINR(ln.amount_inr)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {latest.instruction && (
            <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-xs">
              <div className="font-semibold text-emerald-900">
                Client Instruction: {latest.instruction.status} ({formatIST(latest.instruction.decided_at)})
              </div>
              <div className="mt-1 text-emerald-800">Confirmation: "{latest.instruction.confirmation_text}"</div>
            </div>
          )}

          <div className="mt-5 border-t border-[var(--border-subtle)] pt-4 flex flex-wrap gap-2 items-center">
            <input
              value={reviseRationale}
              onChange={(e) => setReviseRationale(e.target.value)}
              placeholder="Updated rationale to fork new immutable version (v+1)..."
              className="flex-1 min-w-60 rounded-lg border border-[var(--border-strong)] px-3 py-1.5 text-xs"
            />
            <button
              type="button"
              onClick={() => reviseMut.mutate()}
              className="rounded-lg border border-[var(--border-strong)] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
            >
              Fork New Version (v{p.current_version_no + 1})
            </button>
          </div>
        </Card>
      )}
    </div>
  );
}
