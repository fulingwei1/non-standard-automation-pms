/**
 * Project profit accounting with dual SG&A allocation schemes.
 */

import { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, TrendingUp } from "lucide-react";
import { PageHeader } from "../../components/layout";
import { projectProfitAccountingApi } from "../../services/api/projectProfitAccounting";

const VIEW_STANDARD = "STANDARD_SCIENTIFIC";
const VIEW_SIMPLE = "SIMPLE_REVENUE";
const VIEW_COMPARE = "COMPARE";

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

function deltaClass(value) {
  const n = Number(value || 0);
  if (n > 0) return "text-emerald-400";
  if (n < 0) return "text-rose-400";
  return "text-slate-400";
}

export default function ProjectProfitAccountingPage() {
  const [viewMode, setViewMode] = useState(VIEW_STANDARD);
  const [schemeSetting, setSchemeSetting] = useState(null);
  const [summary, setSummary] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [defaultReason, setDefaultReason] = useState("");

  const activeScheme = viewMode === VIEW_COMPARE ? null : viewMode;

  const loadScheme = useCallback(async () => {
    const res = await projectProfitAccountingApi.getAllocationScheme();
    setSchemeSetting(res.data || res);
  }, []);

  const loadSummary = useCallback(async () => {
    const res = await projectProfitAccountingApi.companySummary({
      limit: 100,
      allocation_scheme: activeScheme || undefined,
    });
    const data = res.data || res;
    setSummary(data);
    if (!selectedId && data.items?.length) {
      setSelectedId(data.items[0].project_id);
    }
  }, [activeScheme, selectedId]);

  const loadComparison = useCallback(async () => {
    const res = await projectProfitAccountingApi.allocationComparison({ limit: 100 });
    setComparison(res.data || res);
  }, []);

  const loadDetail = useCallback(
    async (projectId) => {
      if (!projectId || viewMode === VIEW_COMPARE) {
        setDetail(null);
        return;
      }
      const res = await projectProfitAccountingApi.getProjectProfit(projectId, {
        allocation_scheme: activeScheme || undefined,
      });
      setDetail(res.data || res);
    },
    [activeScheme, viewMode],
  );

  const reload = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      await loadScheme();
      if (viewMode === VIEW_COMPARE) {
        await loadComparison();
      } else {
        await loadSummary();
      }
    } catch (err) {
      console.error("Load profit page failed:", err);
      setError("Failed to load project profit accounting");
    } finally {
      setLoading(false);
    }
  }, [loadScheme, loadSummary, loadComparison, viewMode]);

  useEffect(() => {
    reload();
  }, [reload]);

  useEffect(() => {
    loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const setDefaultScheme = async (scheme) => {
    if (!defaultReason.trim()) {
      setError("Setting the default scheme requires a change reason");
      return;
    }
    try {
      await projectProfitAccountingApi.putAllocationScheme({
        default_scheme: scheme,
        change_reason: defaultReason.trim(),
      });
      setDefaultReason("");
      await reload();
    } catch (err) {
      console.error("Set default scheme failed:", err);
      setError("Failed to update default allocation scheme");
    }
  };

  const totals = summary?.totals || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Project Profit Accounting"
        description="Tax-exclusive revenue, COGS cutoff, warranty provision, dual SG&A allocation"
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={reload}
              className="inline-flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/5"
            >
              <RefreshCw className="h-4 w-4" />
              Refresh
            </button>
            {viewMode === VIEW_COMPARE ? (
              <a
                href={`/api/v1${projectProfitAccountingApi.allocationComparisonExportUrl()}`}
                className="inline-flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-200 hover:bg-white/5"
              >
                <Download className="h-4 w-4" />
                Export Diff
              </a>
            ) : selectedId ? (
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

      <div className="flex flex-wrap items-center gap-2">
        {[
          { id: VIEW_STANDARD, label: "标准科学版" },
          { id: VIEW_SIMPLE, label: "极简一致版" },
          { id: VIEW_COMPARE, label: "双口径对比视图" },
        ].map((opt) => (
          <button
            key={opt.id}
            type="button"
            onClick={() => setViewMode(opt.id)}
            className={`rounded-lg px-3 py-1.5 text-sm ${
              viewMode === opt.id
                ? "bg-sky-500/20 text-sky-200 border border-sky-400/40"
                : "border border-white/10 text-slate-300 hover:bg-white/5"
            }`}
          >
            {opt.label}
          </button>
        ))}
        <span className="ml-2 text-xs text-slate-500">
          Default: {schemeSetting?.default_scheme_label || "—"}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-white/5 p-3">
        <input
          value={defaultReason}
          onChange={(e) => setDefaultReason(e.target.value)}
          placeholder="Reason for changing default scheme (IPO audit)"
          className="min-w-[240px] flex-1 rounded-lg border border-white/10 bg-transparent px-3 py-2 text-sm text-slate-200"
        />
        <button
          type="button"
          onClick={() => setDefaultScheme(VIEW_STANDARD)}
          className="rounded-lg border border-white/10 px-3 py-2 text-xs text-slate-300 hover:bg-white/5"
        >
          Set Standard default
        </button>
        <button
          type="button"
          onClick={() => setDefaultScheme(VIEW_SIMPLE)}
          className="rounded-lg border border-white/10 px-3 py-2 text-xs text-slate-300 hover:bg-white/5"
        >
          Set Simple default
        </button>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      ) : null}

      {viewMode === VIEW_COMPARE ? (
        <ComparisonView comparison={comparison} loading={loading} />
      ) : (
        <>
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
                      <span>Scheme: {detail.allocation_scheme_label || detail.allocation_scheme}</span>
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
        </>
      )}
    </div>
  );
}

