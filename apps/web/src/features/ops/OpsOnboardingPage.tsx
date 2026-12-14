import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { apiFetch } from "../../lib/api";
import { Card, ErrorBanner, LoadingState, PageHeader, StatusBadge, SuccessBanner } from "../../components/ui";
import type { ClientItem } from "../../types/api";
import { useState } from "react";

export function OpsOnboardingPage() {
  const qc = useQueryClient();
  const [msg, setMsg] = useState<string | null>(null);
  const clientsQ = useQuery({
    queryKey: ["clients-all"],
    queryFn: () => apiFetch<{ items: ClientItem[] }>("/clients?page_size=50"),
  });

  const verifyMut = useMutation({
    mutationFn: (cid: string) =>
      apiFetch(`/clients/${cid}/kyc/review`, {
        method: "POST",
        body: JSON.stringify({ decision: "VERIFIED", reviewer_notes: "Verified via Ops onboarding queue (demo)." }),
      }),
    onSuccess: () => {
      setMsg("Synthetic KYC verified.");
      qc.invalidateQueries({ queryKey: ["clients-all"] });
    },
  });

  if (clientsQ.isLoading) return <LoadingState />;
  if (clientsQ.error) return <ErrorBanner message={(clientsQ.error as Error).message} />;

  return (
    <div>
      <PageHeader
        title="Onboarding & Synthetic KYC Queue"
        subtitle="Simulated KYC/AML checklist status. Never connects to KRA, CKYC, or Aadhaar."
      />
      {msg && <SuccessBanner message={msg} />}
      <Card title="Client Onboarding Status">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                <th className="py-2 pr-3">Client Code</th>
                <th className="py-2 pr-3">Name</th>
                <th className="py-2 pr-3">Synthetic PAN</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(clientsQ.data?.items || []).map((c) => (
                <tr key={c.id} className="border-b border-[var(--border-subtle)]/60">
                  <td className="py-2.5 pr-3 font-mono">{c.client_code}</td>
                  <td className="py-2.5 pr-3 font-semibold">{c.full_name}</td>
                  <td className="py-2.5 pr-3 font-mono">{c.synthetic_pan}</td>
                  <td className="py-2.5 pr-3"><StatusBadge status={c.onboarding_status} /></td>
                  <td className="py-2.5 flex items-center gap-3">
                    <Link to={`/ops/clients/${c.id}`} className="text-[var(--accent-primary)] font-medium hover:underline">
                      Open Case
                    </Link>
                    {c.onboarding_status !== "ACTIVE" && c.onboarding_status !== "KYC_VERIFIED" && (
                      <button
                        type="button"
                        onClick={() => verifyMut.mutate(c.id)}
                        className="rounded bg-[var(--accent-primary)] px-2.5 py-1 text-[11px] font-semibold text-white"
                      >
                        Verify KYC
                      </button>
                    )}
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
