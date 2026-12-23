import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { formatINR } from "../../lib/format";
import { Card, ErrorBanner, LoadingState, PageHeader, SuccessBanner } from "../../components/ui";
import type { ClientDetail, ClientItem, InstrumentItem, PortfolioItem } from "../../types/api";

export function OpsPortfolioBuilderPage() {
  const qc = useQueryClient();
  const navigate = useNavigate();

  const clientsQ = useQuery({
    queryKey: ["clients-all"],
    queryFn: () => apiFetch<{ items: ClientItem[] }>("/clients?page_size=50"),
  });
  const instQ = useQuery({
    queryKey: ["instruments"],
    queryFn: () => apiFetch<InstrumentItem[]>("/instruments"),
  });
  const portsQ = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => apiFetch<PortfolioItem[]>("/portfolios"),
  });

  const [clientId, setClientId] = useState("");
  const activeClientId = clientId || clientsQ.data?.items[0]?.id || "";
  const activeClientQ = useQuery({
    queryKey: ["client", activeClientId],
    enabled: Boolean(activeClientId),
    queryFn: () => apiFetch<ClientDetail>(`/clients/${activeClientId}`),
  });
  const [portName, setPortName] = useState("PRIM Balanced MF & ETF Strategy (Demo)");
  const [initialAmount, setInitialAmount] = useState("2500000");
  const [weights, setWeights] = useState<Record<string, string>>({});
  const [proposalTitle, setProposalTitle] = useState("Initial Deployment Proposal (Demo)");
  const [rationale, setRationale] = useState(
    "Deploy client funds into low-cost Direct Mutual Fund Index/Debt plans and Exchange-Traded Funds per active mandate."
  );
  const [selectedPortId, setSelectedPortId] = useState("");
  const [proposalAmount, setProposalAmount] = useState("1000000");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const instruments = instQ.data || [];
  const totalPct = instruments.reduce((acc, inst) => acc + (Number(weights[inst.id] || 0) || 0), 0);
  const isTotalValid = Math.abs(totalPct - 100) <= 0.01;

  const createPortfolioMut = useMutation({
    mutationFn: () => {
      const allocs = instruments
        .filter((i) => Number(weights[i.id] || 0) > 0)
        .map((i) => ({ instrument_id: i.id, target_pct: weights[i.id] }));
      return apiFetch<PortfolioItem>("/portfolios", {
        method: "POST",
        body: JSON.stringify({
          client_id: clientId || clientsQ.data?.items[0]?.id,
          name: portName,
          initial_investment_inr: initialAmount,
          allocations: allocs,
        }),
      });
    },
    onSuccess: (p) => {
      setMsg(`Portfolio ${p.portfolio_code} created with segregated cash ledger.`);
      setSelectedPortId(p.id);
      qc.invalidateQueries({ queryKey: ["portfolios"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const createProposalMut = useMutation({
    mutationFn: async () => {
      const targetPort = (portsQ.data || []).find((p) => p.id === (selectedPortId || portsQ.data?.[0]?.id));
      if (!targetPort) throw new Error("Select a portfolio first.");
      const totalAmt = Number(proposalAmount);
      const lines = targetPort.allocations.map((a) => ({
        instrument_id: a.instrument_id,
        action: "BUY",
        target_allocation_pct: a.target_pct,
        amount_inr: ((totalAmt * Number(a.target_pct)) / 100).toFixed(4),
      }));
      const created = await apiFetch<{ id: string }>("/proposals", {
        method: "POST",
        body: JSON.stringify({
          portfolio_id: targetPort.id,
          title: proposalTitle,
          rationale,
          lines,
        }),
      });
      await apiFetch(`/proposals/${created.id}/submit`, { method: "POST" });
      return created.id;
    },
    onSuccess: (proposalId) => {
      navigate(`/ops/proposals/${proposalId}`);
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (clientsQ.isLoading || instQ.isLoading) return <LoadingState />;

  return (
    <div>
      <PageHeader
        title="Portfolio Builder & Proposal Generator"
        subtitle="Construct target MF/ETF allocations (must sum to 100.00%) and submit non-discretionary proposals for investor approval."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="1. Create Segregated Portfolio & Target Allocations">
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="block font-medium text-[var(--ink-secondary)]">Client</label>
                <select
                  value={clientId || clientsQ.data?.items[0]?.id || ""}
                  onChange={(e) => setClientId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
                >
                  {(clientsQ.data?.items || []).map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.full_name} ({c.onboarding_status})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-medium text-[var(--ink-secondary)]">Initial Funding (INR)</label>
                <input
                  value={initialAmount}
                  onChange={(e) => setInitialAmount(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
                />
              </div>
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Portfolio Name</label>
              <input
                value={portName}
                onChange={(e) => setPortName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>

            <div>
              <div className="flex items-center justify-between mb-2">
                <span className="font-semibold text-[var(--ink-primary)]">Target Weights (MF / ETF)</span>
                <span
                  className={`tabular-nums font-semibold ${
                    isTotalValid ? "text-emerald-700" : "text-rose-700"
                  }`}
                >
                  Total: {totalPct.toFixed(2)}%
                </span>
              </div>
              {activeClientQ.data?.latest_risk_profile && (
                <div className="mb-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-[11px] text-sky-900">
                  Suitability Guardrails ({activeClientQ.data.latest_risk_profile.risk_category}):{" "}
                  <strong>Equity &le; {activeClientQ.data.latest_risk_profile.max_equity_pct || "60"}%</strong> ?{" "}
                  <strong>Tactical ETF &le; {activeClientQ.data.latest_risk_profile.max_tactical_etf_pct || "10"}%</strong>
                </div>
              )}
              <div className="space-y-2">
                {instruments.map((inst) => (
                  <div
                    key={inst.id}
                    className="flex items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] px-3 py-2"
                  >
                    <div className="min-w-0">
                      <div className="font-medium truncate">
                        {inst.code} — {inst.name}
                      </div>
                      <div className="text-[11px] text-[var(--ink-muted)]">
                        {inst.execution_channel} · Price {formatINR(inst.latest_price_inr)}
                        {inst.is_associate_amc ? " · Associate AMC" : ""}
                      </div>
                    </div>
                    <input
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      placeholder="0"
                      value={weights[inst.id] || ""}
                      onChange={(e) => setWeights((w) => ({ ...w, [inst.id]: e.target.value }))}
                      className="w-20 rounded border border-[var(--border-strong)] px-2 py-1 text-right text-sm tabular-nums"
                      aria-label={`Target % for ${inst.code}`}
                    />
                  </div>
                ))}
              </div>
            </div>

            <button
              type="button"
              disabled={!isTotalValid || createPortfolioMut.isPending}
              onClick={() => {
                setErr(null);
                createPortfolioMut.mutate();
              }}
              className="w-full rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-xs font-semibold text-white disabled:opacity-50"
            >
              {createPortfolioMut.isPending ? "Creating..." : "Create Portfolio"}
            </button>
          </div>
        </Card>

        <Card title="2. Generate & Submit Non-Discretionary Proposal">
          <div className="space-y-4 text-xs">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Target Portfolio</label>
              <select
                value={selectedPortId || portsQ.data?.[0]?.id || ""}
                onChange={(e) => setSelectedPortId(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              >
                {(portsQ.data || []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.portfolio_code} — {p.client_name} ({formatINR(p.initial_investment_inr)})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Proposal Title</label>
              <input
                value={proposalTitle}
                onChange={(e) => setProposalTitle(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Deployment Amount (INR)</label>
              <input
                value={proposalAmount}
                onChange={(e) => setProposalAmount(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Rationale (Saved on Immutable Snapshot)</label>
              <textarea
                rows={3}
                value={rationale}
                onChange={(e) => setRationale(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <button
              type="button"
              disabled={createProposalMut.isPending || !(portsQ.data && portsQ.data.length)}
              onClick={() => {
                setErr(null);
                createProposalMut.mutate();
              }}
              className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {createProposalMut.isPending ? "Submitting..." : "Create & Submit Proposal to Investor"}
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
}
