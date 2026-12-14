import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST } from "../../lib/format";
import {
  Card,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from "../../components/ui";
import type { ClientDetail, PortfolioItem } from "../../types/api";

export function OpsClientDetailPage() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const [depositAmt, setDepositAmt] = useState("500000");
  const [selectedPort, setSelectedPort] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const clientQ = useQuery({
    queryKey: ["client", id],
    queryFn: () => apiFetch<ClientDetail>(`/clients/${id}`),
  });
  const portsQ = useQuery({
    queryKey: ["portfolios"],
    queryFn: () => apiFetch<PortfolioItem[]>("/portfolios"),
  });

  const reviewKycMut = useMutation({
    mutationFn: (decision: "VERIFIED" | "REJECTED") =>
      apiFetch(`/clients/${id}/kyc/review`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          reviewer_notes: `Ops synthetic KYC ${decision.toLowerCase()} in local demo.`,
        }),
      }),
    onSuccess: () => {
      setMsg("Synthetic KYC status updated.");
      qc.invalidateQueries({ queryKey: ["client", id] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  const depositMut = useMutation({
    mutationFn: () =>
      apiFetch(`/clients/${id}/cash-deposits`, {
        method: "POST",
        body: JSON.stringify({
          portfolio_id: selectedPort || clientPorts[0]?.id,
          amount_inr: depositAmt,
          description: "Synthetic ops bank funding",
        }),
      }),
    onSuccess: () => {
      setMsg("Synthetic cash deposit recorded in segregated client ledger.");
      qc.invalidateQueries({ queryKey: ["portfolios"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (clientQ.isLoading) return <LoadingState />;
  if (clientQ.error) return <ErrorBanner message={(clientQ.error as Error).message} />;
  const c = clientQ.data!;
  const clientPorts = (portsQ.data || []).filter((p) => p.client_id === c.id);

  return (
    <div>
      <PageHeader
        title={`${c.full_name} (${c.client_code})`}
        subtitle={`Synthetic PAN: ${c.synthetic_pan} · ${c.city} · Created ${formatIST(c.created_at)}`}
        actions={
          <Link
            to={`/ops/clients/${c.id}/mandate`}
            className="rounded-lg border border-[var(--border-strong)] bg-white px-3.5 py-2 text-xs font-semibold hover:bg-[var(--bg-subtle)]"
          >
            Risk Profile & Mandate
          </Link>
        }
      />

      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card title="Onboarding & Synthetic KYC">
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Onboarding Status</span>
              <StatusBadge status={c.onboarding_status} />
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">KYC Case</span>
              <StatusBadge status={c.latest_kyc?.status || "NOT_STARTED"} />
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Agreements Accepted</span>
              <span className="font-medium">
                {c.agreements_accepted_count} / {c.agreements_required_count}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Email</span>
              <span>{c.email || "—"}</span>
            </div>
          </div>

          {c.latest_kyc && c.latest_kyc.status !== "VERIFIED" && (
            <div className="mt-4 flex gap-2">
              <button
                type="button"
                onClick={() => reviewKycMut.mutate("VERIFIED")}
                className="flex-1 rounded-lg bg-[var(--accent-primary)] px-3 py-2 text-xs font-semibold text-white"
              >
                Verify Synthetic KYC
              </button>
              <button
                type="button"
                onClick={() => reviewKycMut.mutate("REJECTED")}
                className="rounded-lg border border-rose-300 px-3 py-2 text-xs font-semibold text-rose-700"
              >
                Reject
              </button>
            </div>
          )}
        </Card>

        <Card title="Risk Profile & Active Mandate">
          <div className="space-y-2 text-xs">
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Risk Category</span>
              <span className="font-semibold">{c.latest_risk_profile?.risk_category || "Not Assessed"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Mandate Version</span>
              <span className="font-semibold">
                {c.active_mandate ? `v${c.active_mandate.version_no} (${c.active_mandate.approval_mode})` : "None"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Min Investment Rule</span>
              <span className="tabular-nums">
                {c.active_mandate ? formatINR(c.active_mandate.min_investment_inr) : "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[var(--ink-muted)]">Associate AMC Cap</span>
              <span className="tabular-nums">
                {c.active_mandate ? `${c.active_mandate.max_associate_amc_pct}%` : "—"}
              </span>
            </div>
          </div>
        </Card>

        <Card title="Segregated Client Portfolios">
          {clientPorts.length === 0 ? (
            <p className="text-xs text-[var(--ink-secondary)]">No portfolio created yet.</p>
          ) : (
            <div className="space-y-2">
              {clientPorts.map((p) => (
                <div key={p.id} className="rounded-lg border border-[var(--border-subtle)] p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <Link to={`/ops/portfolios/${p.id}/holdings`} className="font-semibold text-[var(--accent-primary)] hover:underline">
                      {p.portfolio_code}
                    </Link>
                    <span className="tabular-nums font-medium">{formatINR(p.initial_investment_inr)}</span>
                  </div>
                  <div className="text-[var(--ink-muted)]">{p.name}</div>
                </div>
              ))}
              <div className="pt-2 border-t border-[var(--border-subtle)] flex gap-2">
                <input
                  value={depositAmt}
                  onChange={(e) => setDepositAmt(e.target.value)}
                  className="w-28 rounded-lg border border-[var(--border-strong)] px-2 py-1 text-xs tabular-nums"
                  aria-label="Synthetic deposit amount INR"
                />
                {clientPorts.length > 1 && (
                  <select
                    value={selectedPort || clientPorts[0].id}
                    onChange={(e) => setSelectedPort(e.target.value)}
                    className="rounded-lg border border-[var(--border-strong)] px-2 py-1 text-xs"
                  >
                    {clientPorts.map((p) => (
                      <option key={p.id} value={p.id}>{p.portfolio_code}</option>
                    ))}
                  </select>
                )}
                <button
                  type="button"
                  onClick={() => depositMut.mutate()}
                  className="rounded-lg bg-[var(--accent-primary)] px-3 py-1 text-xs font-semibold text-white"
                >
                  + Demo Cash
                </button>
              </div>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
