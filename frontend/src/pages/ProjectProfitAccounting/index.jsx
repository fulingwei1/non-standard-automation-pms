/**
 * Project profit accounting — tax-exclusive revenue, pre-final COGS,
 * post-acceptance period expenses, warranty provision, net profit waterfall.
 */

import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, TrendingUp } from "lucide-react";
import { PageHeader } from "../../components/layout";
import { projectProfitAccountingApi } from "../../services/api/projectProfitAccounting";

function money(value) {
  const n = Number(value || 0);
  return n.toLocaleString("zh-CN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function pct(value) {
  return `${Number(value || 0).toFixed(2)}%`;
}

export default function ProjectProfitAccountingPage() {
  const [summary, setSummary] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const loadSummary = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await projectProfitAccountingApi.companySummary({ limit: 100 });
      const data = res.data || res;
      setSummary(data);
      if (!selectedId && data.items?.length) {
        setSelectedId(data.items[0].project_id);
      }
    } catch (err) {
      console.error("Load profit summary failed:", err);
      setError("Failed to load company profit summary");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  const loadDetail = useCallback(async (projectId) => {
    if (!projectId) {
      setDetail(null);
      return;
    }
    try {
      const res = await projectProfitAccountingApi.getProjectProfit(projectId);
      setDetail(res.data || res);
    } catch (err) {
      console.error("Load project profit failed:", err);
      setError("Failed to load project profit waterfall");
    }
  }, []);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  useEffect(() => {
    loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const totals = summary?.totals || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Project Profit Accounting"
        description="Tax-exclusive revenue, pre-final COGS, post-acceptance expenses, warranty provision, and net profit"
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={loadSummary}
              className="inline-flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/5"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
            {selectedId ? (
              <a
                href={`/api/v1${projectProfitAccountingApi.ipoExportUrl(selectedId)}`}
                className="inline-flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/5"
              >
                <Download className="h-4 w-4" />
                IPO Export
              </a>
            ) : null}
          </div>
        }
      />

      {error ? (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      <div className="grid gap-4 md:grid-cols-4">
        <Metric
          label="Revenue (ex-tax)"
          value={money(totals.revenue_ex_tax)}
          icon={TrendingUp}
        />
        <Metric label="COGS" value={money(totals.cogs_amount)} />
        <Metric
          label="Gross Margin"
          value={pct(totals.gross_margin_rate)}
          sub={money(totals.gross_profit)}
        />
        <Metric
          label="Net Margin"
          value={pct(totals.net_margin_rate)}
          sub={money(totals.net_profit)}
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <div className="lg:col-span-2 space-y-3">
          <h2 className="text-sm font-medium text-slate-300">Company projects</h2>
          <div className="overflow-hidden rounded-xl border border-white/5">
            <table className="w-full text-sm">
              <thead className="bg-white/5 text-left text-xs text-slate-400">
                <tr>
                  <th className="px-3 py-2">Project</th>
                  <th className="px-3 py-2">Gross%</th>
                  <th className="px-3 py-2">Net%</th>
                </tr>
              </thead>
              <tbody>
                {loading ? (
                  <tr>
                    <td colSpan={3} className="px-3 py-6 text-slate-500">
                      Loading…
                    </td>
                  </tr>
                ) : (summary?.items || []).length === 0 ? (
                  <tr>
                    <td colSpan={3} className="px-3 py-6 text-slate-500">
                      No projects
                    </td>
                  </tr>
                ) : (
                  (summary?.items || []).map((item) => (
                    <tr
                      key={item.project_id}
                      className={`cursor-pointer border-t border-white/5 hover:bg-white/5 ${
                        selectedId === item.project_id ? "bg-white/10" : ""
                      }`}
                      onClick={() => setSelectedId(item.project_id)}
                    >
                      <td className="px-3 py-2">
                        <div className="font-medium text-slate-100">
                          {item.project_code}
                        </div>
                        <div className="text-xs text-slate-500">
                          {item.project_name}
                        </div>
                      </td>
                      <td className="px-3 py-2 text-emerald-300">
                        {pct(item.gross_margin_rate)}
                      </td>
                      <td className="px-3 py-2 text-sky-300">
                        {pct(item.net_margin_rate)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="lg:col-span-3 space-y-4">
          <h2 className="text-sm font-medium text-slate-300">
            Waterfall / warranty ledger
          </h2>
          {!detail ? (
            <div className="rounded-xl border border-white/5 px-4 py-8 text-slate-500">
              Select a project
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-white/5 p-4 space-y-2">
                <div className="flex flex-wrap gap-3 text-xs text-slate-400">
                  <span>Basis: {detail.revenue_basis}</span>
                  <span>VAT: {pct(detail.tax_rate)}</span>
                  <span>
                    Cutoff: {detail.final_acceptance_cutoff_date || "Not finalized"}
                  </span>
                </div>
                <div className="divide-y divide-white/5">
                  {(detail.waterfall || []).map((step) => (
                    <div
                      key={step.label}
                      className="flex items-center justify-between py-2 text-sm"
                    >
                      <span className="text-slate-300">
                        <span className="mr-2 text-slate-500">{step.sign}</span>
                        {step.label}
                      </span>
                      <span className="font-medium text-slate-100">
                        {money(step.amount)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-white/5 overflow-hidden">
                <div className="bg-white/5 px-3 py-2 text-xs text-slate-400">
                  Warranty provision ledger (balance{" "}
                  {money(detail.warranty_provision?.balance)})
                </div>
                <table className="w-full text-sm">
                  <thead className="text-left text-xs text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Type</th>
                      <th className="px-3 py-2">Date</th>
                      <th className="px-3 py-2">Amount</th>
                      <th className="px-3 py-2">Balance</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(detail.warranty_ledger || []).length === 0 ? (
                      <tr>
                        <td colSpan={4} className="px-3 py-4 text-slate-500">
                          No provision entries
                        </td>
                      </tr>
                    ) : (
                      (detail.warranty_ledger || []).map((entry) => (
                        <tr key={entry.id} className="border-t border-white/5">
                          <td className="px-3 py-2">{entry.entry_type}</td>
                          <td className="px-3 py-2">{entry.entry_date || "-"}</td>
                          <td className="px-3 py-2">{money(entry.amount)}</td>
                          <td className="px-3 py-2">
                            {money(entry.balance_after)}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function Metric({ label, value, sub, icon: Icon }) {
  return (
    <div className="rounded-xl border border-white/5 bg-surface-1/40 p-4">
      <div className="mb-2 flex items-center gap-2 text-xs text-slate-400">
        {Icon ? <Icon className="h-3.5 w-3.5" /> : null}
        {label}
      </div>
      <div className="text-xl font-semibold text-slate-100">{value}</div>
      {sub ? <div className="mt-1 text-xs text-slate-500">{sub}</div> : null}
    </div>
  );
}
