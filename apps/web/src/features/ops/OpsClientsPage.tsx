import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { formatIST } from "../../lib/format";
import {
  Card,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  StatusBadge,
  SuccessBanner,
} from "../../components/ui";
import type { ClientItem } from "../../types/api";

export function OpsClientsPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [city, setCity] = useState("Mumbai (Demo)");
  const [pan, setPan] = useState("DEMOP8888X");
  const [feedback, setFeedback] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const clientsQ = useQuery({
    queryKey: ["clients", search],
    queryFn: () =>
      apiFetch<{ items: ClientItem[]; total: number }>(
        `/clients?search=${encodeURIComponent(search)}`
      ),
  });

  const createMut = useMutation({
    mutationFn: () =>
      apiFetch("/clients", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName,
          email,
          city,
          synthetic_pan: pan,
        }),
      }),
    onSuccess: () => {
      setFeedback("Synthetic client invited with default DemoUser@2026! login.");
      setShowCreate(false);
      setFullName("");
      setEmail("");
      qc.invalidateQueries({ queryKey: ["clients"] });
    },
    onError: (e: Error) => setErr(e.message),
  });

  return (
    <div>
      <PageHeader
        title="Client Directory"
        subtitle="Segregated client-wise records (synthetic demo identities only)."
        actions={
          <button
            type="button"
            onClick={() => setShowCreate((s) => !s)}
            className="rounded-lg bg-[var(--accent-primary)] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[var(--accent-primary-hover)]"
          >
            {showCreate ? "Close Form" : "Invite Synthetic Client"}
          </button>
        }
      />

      {feedback && <SuccessBanner message={feedback} />}
      {err && <ErrorBanner message={err} />}

      {showCreate && (
        <Card title="Invite New Synthetic Investor" className="mb-6">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <label className="block text-xs font-medium text-[var(--ink-secondary)]">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Neha Kapoor (Demo)"
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[var(--ink-secondary)]">Demo Email</label>
              <input
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="neha.kapoor@demo-investor.local"
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[var(--ink-secondary)]">Synthetic PAN</label>
              <input
                value={pan}
                onChange={(e) => setPan(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm font-mono"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-[var(--ink-secondary)]">City (Demo)</label>
              <input
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="mt-1 w-full rounded-lg border border-[var(--border-strong)] px-3 py-2 text-sm"
              />
            </div>
          </div>
          <div className="mt-4 flex justify-end">
            <button
              type="button"
              disabled={createMut.isPending || !fullName || !email}
              onClick={() => {
                setErr(null);
                createMut.mutate();
              }}
              className="rounded-lg bg-[var(--accent-primary)] px-4 py-2 text-xs font-semibold text-white disabled:opacity-50"
            >
              {createMut.isPending ? "Creating..." : "Create Synthetic Client"}
            </button>
          </div>
        </Card>
      )}

      <Card
        title="Clients"
        actions={
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or code..."
            className="rounded-lg border border-[var(--border-strong)] px-3 py-1.5 text-xs"
          />
        }
      >
        {clientsQ.isLoading ? (
          <LoadingState />
        ) : clientsQ.error ? (
          <ErrorBanner message={(clientsQ.error as Error).message} />
        ) : !clientsQ.data?.items.length ? (
          <EmptyState title="No clients matched" description="Adjust your search filter or invite a synthetic client." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3">Code</th>
                  <th className="py-2 pr-3">Client Name</th>
                  <th className="py-2 pr-3">Synthetic PAN</th>
                  <th className="py-2 pr-3">City</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Created</th>
                  <th className="py-2">Actions</th>
                </tr>
              </thead>
              <tbody>
                {clientsQ.data.items.map((c) => (
                  <tr key={c.id} className="border-b border-[var(--border-subtle)]/60">
                    <td className="py-2.5 pr-3 font-mono font-medium">{c.client_code}</td>
                    <td className="py-2.5 pr-3 font-semibold">{c.full_name}</td>
                    <td className="py-2.5 pr-3 font-mono text-[var(--ink-muted)]">{c.synthetic_pan}</td>
                    <td className="py-2.5 pr-3">{c.city}</td>
                    <td className="py-2.5 pr-3">
                      <StatusBadge status={c.onboarding_status} />
                    </td>
                    <td className="py-2.5 pr-3 text-[var(--ink-muted)]">{formatIST(c.created_at)}</td>
                    <td className="py-2.5 space-x-3">
                      <Link to={`/ops/clients/${c.id}`} className="font-medium text-[var(--accent-primary)] hover:underline">
                        Detail
                      </Link>
                      <Link to={`/ops/clients/${c.id}/mandate`} className="font-medium text-[var(--ink-secondary)] hover:underline">
                        Mandate
                      </Link>
                    </td>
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
