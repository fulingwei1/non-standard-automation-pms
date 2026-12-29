/**
 * Acceptance compliance dashboard:
 * timeline anti-backdating, cutoff risk, hash verify, conditional retention.
 */
import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  CheckCircle,
  Download,
  FileSearch,
  Lock,
  RefreshCw,
  ShieldCheck,
  Unlock,
} from "lucide-react";
import { PageHeader } from "../components/layout";
import { Button } from "../components/ui/button";
import {
  acceptanceComplianceApi,
  type AuditLog,
  type ConditionalRelease,
  type DashboardSummary,
  type Evidence,
} from "../api/acceptanceCompliance";

function StatCard({
  title,
  value,
  subtitle,
  tone = "default",
}: {
  title: string;
  value: string | number;
  subtitle?: string;
  tone?: "default" | "warn" | "ok";
}) {
  const toneClass =
    tone === "warn"
      ? "border-amber-500/30 text-amber-300"
      : tone === "ok"
        ? "border-emerald-500/30 text-emerald-300"
        : "border-white/5 text-text-primary";
  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      className={`rounded-xl border bg-surface-200 p-4 ${toneClass}`}
    >
      <p className="mb-1 text-sm text-text-secondary">{title}</p>
      <p className="text-2xl font-semibold">{value}</p>
      {subtitle ? <p className="mt-1 text-xs text-text-muted">{subtitle}</p> : null}
    </motion.div>
  );
}

function RiskBadge({ flag }: { flag?: string | null }) {
  if (!flag) {
    return <span className="text-xs text-emerald-400">OK</span>;
  }
  return (
    <span className="inline-flex items-center gap-1 rounded bg-amber-500/20 px-2 py-0.5 text-xs text-amber-300">
      <AlertTriangle className="h-3 w-3" />
      {flag}
    </span>
  );
}

