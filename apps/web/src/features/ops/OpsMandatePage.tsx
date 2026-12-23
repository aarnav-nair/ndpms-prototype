import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST } from "../../lib/format";
import { RiskQuestionnaireCard } from "../../components/RiskQuestionnaireCard";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type { ClientDetail, MandateVersion } from "../../types/api";

export function OpsMandatePage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [minInv, setMinInv] = useState("2500000");
  const [maxSingle, setMaxSingle] = useState("50");
  const [maxAssoc, setMaxAssoc] = useState("25");
  const [score, setScore] = useState("65");
  const [riskCat, setRiskCat] = useState("MODERATE");
  const [objective, setObjective] = useState("Long-term index wealth compounding (Demo)");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const clientQ = useQuery({
    queryKey: ["client", id],
    queryFn: () => apiFetch<ClientDetail>(`/clients/${id}`),
  });
  const mandatesQ = useQuery({
    queryKey: ["mandates", id],
    queryFn: () => apiFetch<MandateVersion[]>(`/clients/${id}/mandates`),
  });

  const rpMut = useMutation({
    mutationFn: () =>
      apiFetch(`/clients/${id}/risk-profile`, {
        method: "POST",
        body: JSON.stringify({
          score: Number(score),
          risk_category: riskCat,
          horizon_years: 7,
          investment_objective: objective,
        }),
      }),
    onSuccess: () => {
      setMsg("Risk profile saved.");
      qc.invalidateQueries({ queryKey: ["client", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const mandateMut = useMutation({
    mutationFn: () =>
      apiFetch(`/clients/${id}/mandates`, {
        method: "POST",
        body: JSON.stringify({
          min_investment_inr: minInv,
          max_single_instrument_pct: maxSingle,
          max_associate_amc_pct: maxAssoc,
        }),
      }),
    onSuccess: () => {
      setMsg("New immutable MandateVersion activated (prior versions superseded).");
      qc.invalidateQueries({ queryKey: ["mandates", id] });
      qc.invalidateQueries({ queryKey: ["client", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (clientQ.isLoading) return <LoadingState />;
  if (clientQ.error) return <ErrorBanner message={(clientQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title={`Risk Profile & Mandate — ${clientQ.data?.full_name}`}
        subtitle="Non-discretionary PER_ORDER approval mandate and client risk parameters."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Record / Update Risk Profile">
          <div className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block font-medium text-[var(--ink-secondary)]">Score (1-100)</label>
                <input
                  type="number"
                  value={score}
                  onChange={(e) => setScore(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block font-medium text-[var(--ink-secondary)]">Category</label>
                <select
                  value={riskCat}
                  onChange={(e) => setRiskCat(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
                >
                  <option value="CONSERVATIVE">CONSERVATIVE</option>
                  <option value="MODERATE">MODERATE</option>
                  <option value="GROWTH">GROWTH</option>
                </select>
              </div>
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Investment Objective</label>
              <input
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <button
              type="button"
              onClick={() => rpMut.mutate()}
              className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
            >
              Save Risk Profile
            </button>
          </div>
        </Card>

        <Card title="Issue New Mandate Version (PER_ORDER)">
          <div className="grid grid-cols-3 gap-3 text-xs">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Min Investment (INR)</label>
              <input
                value={minInv}
                onChange={(e) => setMinInv(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-2.5 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Max Single %</label>
              <input
                value={maxSingle}
                onChange={(e) => setMaxSingle(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-2.5 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">Associate AMC Cap %</label>
              <input
                value={maxAssoc}
                onChange={(e) => setMaxAssoc(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-2.5 py-2 text-sm tabular-nums"
              />
            </div>
          </div>
          <button
            type="button"
            onClick={() => mandateMut.mutate()}
            className="mt-4 rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white"
          >
            Create Mandate Version
          </button>
        </Card>
      </div>

      <div className="mt-6">
        <RiskQuestionnaireCard clientId={id} client={clientQ.data} />
      </div>

      <Card title="Mandate Version History" className="mt-6">
        <div className="space-y-2 text-xs">
          {(mandatesQ.data || []).map((m) => (
            <div key={m.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--border-subtle)] p-3">
              <div>
                <span className="font-semibold">Version {m.version_no}</span> · Mode: <code>{m.approval_mode}</code> ·
                Min: <span className="tabular-nums">{formatINR(m.min_investment_inr)}</span> · Max Single:{" "}
                {m.max_single_instrument_pct}% · Assoc Cap: {m.max_associate_amc_pct}%
              </div>
              <div className="flex items-center gap-3">
                <span className="text-[var(--ink-muted)]">{formatIST(m.created_at)}</span>
                <StatusBadge status={m.status} />
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
