import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../lib/api";
import { formatINR, formatIST } from "../lib/format";
import { Card, ErrorBanner, StatusBadge, SuccessBanner } from "./ui";
import type {
  MomentumSignalItem,
  PortfolioMomentumResponse,
  PortfolioMonitoringSummary,
} from "../types/api";

export function MonitoringAndMomentumPanel({
  portfolioId,
  isStaffView,
}: {
  portfolioId: string;
  isStaffView: boolean;
}) {
  const qc = useQueryClient();
  const [selectedSignal, setSelectedSignal] = useState<MomentumSignalItem | null>(null);
  const [reviewPeriod, setReviewPeriod] = useState("Dec 2026 (Monthly)");
  const [reviewNotes, setReviewNotes] = useState(
    "Reviewed drawdown, volatility, and ETF momentum signals; no unauthorized trades placed."
  );
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const monQ = useQuery({
    queryKey: ["portfolio-monitoring", portfolioId],
    enabled: Boolean(portfolioId),
    queryFn: () => apiFetch<PortfolioMonitoringSummary>(`/portfolios/${portfolioId}/monitoring`),
  });

  const momQ = useQuery({
    queryKey: ["portfolio-momentum", portfolioId],
    enabled: Boolean(portfolioId),
    queryFn: () => apiFetch<PortfolioMomentumResponse>(`/portfolios/${portfolioId}/momentum`),
  });

  const histQ = useQuery({
    queryKey: ["instrument-momentum-history", selectedSignal?.instrument_id],
    enabled: Boolean(selectedSignal?.instrument_id),
    queryFn: () =>
      apiFetch<MomentumSignalItem[]>(`/etfs/${selectedSignal!.instrument_id}/momentum/history`),
  });

  const scanMut = useMutation({
    mutationFn: () =>
      apiFetch<PortfolioMonitoringSummary>(`/portfolios/${portfolioId}/monitor`, {
        method: "POST",
      }),
    onSuccess: () => {
      setMsg("Portfolio drawdown, HWM, and volatility metrics recomputed.");
      qc.invalidateQueries({ queryKey: ["portfolio-monitoring", portfolioId] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const resolveMut = useMutation({
    mutationFn: (alertId: string) =>
      apiFetch(`/portfolios/${portfolioId}/alerts/${alertId}/resolve`, {
        method: "PATCH",
        body: JSON.stringify({
          resolution_notes: "Reviewed in non-discretionary monitoring workflow (Demo).",
        }),
      }),
    onSuccess: () => {
      setMsg("Portfolio monitoring alert resolved and logged.");
      qc.invalidateQueries({ queryKey: ["portfolio-monitoring", portfolioId] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const reviewMut = useMutation({
    mutationFn: () =>
      apiFetch(`/portfolios/${portfolioId}/reviews`, {
        method: "POST",
        body: JSON.stringify({
          review_cadence: "MONTHLY_INTERNAL",
          period_label: reviewPeriod,
          summary_notes: reviewNotes,
        }),
      }),
    onSuccess: () => {
      setMsg("Monthly internal review logged.");
      qc.invalidateQueries({ queryKey: ["portfolio-monitoring", portfolioId] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const refreshMomMut = useMutation({
    mutationFn: () =>
      apiFetch<PortfolioMomentumResponse>(`/portfolios/${portfolioId}/momentum/refresh`, {
        method: "POST",
      }),
    onSuccess: (res) => {
      setMsg(`Momentum scores refreshed (${res.items.length} instruments evaluated).`);
      qc.invalidateQueries({ queryKey: ["portfolio-momentum", portfolioId] });
      if (selectedSignal) {
        const updated = res.items.find((i) => i.instrument_id === selectedSignal.instrument_id);
        if (updated) setSelectedSignal(updated);
      }
      qc.invalidateQueries({ queryKey: ["instrument-momentum-history"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const mon = monQ.data;
  const mom = momQ.data;
  const openAlerts = (mon?.alerts || []).filter((a) => a.status === "OPEN");

  return (
    <div className="space-y-6 mt-6">
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      {openAlerts.length > 0 && (
        <div className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs text-rose-900">
          <div className="font-semibold">
            Review Required: {openAlerts[0].metric_value}% {openAlerts[0].alert_type} Alert
          </div>
          <div className="mt-0.5">{openAlerts[0].message}</div>
        </div>
      )}

      {mon && (
        <Card
          title="Portfolio Risk Monitoring & Drawdown Guardrails"
          subtitle="Tracks high-water mark, drawdown %, 30-day annualized volatility, and benchmark tracking error (zero auto-trading)."
          actions={
            isStaffView ? (
              <button
                type="button"
                disabled={scanMut.isPending}
                onClick={() => scanMut.mutate()}
                className="rounded-lg border border-[var(--border-strong)] bg-white px-3 py-1.5 text-xs font-semibold hover:bg-[var(--bg-subtle)] disabled:opacity-50"
              >
                {scanMut.isPending ? "Scanning..." : "Run Risk Scan"}
              </button>
            ) : null
          }
        >
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 mb-4 text-xs">
            <div className="rounded-lg border border-[var(--border-subtle)] p-3">
              <div className="text-[var(--ink-muted)]">High-Water Mark</div>
              <div className="mt-1 text-base font-semibold tabular-nums">
                {formatINR(mon.high_water_mark_inr)}
              </div>
            </div>
            <div className="rounded-lg border border-[var(--border-subtle)] p-3">
              <div className="text-[var(--ink-muted)]">Current Drawdown</div>
              <div
                className={`mt-1 text-base font-semibold tabular-nums ${
                  Number(mon.current_drawdown_pct) >= Number(mon.review_threshold_pct)
                    ? "text-rose-700"
                    : "text-emerald-700"
                }`}
              >
                {Number(mon.current_drawdown_pct).toFixed(2)}%
              </div>
            </div>
            <div className="rounded-lg border border-[var(--border-subtle)] p-3">
              <div className="text-[var(--ink-muted)]">30d Volatility (Ann.)</div>
              <div className="mt-1 text-base font-semibold tabular-nums">
                {Number(mon.volatility_30d_pct).toFixed(2)}%
              </div>
            </div>
            <div className="rounded-lg border border-[var(--border-subtle)] p-3">
              <div className="text-[var(--ink-muted)]">Benchmark TE</div>
              <div className="mt-1 text-base font-semibold tabular-nums">
                {Number(mon.benchmark_tracking_error_pct).toFixed(2)}%
              </div>
            </div>
          </div>

          {mon.alerts.length > 0 && (
            <div className="space-y-2 mb-4">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ink-muted)]">
                Drawdown & Volatility Alerts
              </div>
              {mon.alerts.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] p-2.5 text-xs"
                >
                  <div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={a.severity} />
                      <StatusBadge status={a.status} />
                      <span className="font-mono font-semibold">{a.alert_type}</span>
                    </div>
                    <div className="mt-1 text-[var(--ink-secondary)]">{a.message}</div>
                  </div>
                  {isStaffView && a.status === "OPEN" && (
                    <button
                      type="button"
                      onClick={() => resolveMut.mutate(a.id)}
                      className="rounded border border-[var(--border-strong)] px-2.5 py-1 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
                    >
                      Resolve Alert
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}

          {isStaffView && (
            <div className="border-t border-[var(--border-subtle)] pt-3">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ink-muted)] mb-2">
                Log Monthly Internal Review (SEBI Quarterly Client Reporting Cadence)
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                <input
                  value={reviewPeriod}
                  onChange={(e) => setReviewPeriod(e.target.value)}
                  className="w-44 rounded border border-[var(--border-strong)] px-2.5 py-1.5"
                />
                <input
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                  className="flex-1 min-w-52 rounded border border-[var(--border-strong)] px-2.5 py-1.5"
                />
                <button
                  type="button"
                  onClick={() => reviewMut.mutate()}
                  className="rounded bg-[var(--accent-primary)] px-3 py-1.5 font-semibold text-white"
                >
                  Log Review
                </button>
              </div>
              {mon.reviews.length > 0 && (
                <div className="mt-3 space-y-1.5 text-xs">
                  {mon.reviews.slice(0, 4).map((r) => (
                    <div
                      key={r.id}
                      className="flex flex-wrap justify-between gap-2 rounded bg-[var(--bg-subtle)] px-2.5 py-1.5"
                    >
                      <span>
                        <strong>{r.period_label}</strong> ({r.review_cadence}) — {r.summary_notes}
                      </span>
                      <span className="text-[var(--ink-muted)]">
                        DD {Number(r.drawdown_pct).toFixed(2)}% · {formatIST(r.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      <Card
        title="Quantitative Momentum Signals (0–100)"
        subtitle={`Threshold: ${mom?.threshold_score ?? 50}/100 · SMA(50/200), MACD(12/26/9), RSI(14), ADX(14), 3M/6M/12M returns. Signals never auto-trade.`}
        actions={
          <button
            type="button"
            disabled={refreshMomMut.isPending}
            onClick={() => refreshMomMut.mutate()}
            className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
          >
            {refreshMomMut.isPending ? "Refreshing..." : "Refresh Momentum"}
          </button>
        }
      >
        <div className="space-y-2.5 text-xs">
          {(mom?.items || []).map((item) => {
            const isWeak =
              item.signal === "EXIT_RECOMMENDED" ||
              item.signal === "WEAK" ||
              item.score < item.threshold_score;
            return (
              <div
                key={item.instrument_id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono font-semibold">{item.instrument_code}</span>
                    <span className="font-medium">{item.instrument_name}</span>
                    <span
                      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                        item.signal === "DATA_UNAVAILABLE"
                          ? "border-slate-200 bg-slate-100 text-slate-700"
                          : isWeak
                            ? "border-rose-200 bg-rose-50 text-rose-800"
                            : "border-emerald-200 bg-emerald-50 text-emerald-800"
                      }`}
                    >
                      Momentum Score: {item.score}/100 ({item.state_label})
                    </span>
                  </div>
                  <div className="mt-1 text-[11px] text-[var(--ink-secondary)]">
                    {item.rationale}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setSelectedSignal(
                        selectedSignal?.instrument_id === item.instrument_id ? null : item
                      )
                    }
                    className="rounded border border-[var(--border-strong)] px-2.5 py-1 text-[11px] font-medium hover:bg-[var(--bg-subtle)]"
                  >
                    {selectedSignal?.instrument_id === item.instrument_id
                      ? "Hide Breakdown"
                      : "Inspect Indicators"}
                  </button>
                  {isStaffView && item.signal === "EXIT_RECOMMENDED" && (
                    <Link
                      to="/ops/portfolios/new"
                      className="rounded bg-rose-700 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-rose-800"
                    >
                      Draft Rebalance Proposal
                    </Link>
                  )}
                </div>
              </div>
            );
          })}
        </div>

        {selectedSignal && (
          <div className="mt-4 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div className="font-semibold">
                {selectedSignal.instrument_code} — Indicator Breakdown ({selectedSignal.score}/100)
              </div>
              <div className="text-[11px] text-[var(--ink-muted)]">
                Computed: {formatIST(selectedSignal.computed_at)}
              </div>
            </div>
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <div className="space-y-1.5">
                {selectedSignal.breakdown.map((b, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between rounded bg-white px-2.5 py-1.5 border border-[var(--border-subtle)]"
                  >
                    <div>
                      <span className="font-semibold">{b.indicator}</span>{" "}
                      <span className="text-[var(--ink-muted)]">({b.value})</span>
                      <div className="text-[11px] text-[var(--ink-secondary)]">{b.note}</div>
                    </div>
                    <span
                      className={`font-mono font-bold ${
                        b.points > 0 ? "text-emerald-700" : "text-slate-500"
                      }`}
                    >
                      +{b.points} pts
                    </span>
                  </div>
                ))}
              </div>
              <div>
                <div className="text-[11px] font-semibold text-[var(--ink-muted)] mb-1">
                  Recent Momentum Score History
                </div>
                <div className="h-44 w-full bg-white rounded border border-[var(--border-subtle)] p-2">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={[...(histQ.data || [])]
                        .reverse()
                        .slice(-10)
                        .map((h, idx) => ({
                          run: `#${idx + 1}`,
                          score: h.score,
                        }))}
                    >
                      <XAxis dataKey="run" tick={{ fontSize: 10 }} />
                      <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey="score" fill="#0d7a5f" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
