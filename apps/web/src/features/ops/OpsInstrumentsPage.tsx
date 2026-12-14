import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../lib/api";
import { formatINR, formatIST } from "../../lib/format";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type { InstrumentItem } from "../../types/api";

export function OpsInstrumentsPage() {
  const qc = useQueryClient();
  const [priceDrafts, setPriceDrafts] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const instQ = useQuery({
    queryKey: ["instruments"],
    queryFn: () => apiFetch<InstrumentItem[]>("/instruments"),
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
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (instQ.isLoading) return <LoadingState />;
  if (instQ.error) return <ErrorBanner message={(instQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Synthetic Instrument Catalogue (DEMO-*)"
        subtitle="Direct Mutual Funds, Index Funds, and ETFs only. SIF instruments are disabled in MVP scope."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <Card title="Permissible Universe">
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
