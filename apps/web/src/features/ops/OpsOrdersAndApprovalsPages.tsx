import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { apiFetch, newIdempotencyKey } from "../../lib/api";
import { formatINR, formatIST, formatUnits } from "../../lib/format";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from "../../components/ui";
import type { ClientInstructionItem, OrderItem } from "../../types/api";

export function OpsApprovalsPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const instrQ = useQuery({
    queryKey: ["instructions"],
    queryFn: () => apiFetch<ClientInstructionItem[]>("/instructions"),
  });

  const convertMut = useMutation({
    mutationFn: (id: string) =>
      apiFetch<OrderItem[]>(`/instructions/${id}/convert-orders`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey("ops-conv"),
      }),
    onSuccess: (orders) => {
      setMsg(`Converted instruction into ${orders.length} simulated order(s).`);
      qc.invalidateQueries({ queryKey: ["instructions"] });
      qc.invalidateQueries({ queryKey: ["orders"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (instrQ.isLoading) return <LoadingState />;
  if (instrQ.error) return <ErrorBanner message={(instrQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Client Approval & Instruction Queue"
        subtitle="Only APPROVED, unexpired, unrevoked client instructions can be converted to simulated orders."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      {!instrQ.data?.length ? (
        <EmptyState title="No client instructions yet" description="Submit a proposal and approve it in the Investor Portal." />
      ) : (
        <Card title="Recorded Client Instructions">
          <div className="space-y-3">
            {instrQ.data.map((instr) => (
              <div
                key={instr.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border-subtle)] p-3.5 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <StatusBadge status={instr.status} />
                    <span className="font-mono text-[11px] text-[var(--ink-muted)]">
                      Hash: {instr.snapshot_hash.slice(0, 18)}...
                    </span>
                  </div>
                  <div className="text-[var(--ink-primary)] font-medium">"{instr.confirmation_text}"</div>
                  <div className="text-[var(--ink-muted)]">
                    Decided: {formatIST(instr.decided_at)} · Expires: {formatIST(instr.expires_at)}
                  </div>
                </div>
                <div>
                  {instr.status === "APPROVED" && !instr.has_orders ? (
                    <button
                      type="button"
                      disabled={convertMut.isPending}
                      onClick={() => {
                        setErr(null);
                        convertMut.mutate(instr.id);
                      }}
                      className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white"
                    >
                      Convert to Simulated Orders
                    </button>
                  ) : instr.has_orders ? (
                    <span className="text-xs font-medium text-emerald-700">Orders Created</span>
                  ) : (
                    <span className="text-xs text-[var(--ink-muted)]">Blocked ({instr.status})</span>
                  )}
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

export function OpsOrdersPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const ordersQ = useQuery({
    queryKey: ["orders"],
    queryFn: () => apiFetch<OrderItem[]>("/orders"),
  });

  const execMut = useMutation({
    mutationFn: ({ id, outcome, ratio }: { id: string; outcome: string; ratio: string }) =>
      apiFetch<OrderItem>(`/orders/${id}/execute`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(`exec-${id}`),
        body: JSON.stringify({ outcome, fill_ratio: ratio }),
      }),
    onSuccess: (o) => {
      setMsg(`Order ${o.order_code} processed as ${o.status} (${o.mock_external_ref}).`);
      qc.invalidateQueries({ queryKey: ["orders"] });
      qc.invalidateQueries({ queryKey: ["dashboard-summary"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  if (ordersQ.isLoading) return <LoadingState />;
  if (ordersQ.error) return <ErrorBanner message={(ordersQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Order Book & Mock Execution Simulator"
        subtitle="Simulates MUTUAL_FUND_RTA_SIMULATOR and ETF_EXCHANGE_SIMULATOR fills deterministically."
      />
      {msg && <SuccessBanner message={msg} />}
      {err && <ErrorBanner message={err} />}

      <Card title="Orders">
        <div className="space-y-3">
          {(ordersQ.data || []).map((o) => (
            <div key={o.id} className="rounded-xl border border-[var(--border-subtle)] p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex items-center gap-2">
                    <Link to={`/ops/orders/${o.id}`} className="font-mono font-bold text-sm text-[var(--accent-primary)] hover:underline">
                      {o.order_code}
                    </Link>
                    <StatusBadge status={o.status} />
                    <span className="font-mono text-[11px] text-[var(--ink-muted)]">{o.execution_channel}</span>
                  </div>
                  <div className="mt-1 text-[var(--ink-secondary)]">
                    <strong>{o.action}</strong> {o.instrument_code} — {o.instrument_name}
                  </div>
                  <div className="mt-1 tabular-nums text-[var(--ink-muted)]">
                    Ordered: {formatINR(o.ordered_amount_inr)} ({formatUnits(o.ordered_units)} units) · Filled:{" "}
                    {formatINR(o.filled_amount_inr)} ({formatUnits(o.filled_units)} units) · Ref:{" "}
                    {o.mock_external_ref || "—"}
                  </div>
                </div>

                {o.status === "CREATED" && (
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => execMut.mutate({ id: o.id, outcome: "EXECUTED", ratio: "1.0" })}
                      className="rounded-lg bg-[var(--accent-primary)] px-3 py-1.5 font-semibold text-white"
                    >
                      Simulate Execute
                    </button>
                    <button
                      type="button"
                      onClick={() => execMut.mutate({ id: o.id, outcome: "PARTIALLY_EXECUTED", ratio: "0.5" })}
                      className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 font-semibold text-amber-900"
                    >
                      Partial (50%)
                    </button>
                    <button
                      type="button"
                      onClick={() => execMut.mutate({ id: o.id, outcome: "FAILED", ratio: "1.0" })}
                      className="rounded-lg border border-rose-300 bg-rose-50 px-3 py-1.5 font-semibold text-rose-800"
                    >
                      Fail
                    </button>
                    <button
                      type="button"
                      onClick={() => execMut.mutate({ id: o.id, outcome: "CANCELLED", ratio: "1.0" })}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 font-semibold text-slate-700"
                    >
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

export function OpsOrderDetailPage() {
  const { id = "" } = useParams();
  const orderQ = useQuery({
    queryKey: ["order", id],
    queryFn: () => apiFetch<OrderItem>(`/orders/${id}`),
  });

  if (orderQ.isLoading) return <LoadingState />;
  if (orderQ.error) return <ErrorBanner message={(orderQ.error as Error).message} />;
  const o = orderQ.data!;

  return (
    <div>
      <PageHeader
        title={`${o.order_code} — ${o.instrument_code}`}
        subtitle={`${o.action} · ${o.execution_channel} · Instruction ID: ${o.client_instruction_id}`}
        actions={<StatusBadge status={o.status} />}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card title="Order Lifecycle Timeline">
          <div className="space-y-3 text-xs">
            {o.events.map((ev) => (
              <div key={ev.id} className="rounded-lg border border-[var(--border-subtle)] p-3">
                <div className="flex justify-between font-semibold">
                  <span>{ev.previous_status} → {ev.new_status}</span>
                  <span className="text-[var(--ink-muted)]">{formatIST(ev.created_at)}</span>
                </div>
                <div className="mt-1 text-[var(--ink-secondary)]">{ev.message}</div>
              </div>
            ))}
          </div>
        </Card>

        <Card title="Simulated Execution Fills">
          {!o.executions.length ? (
            <EmptyState title="No executions recorded yet" description="Execute or cancel this order from Orders & Simulator." />
          ) : (
            <div className="space-y-3 text-xs">
              {o.executions.map((ex) => (
                <div key={ex.id} className="rounded-lg border border-[var(--border-subtle)] p-3 space-y-1">
                  <div className="flex justify-between">
                    <span className="font-mono font-semibold">{ex.external_ref}</span>
                    <StatusBadge status={ex.status} />
                  </div>
                  <div className="tabular-nums">
                    Filled: {formatUnits(ex.filled_units)} units @ {formatINR(ex.fill_price_inr)} ={" "}
                    <strong>{formatINR(ex.fill_amount_inr)}</strong>
                  </div>
                  <div className="text-[var(--ink-muted)]">{ex.notes} · {formatIST(ex.executed_at)}</div>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
