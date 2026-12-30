import { useEffect, useState } from "react";
import { PageHeader } from "../components/layout";
import { ecnApi } from "../services/api";

function MetricCard({ label, value }) {
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800/50 p-4">
      <div className="text-xs text-slate-400">{label}</div>
      <div className="mt-1 text-xl font-semibold text-slate-100">{value}</div>
    </div>
  );
}

function DimensionTable({ title, rows }) {
  return (
    <div className="rounded-lg border border-slate-700 bg-slate-800/40 p-4">
      <h3 className="mb-3 text-sm font-semibold text-slate-100">{title}</h3>
      <div className="overflow-x-auto">
        <table className="min-w-full text-sm">
          <thead className="text-slate-400">
            <tr>
              <th className="text-left py-1 pr-3">Name</th>
              <th className="text-right py-1 pr-3">ECN Count</th>
              <th className="text-right py-1 pr-3">Change Cost</th>
              <th className="text-right py-1 pr-3">Rework</th>
              <th className="text-right py-1 pr-3">Scrap</th>
              <th className="text-right py-1">Rework Rate</th>
            </tr>
          </thead>
          <tbody>
            {(rows || []).map((row) => (
              <tr key={row.key} className="border-t border-slate-700 text-slate-200">
                <td className="py-1.5 pr-3">{row.label}</td>
                <td className="py-1.5 pr-3 text-right">{row.ecn_count}</td>
                <td className="py-1.5 pr-3 text-right">{row.change_cost}</td>
                <td className="py-1.5 pr-3 text-right">{row.rework_cost}</td>
                <td className="py-1.5 pr-3 text-right">{row.scrap_cost}</td>
                <td className="py-1.5 text-right">{row.rework_cost_rate}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function ECNResponsibilityDashboard({ embedded = false }) {
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const res = await ecnApi.getResponsibilityDashboard({
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
      });
      setData(res.data?.data || res.data);
    } catch (error) {
      console.error(error);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const totals = data?.totals || {};

  const content = (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm text-slate-300">
          From
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="mt-1 block rounded border border-slate-600 bg-slate-900 px-2 py-1"
          />
        </label>
        <label className="text-sm text-slate-300">
          To
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="mt-1 block rounded border border-slate-600 bg-slate-900 px-2 py-1"
          />
        </label>
        <button
          type="button"
          onClick={load}
          className="rounded bg-blue-600 px-3 py-1.5 text-sm hover:bg-blue-500"
        >
          Refresh
        </button>
        {loading && <span className="text-xs text-slate-400">Loading...</span>}
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
        <MetricCard label="ECN Count" value={totals.ecn_count ?? 0} />
        <MetricCard label="Change Cost" value={totals.change_cost ?? 0} />
        <MetricCard label="Rework Cost" value={totals.rework_cost ?? 0} />
        <MetricCard label="Scrap Cost" value={totals.scrap_cost ?? 0} />
        <MetricCard
          label="Rework Rate"
          value={`${totals.rework_cost_rate ?? 0}%`}
        />
      </div>

      <div className="rounded-lg border border-slate-700 bg-slate-800/40 p-4">
        <h3 className="mb-2 text-sm font-semibold text-slate-100">
          Responsibility Distribution
        </h3>
        <div className="flex flex-wrap gap-3 text-sm text-slate-300">
          {(data?.responsibility_distribution || []).map((item) => (
            <span key={item.code} className="rounded bg-slate-700 px-2 py-1">
              {item.label}: {item.count}
            </span>
          ))}
        </div>
      </div>

      <DimensionTable title="By Designer" rows={data?.by_designer} />
      <DimensionTable title="By Department" rows={data?.by_department} />
      <DimensionTable title="By Customer" rows={data?.by_customer} />
    </div>
  );

  if (embedded) return content;

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-900 via-slate-800 to-slate-900 text-white p-6">
      <PageHeader
        title="ECN Responsibility Dashboard"
        subtitle="Change frequency, cost and rework rate by designer / department / customer"
      />
      <div className="mx-auto mt-6 max-w-[1400px]">{content}</div>
    </div>
  );
}