export default function AcceptanceCompliancePage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [evidences, setEvidences] = useState<Evidence[]>([]);
  const [releases, setReleases] = useState<ConditionalRelease[]>([]);
  const [audits, setAudits] = useState<AuditLog[]>([]);
  const [verifyMsg, setVerifyMsg] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dash, ev, rel, logs] = await Promise.all([
        acceptanceComplianceApi.getDashboard(),
        acceptanceComplianceApi.listEvidences({ page: 1, page_size: 50 }),
        acceptanceComplianceApi.listReleases({ page: 1, page_size: 50 }),
        acceptanceComplianceApi.listAuditLogs({ page: 1, page_size: 30 }),
      ]);
      setSummary(dash);
      setEvidences(ev.items || []);
      setReleases(rel.items || []);
      setAudits(logs.items || []);
    } catch (err: unknown) {
      const message =
        (err as { response?: { data?: { detail?: string } }; message?: string })
          ?.response?.data?.detail ||
        (err as { message?: string })?.message ||
        "Failed to load acceptance compliance data";
      setError(typeof message === "string" ? message : "Load failed");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleExport = async (format: "json" | "csv") => {
    try {
      const blob = await acceptanceComplianceApi.exportCutoff(format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `acceptance_cutoff_worksheet.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      setError((err as { message?: string })?.message || "Export failed");
    }
  };

  const handleVerify = async (id: number, sha?: string | null) => {
    try {
      const result = await acceptanceComplianceApi.verifyEvidence(
        id,
        sha ? { expected_sha256: sha } : undefined,
      );
      setVerifyMsg(result.message);
      await load();
    } catch (err: unknown) {
      setVerifyMsg((err as { message?: string })?.message || "Verify failed");
    }
  };

  const closeItem = async (itemId: number) => {
    try {
      await acceptanceComplianceApi.updateItem(itemId, { status: "CLOSED" });
      await load();
    } catch (err: unknown) {
      setError((err as { message?: string })?.message || "Update item failed");
    }
  };

  return (
    <div className="min-h-screen bg-surface-50">
      <PageHeader
        title="Acceptance Compliance"
        subtitle="Anti-backdating timeline, cutoff risk, stamped hash, conditional retention"
        icon={<ShieldCheck className="h-6 w-6" />}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" className="gap-2" onClick={() => load()}>
              <RefreshCw className="h-4 w-4" /> Refresh
            </Button>
            <Button variant="outline" className="gap-2" onClick={() => handleExport("csv")}>
              <Download className="h-4 w-4" /> Export CSV
            </Button>
            <Button className="gap-2" onClick={() => handleExport("json")}>
              <Download className="h-4 w-4" /> Export JSON
            </Button>
          </div>
        }
      />

      <main className="container mx-auto max-w-7xl space-y-6 px-4 py-6">
        {error ? (
          <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-300">
            {error}
          </div>
        ) : null}
        {verifyMsg ? (
          <div className="rounded-lg border border-white/10 bg-surface-200 px-4 py-3 text-sm text-text-primary">
            {verifyMsg}
          </div>
        ) : null}

        {loading ? (
          <p className="text-text-secondary">Loading…</p>
        ) : (
          <>
            <section className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatCard title="Evidence records" value={summary?.evidence_total ?? 0} />
              <StatCard
                title="Cutoff risk"
                value={summary?.cutoff_risk_count ?? 0}
                tone={(summary?.cutoff_risk_count || 0) > 0 ? "warn" : "ok"}
                subtitle="CUTOFF_RISK_WARNING"
              />
              <StatCard
                title="Withheld retention"
                value={summary?.withheld_count ?? 0}
                subtitle={`${summary?.open_blocking_items ?? 0} open blocking items`}
              />
              <StatCard
                title="Ready for release"
                value={summary?.ready_for_release_count ?? 0}
                tone="ok"
              />
            </section>

            <section className="rounded-xl border border-white/5 bg-surface-200 p-4">
              <div className="mb-3 flex items-center gap-2">
                <FileSearch className="h-4 w-4 text-text-secondary" />
                <h2 className="text-lg font-medium text-text-primary">
                  Timeline & stamped hash
                </h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[720px] text-left text-sm">
                  <thead className="text-text-muted">
                    <tr>
                      <th className="px-2 py-2">Order</th>
                      <th className="px-2 py-2">Ship → Sign → SAT → Accept</th>
                      <th className="px-2 py-2">Uploaded</th>
                      <th className="px-2 py-2">Risk</th>
                      <th className="px-2 py-2">SHA-256</th>
                      <th className="px-2 py-2">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {evidences.map((row) => (
                      <tr key={row.id} className="border-t border-white/5 text-text-primary">
                        <td className="px-2 py-2">
                          {row.order_no || `#${row.acceptance_order_id}`}
                        </td>
                        <td className="px-2 py-2 text-xs text-text-secondary">
                          {[
                            row.shipped_at,
                            row.logistics_signed_at,
                            row.sat_completed_at || "-",
                            row.customer_accepted_at,
                          ].join(" → ")}
                        </td>
                        <td className="px-2 py-2 text-xs">
                          {row.uploaded_at?.slice(0, 19) || "-"}
                          {row.cutoff_delay_days != null
                            ? ` (+${row.cutoff_delay_days}d)`
                            : ""}
                        </td>
                        <td className="px-2 py-2">
                          <RiskBadge flag={row.risk_flag} />
                        </td>
                        <td className="px-2 py-2 font-mono text-xs">
                          {row.document_sha256
                            ? `${row.document_sha256.slice(0, 12)}…`
                            : "-"}
                        </td>
                        <td className="px-2 py-2">
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={!row.document_sha256}
                            onClick={() => handleVerify(row.id, row.document_sha256)}
                          >
                            Verify
                          </Button>
                        </td>
                      </tr>
                    ))}
                    {evidences.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-2 py-6 text-center text-text-muted">
                          No evidence records
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="rounded-xl border border-white/5 bg-surface-200 p-4">
              <div className="mb-3 flex items-center gap-2">
                <Lock className="h-4 w-4 text-text-secondary" />
                <h2 className="text-lg font-medium text-text-primary">
                  Conditional acceptance & retention unlock
                </h2>
              </div>
              <div className="space-y-4">
                {releases.map((rel) => (
                  <div
                    key={rel.id}
                    className="rounded-lg border border-white/5 bg-surface-300/40 p-3"
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-medium text-text-primary">
                          Order #{rel.acceptance_order_id} · {rel.acceptance_mode}
                        </p>
                        <p className="text-xs text-text-secondary">
                          Withheld {String(rel.withheld_amount)} · status {rel.release_status}
                          {rel.open_blocking_count > 0
                            ? ` · ${rel.open_blocking_count} blocking open`
                            : ""}
                        </p>
                      </div>
                      {rel.release_status === "READY_FOR_RELEASE" ? (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                          <Unlock className="h-3 w-3" /> Ready for collection / release
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-amber-300">
                          <Lock className="h-3 w-3" /> Retention locked
                        </span>
                      )}
                    </div>
                    <ul className="space-y-2">
                      {(rel.items || []).map((item) => (
                        <li
                          key={item.id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded border border-white/5 px-3 py-2 text-sm"
                        >
                          <div>
                            <p className="text-text-primary">
                              {item.title}
                              {item.is_blocking ? " (blocking)" : ""}
                            </p>
                            <p className="text-xs text-text-muted">
                              {item.owner_name || "Unassigned"} · {item.status}
                              {item.due_date ? ` · due ${item.due_date}` : ""}
                            </p>
                          </div>
                          {item.status !== "CLOSED" && item.status !== "VERIFIED" ? (
                            <Button size="sm" variant="outline" onClick={() => closeItem(item.id)}>
                              Mark closed
                            </Button>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                              <CheckCircle className="h-3 w-3" /> Closed
                            </span>
                          )}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
                {releases.length === 0 ? (
                  <p className="text-sm text-text-muted">No conditional acceptance records</p>
                ) : null}
              </div>
            </section>

            <section className="rounded-xl border border-white/5 bg-surface-200 p-4">
              <h2 className="mb-3 text-lg font-medium text-text-primary">Audit trail</h2>
              <ul className="max-h-72 space-y-2 overflow-y-auto text-sm">
                {audits.map((log) => (
                  <li key={log.id} className="border-t border-white/5 pt-2 first:border-0 first:pt-0">
                    <p className="text-text-primary">
                      <span className="mr-2 text-xs text-text-muted">{log.severity}</span>
                      {log.event_type}: {log.message}
                    </p>
                    <p className="text-xs text-text-muted">{log.created_at || ""}</p>
                  </li>
                ))}
                {audits.length === 0 ? (
                  <li className="text-text-muted">No audit events</li>
                ) : null}
              </ul>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
