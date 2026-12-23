import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST } from "../../lib/format";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type { EtfEvaluationItem, InstrumentItem } from "../../types/api";

export function OpsInstrumentsPage() {
  const qc = useQueryClient();
  const [priceDrafts, setPriceDrafts] = useState<Record<string, string>>({});
  const [sortBy, setSortBy] = useState<"composite" | "cost" | "liquidity">("composite");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const instQ = useQuery({
    queryKey: ["instruments"],
    queryFn: () => apiFetch<InstrumentItem[]>("/instruments"),
  });

  const etfQ = useQuery({
    queryKey: ["etfs"],
    queryFn: () => apiFetch<EtfEvaluationItem[]>("/etfs"),
  });

  const updatePriceMut = useMutation({
    mutationFn: ({ id, px }: { id: string; px: string }) =>
      apiFetch(`/instruments/${id}/price`, {
        method: "PATCH",
        body: JSON.stringify({ nav_or_price_inr: px, source_label: "SYNTHETIC_DEMO_MANUAL" }),
      }),
    onSuccess: () => {
      setMsg("Synthetic NAV / market price updated.");
      qc.invalidateQueries({ queryKey: ["instruments"] });
      qc.invalidateQueries({ queryKey: ["etfs"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const reevalMut = useMutation({
    mutationFn: (instrumentId: string) =>
      apiFetch<EtfEvaluationItem>(`/etfs/${instrumentId}/evaluate`, { method: "POST" }),
    onSuccess: (res) => {
      setMsg(`Re-evaluated ${res.code}: ${res.selection_status}.`);
      qc.invalidateQueries({ queryKey: ["etfs"] });
      qc.invalidateQueries({ queryKey: ["instruments"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const sortedEtfs = useMemo(() => {
    const list = [...(etfQ.data || [])];
    list.sort((a, b) => {
      if (sortBy === "cost") return Number(a.cost_score) - Number(b.cost_score);
      if (sortBy === "liquidity") return Number(a.liquidity_score) - Number(b.liquidity_score);
      return Number(b.composite_rank_score) - Number(a.composite_rank_score);
    });
    return list;
  }, [etfQ.data, sortBy]);

  if (instQ.isLoading) return <LoadingState />;
  if (instQ.error) return <ErrorBanner message={(instQ.error as Error).message} />;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Synthetic Instrument Catalogue & ETF Due Diligence"
        subtitle="Direct Mutual Funds, Index Funds, and ETFs screened on Fit, Efficiency, and Tradability. SIF instruments are disabled in MVP scope."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <Card
        title="ETF Due-Diligence Scorecard (Fit · Efficiency · Tradability)"
        subtitle="Hard exclusions block thin-volume, tiny-AUM, wide-spread, or high-tracking-error ETFs from portfolio allocation."
        actions={
          <div className="flex items-center gap-2 text-xs">
            <span className="text-[var(--ink-muted)]">Sort by:</span>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as "composite" | "cost" | "liquidity")}
              className="rounded border border-[var(--border-strong)] px-2 py-1 text-xs"
            >
              <option value="composite">Composite Fit Score</option>
              <option value="cost">Cost Score (Lowest First)</option>
              <option value="liquidity">Liquidity Score (Best First)</option>
            </select>
          </div>
        }
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">ETF / Index</th>
                <th className="py-2 pr-3 text-right">TER</th>
                <th className="py-2 pr-3 text-right">AUM (Cr)</th>
                <th className="py-2 pr-3 text-right">Daily Vol (Cr)</th>
                <th className="py-2 pr-3 text-right">Spread</th>
                <th className="py-2 pr-3 text-right">Track Err</th>
                <th className="py-2 pr-3 text-right">Prem/Disc</th>
                <th className="py-2 pr-3 text-right">Cost / Liq</th>
                <th className="py-2 pr-3">Selection Status</th>
                <th className="py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {sortedEtfs.map((e) => (
                <tr key={e.instrument_id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3">
                    <div className="font-semibold text-[var(--ink-primary)]">
                      {e.name} <span className="font-mono text-[11px] text-[var(--ink-muted)]">({e.ticker})</span>
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {e.primary_index} · {e.replication_method}
                      {e.is_tactical_momentum ? " · Tactical Momentum" : ""}
                    </div>
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{Number(e.expense_ratio_pct).toFixed(2)}%</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">₹{Number(e.aum_cr).toFixed(0)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">₹{Number(e.avg_daily_volume_cr).toFixed(2)}</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{Number(e.bid_ask_spread_pct).toFixed(2)}%</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{Number(e.tracking_error_pct).toFixed(2)}%</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums">{Number(e.premium_discount_pct).toFixed(2)}%</td>
                  <td className="py-2.5 pr-3 text-right tabular-nums text-[11px]">
                    {Number(e.cost_score).toFixed(2)} / {Number(e.liquidity_score).toFixed(2)}
                  </td>
                  <td className="py-2.5 pr-3" title={e.rationale_summary}>
                    <span
                      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                        e.is_excluded
                          ? "border-rose-200 bg-rose-50 text-rose-800"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800"
                      }`}
                    >
                      {e.is_excluded ? "✕ EXCLUDED" : "✓ ELIGIBLE"}
                    </span>
                    <div className="mt-1 max-w-xs text-[11px] text-[var(--ink-secondary)]">
                      {e.rationale_summary}
                    </div>
                  </td>
                  <td className="py-2.5">
                    <button
                      type="button"
                      onClick={() => reevalMut.mutate(e.instrument_id)}
                      className="rounded border border-[var(--border-strong)] px-2 py-1 text-[11px] font-medium hover:bg-[var(--bg-subtle)]"
                    >
                      Re-evaluate
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Permissible Universe (All Synthetic Instruments)">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Code</th>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Type</th>
                <th className="py-2 pr-3">Channel</th>
                <th className="py-2 pr-3">Flags</th>
                <th className="py-2 pr-3 text-right">Synthetic NAV/Price</th>
                <th className="py-2 pr-3">Priced At</th>
                <th className="py-2">Simulate Price Update</th>
              </tr>
            </thead>
            <tbody>
              {(instQ.data || []).map((inst) => (
                <tr key={inst.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3 font-mono font-semibold">{inst.code}</td>
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-[var(--ink-primary)]">{inst.name}</div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {inst.amc_name} · TER {inst.expense_ratio_pct}%
                    </div>
                  </td>
                  <td className="py-2.5 pr-3">{inst.instrument_type}</td>
                  <td className="py-2.5 pr-3 font-mono text-[11px]">{inst.execution_channel}</td>
                  <td className="py-2.5 pr-3 space-x-1">
                    {inst.is_direct_plan && <StatusBadge status="ACTIVE" />}
                    {inst.is_associate_amc && <StatusBadge status="WARNING" />}
                    {inst.etf_selection_status && (
                      <span
                        title={inst.etf_rationale || ""}
                        className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                          inst.etf_is_excluded
                            ? "border-rose-200 bg-rose-50 text-rose-800"
                            : "border-emerald-200 bg-emerald-50 text-emerald-800"
                        }`}
                      >
                        {inst.etf_selection_status}
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-right tabular-nums font-semibold">
                    {formatINR(inst.latest_price_inr)}
                  </td>
                  <td className="py-2.5 pr-3 text-[var(--ink-muted)]">{formatIST(inst.latest_priced_at)}</td>
                  <td className="py-2.5">
                    <div className="flex items-center gap-1.5">
                      <input
                        value={priceDrafts[inst.id] ?? inst.latest_price_inr ?? ""}
                        onChange={(e) => setPriceDrafts((d) => ({ ...d, [inst.id]: e.target.value }))}
                        className="w-20 rounded border border-[var(--border-strong)] px-2 py-1 text-xs tabular-nums"
                        aria-label={`Price for ${inst.code}`}
                      />
                      <button
                        type="button"
                        onClick={() =>
                          updatePriceMut.mutate({
                            id: inst.id,
                            px: priceDrafts[inst.id] ?? inst.latest_price_inr ?? "100",
                          })
                        }
                        className="rounded border border-[var(--border-strong)] px-2 py-1 text-[11px] font-medium hover:bg-[var(--bg-subtle)]"
                      >
                        Save
                      </button>
                    </div>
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