function ComparisonView({ comparison, loading }) {
  if (loading) {
    return <div className="text-slate-500">Loading comparison…</div>;
  }
  if (!comparison) {
    return <div className="text-slate-500">No comparison data</div>;
  }
  const totals = comparison.totals || {};
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-3">
        <Metric
          label="Standard net"
          value={money(totals.STANDARD_SCIENTIFIC?.net_profit)}
          sub={pct(totals.STANDARD_SCIENTIFIC?.net_margin_rate)}
        />
        <Metric
          label="Simple net"
          value={money(totals.SIMPLE_REVENUE?.net_profit)}
          sub={pct(totals.SIMPLE_REVENUE?.net_margin_rate)}
        />
        <Metric
          label="Delta net"
          value={money(totals.delta?.delta_net_profit)}
          sub={`Conserved: ${comparison.conservation?.conserved ? "yes" : "no"}`}
        />
      </div>
      <div className="overflow-auto rounded-xl border border-white/5">
        <table className="min-w-full text-sm">
          <thead className="bg-white/5 text-left text-xs text-slate-400">
            <tr>
              <th className="px-3 py-2">Project</th>
              <th className="px-3 py-2">Std Net</th>
              <th className="px-3 py-2">Simple Net</th>
              <th className="px-3 py-2">Δ Sales</th>
              <th className="px-3 py-2">Δ Admin</th>
              <th className="px-3 py-2">Δ Finance</th>
              <th className="px-3 py-2">Δ Net</th>
              <th className="px-3 py-2">Drivers</th>
            </tr>
          </thead>
          <tbody>
            {(comparison.items || []).map((item) => (
              <tr key={item.project_id} className="border-t border-white/5 align-top">
                <td className="px-3 py-2">
                  <div className="font-medium text-slate-100">{item.project_code}</div>
                  <div className="text-xs text-slate-500">{item.project_name}</div>
                </td>
                <td className="px-3 py-2">
                  {money(item.STANDARD_SCIENTIFIC?.net_profit)}
                  <div className="text-xs text-slate-500">
                    {pct(item.STANDARD_SCIENTIFIC?.net_margin_rate)}
                  </div>
                </td>
                <td className="px-3 py-2">
                  {money(item.SIMPLE_REVENUE?.net_profit)}
                  <div className="text-xs text-slate-500">
                    {pct(item.SIMPLE_REVENUE?.net_margin_rate)}
                  </div>
                </td>
                <td className={`px-3 py-2 ${deltaClass(item.delta?.delta_sales)}`}>
                  {money(item.delta?.delta_sales)}
                </td>
                <td className={`px-3 py-2 ${deltaClass(item.delta?.delta_admin)}`}>
                  {money(item.delta?.delta_admin)}
                </td>
                <td className={`px-3 py-2 ${deltaClass(item.delta?.delta_finance)}`}>
                  {money(item.delta?.delta_finance)}
                </td>
                <td className={`px-3 py-2 ${deltaClass(item.delta?.delta_net_profit)}`}>
                  {money(item.delta?.delta_net_profit)}
                </td>
                <td className="px-3 py-2 text-xs text-slate-400 max-w-xs">
                  <div>
                    Rev {(Number(item.drivers?.revenue_share || 0) * 100).toFixed(1)}% /
                    Hrs {(Number(item.drivers?.hours_share || 0) * 100).toFixed(1)}% /
                    Cap {(Number(item.drivers?.capital_share || 0) * 100).toFixed(1)}%
                  </div>
                  <div className="mt-1">
                    {(item.drivers?.explanation || []).slice(0, 2).join(" · ")}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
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
