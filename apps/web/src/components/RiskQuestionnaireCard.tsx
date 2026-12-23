import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "../lib/api";
import { formatINR, formatIST } from "../lib/format";
import { Card, ErrorBanner, StatusBadge, SuccessBanner } from "./ui";
import type { ClientDetail, RiskProfile, RiskProfileAssessment } from "../types/api";

const GOAL_OPTIONS = [
  { id: "CAPITAL_PRESERVATION", label: "Capital Preservation" },
  { id: "INCOME", label: "Regular Income" },
  { id: "BALANCED_GROWTH", label: "Balanced Growth" },
  { id: "WEALTH_GROWTH", label: "Long-Term Wealth Growth" },
];

export function RiskQuestionnaireCard({
  clientId,
  client,
}: {
  clientId: string;
  client?: ClientDetail;
}) {
  const qc = useQueryClient();
  const [goals, setGoals] = useState<string[]>(["CAPITAL_PRESERVATION", "BALANCED_GROWTH"]);
  const [horizonYears, setHorizonYears] = useState("5");
  const [liquidityNeed, setLiquidityNeed] = useState<"LOW" | "MODERATE" | "HIGH">("MODERATE");
  const [monthlyIncome, setMonthlyIncome] = useState("250000");
  const [monthlyExpense, setMonthlyExpense] = useState("110000");
  const [existingAssets, setExistingAssets] = useState("6000000");
  const [liabilities, setLiabilities] = useState("1000000");
  const [emergencyMonths, setEmergencyMonths] = useState("6");
  const [lossTolerance, setLossTolerance] = useState("10");
  const [experienceYears, setExperienceYears] = useState("3");
  const [fixedIncomeDominant, setFixedIncomeDominant] = useState(false);
  const [objective, setObjective] = useState(
    "Risk-controlled wealth accumulation via Direct MF & ETFs"
  );
  const [assessmentResult, setAssessmentResult] = useState<RiskProfileAssessment | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const historyQ = useQuery({
    queryKey: ["risk-profile-history", clientId],
    enabled: Boolean(clientId),
    queryFn: () => apiFetch<RiskProfile[]>(`/clients/${clientId}/profile-history`),
  });

  const submitMut = useMutation({
    mutationFn: () =>
      apiFetch<RiskProfileAssessment>(`/clients/${clientId}/profile`, {
        method: "POST",
        body: JSON.stringify({
          goals: goals.length ? goals : ["BALANCED_GROWTH"],
          horizon_years: Number(horizonYears) || 1,
          liquidity_need: liquidityNeed,
          monthly_income_inr: monthlyIncome || "0",
          monthly_expense_inr: monthlyExpense || "0",
          existing_assets_inr: existingAssets || "0",
          liabilities_inr: liabilities || "0",
          emergency_fund_months: Number(emergencyMonths) || 0,
          loss_tolerance_pct: lossTolerance || "10",
          experience_years: Number(experienceYears) || 0,
          investment_objective: objective,
          fixed_income_dominant: fixedIncomeDominant,
        }),
      }),
    onSuccess: (res) => {
      setErr(null);
      setAssessmentResult(res);
      qc.invalidateQueries({ queryKey: ["client", clientId] });
      qc.invalidateQueries({ queryKey: ["risk-profile-history", clientId] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const latest = client?.latest_risk_profile;
  const capacityScore =
    assessmentResult?.risk_capacity_score ?? latest?.risk_capacity_score ?? 50;
  const appetiteScore =
    assessmentResult?.risk_appetite_score ?? latest?.risk_appetite_score ?? 50;
  const chartData = [
    { metric: "Risk Capacity", score: capacityScore },
    { metric: "Risk Appetite", score: appetiteScore },
    { metric: "Composite", score: assessmentResult?.score ?? latest?.score ?? 50 },
  ];

  const toggleGoal = (goalId: string) => {
    setGoals((prev) =>
      prev.includes(goalId) ? prev.filter((g) => g !== goalId) : [...prev, goalId]
    );
  };

  return (
    <div className="space-y-6">
      {(latest || assessmentResult) && (
        <Card
          title="Current Risk Profile & Suitability Guardrails"
          subtitle="Non-discretionary suitability limits enforced on portfolio construction & proposals"
          actions={
            <StatusBadge
              status={assessmentResult?.risk_category || latest?.risk_category || "MODERATE"}
            />
          }
        >
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--ink-muted)]">Profile Archetype</span>
                <span className="font-semibold">
                  {assessmentResult?.risk_category || latest?.risk_category}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-muted)]">Time Horizon</span>
                <span className="font-semibold">
                  {assessmentResult?.horizon_years ?? latest?.horizon_years} years
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-muted)]">Illustrative Return Band</span>
                <span className="font-semibold text-[var(--accent-primary)]">
                  {assessmentResult?.expected_return_range ||
                    latest?.expected_return_range ||
                    "5-7% p.a. (illustrative)"}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-muted)]">Equity Allocation Ceiling</span>
                <span className="font-mono font-bold">
                  &le; {assessmentResult?.max_equity_pct || latest?.max_equity_pct || "60.00"}%
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-muted)]">Tactical Momentum ETF Cap</span>
                <span className="font-mono font-bold">
                  &le; {assessmentResult?.max_tactical_etf_pct || latest?.max_tactical_etf_pct || "10.00"}%
                </span>
              </div>
              <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-subtle)] p-2.5 text-[11px] text-[var(--ink-secondary)]">
                {assessmentResult?.guardrail_notes ||
                  latest?.guardrail_notes ||
                  "Prototype assumption: scenario ranges are not guaranteed returns."}
              </div>
              {assessmentResult?.warnings?.length ? (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900">
                  {assessmentResult.warnings.map((w, idx) => (
                    <div key={idx}>• {w}</div>
                  ))}
                </div>
              ) : null}
            </div>
            <div className="h-44 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis dataKey="metric" tick={{ fontSize: 11, fill: "#475569" }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#475569" }} />
                  <Tooltip />
                  <Bar dataKey="score" fill="#0d7a5f" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </Card>
      )}

      <Card
        title="Client Risk Profiling Questionnaire"
        subtitle="Captures horizon, liquidity, net worth, emergency reserves, and loss tolerance"
      >
        {assessmentResult && (
          <SuccessBanner
            message={`Profile computed: ${assessmentResult.risk_category} (Score ${assessmentResult.score}/100, Equity Cap ${assessmentResult.max_equity_pct}%).`}
          />
        )}
        {err && <ErrorBanner message={err} />}

        <div className="space-y-4 text-xs">
          <div>
            <span className="block font-medium text-[var(--ink-secondary)] mb-1.5">
              Investment Goals
            </span>
            <div className="flex flex-wrap gap-3">
              {GOAL_OPTIONS.map((g) => (
                <label key={g.id} className="inline-flex items-center gap-1.5 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={goals.includes(g.id)}
                    onChange={() => toggleGoal(g.id)}
                    className="accent-[var(--accent-primary)]"
                  />
                  <span>{g.label}</span>
                </label>
              ))}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Time Horizon (Years)
              </label>
              <input
                type="number"
                min="1"
                max="50"
                value={horizonYears}
                onChange={(e) => setHorizonYears(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Liquidity Need
              </label>
              <select
                value={liquidityNeed}
                onChange={(e) => setLiquidityNeed(e.target.value as "LOW" | "MODERATE" | "HIGH")}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              >
                <option value="LOW">LOW (Long lock-in OK)</option>
                <option value="MODERATE">MODERATE</option>
                <option value="HIGH">HIGH (Frequent withdrawals)</option>
              </select>
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Loss Tolerance (%)
              </label>
              <input
                type="number"
                min="0"
                max="100"
                value={lossTolerance}
                onChange={(e) => setLossTolerance(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Monthly Income (INR)
              </label>
              <input
                type="number"
                value={monthlyIncome}
                onChange={(e) => setMonthlyIncome(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Monthly Expenses (INR)
              </label>
              <input
                type="number"
                value={monthlyExpense}
                onChange={(e) => setMonthlyExpense(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Emergency Fund (Months)
              </label>
              <input
                type="number"
                value={emergencyMonths}
                onChange={(e) => setEmergencyMonths(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Existing Assets (INR)
              </label>
              <input
                type="number"
                value={existingAssets}
                onChange={(e) => setExistingAssets(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Liabilities (INR)
              </label>
              <input
                type="number"
                value={liabilities}
                onChange={(e) => setLiabilities(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Investing Experience (Years)
              </label>
              <input
                type="number"
                value={experienceYears}
                onChange={(e) => setExperienceYears(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm tabular-nums"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label className="block font-medium text-[var(--ink-secondary)]">
                Investment Objective
              </label>
              <input
                value={objective}
                onChange={(e) => setObjective(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <div className="flex items-end pb-2">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={fixedIncomeDominant}
                  onChange={(e) => setFixedIncomeDominant(e.target.checked)}
                  className="accent-[var(--accent-primary)]"
                />
                <span>Income is fixed/pension-dominant (cap risk conservatively)</span>
              </label>
            </div>
          </div>

          <button
            type="button"
            disabled={submitMut.isPending}
            onClick={() => submitMut.mutate()}
            className="rounded-lg bg-[var(--accent-primary)] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[var(--accent-primary-hover)] disabled:opacity-50"
          >
            {submitMut.isPending ? "Calculating Profile..." : "Compute & Save Risk Profile"}
          </button>
        </div>

        {historyQ.data && historyQ.data.length > 0 && (
          <div className="mt-5 border-t border-[var(--border-subtle)] pt-3">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-[var(--ink-muted)] mb-2">
              Assessment History
            </div>
            <div className="space-y-1.5 text-xs">
              {historyQ.data.slice(0, 5).map((h) => (
                <div
                  key={h.id}
                  className="flex flex-wrap justify-between gap-2 rounded border border-[var(--border-subtle)] px-2.5 py-1.5"
                >
                  <span>
                    <strong>{h.risk_category}</strong> · Score {h.score}/100 · Horizon {h.horizon_years}y · Equity Cap{" "}
                    {h.max_equity_pct || "60"}%
                  </span>
                  <span className="text-[var(--ink-muted)]">
                    Assets {formatINR(h.existing_assets_inr || "0")} · {formatIST(h.assessed_at)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Card>
    </div>
  );
}
