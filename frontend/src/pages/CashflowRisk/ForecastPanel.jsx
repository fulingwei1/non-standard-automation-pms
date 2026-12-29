import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { cashflowRiskApi } from "../../services/api/cashflowRisk";
import { errText, LIGHT_CLASS, money, pct } from "./utils";

const HORIZON_KEYS = ["d30", "d60", "d90"];

export function ForecastPanel() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await cashflowRiskApi.forecast();
      setData(res.data?.data || null);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const horizons = data?.horizons || {};
  const highOccupation = data?.high_occupation_projects || [];

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex items-center gap-3">
        <Button type="button" variant="outline" onClick={load}>
          刷新预测
        </Button>
        {data?.as_of && (
          <p className="text-sm text-slate-500">基准日 {data.as_of}</p>
        )}
      </div>
      <div className="grid gap-3 md:grid-cols-3">
        {HORIZON_KEYS.map((key) => {
          const h = horizons[key] || {};
          return (
            <div key={key} className="rounded border border-slate-200 p-4">
              <p className="text-xs text-slate-500">{h.label || key}</p>
              <p className="mt-1 text-xl font-medium">{money(h.amount)}</p>
              <p className="text-xs text-slate-400">{h.count || 0} 笔待回款</p>
            </div>
          );
        })}
      </div>
      {data?.overdue && (
        <p className="text-sm text-slate-600">
          当前逾期 {data.overdue.total_count || 0} 笔 ·{" "}
          {money(data.overdue.total_amount)}
        </p>
      )}
      {highOccupation.length > 0 && (
        <div className="overflow-x-auto">
          <p className="mb-2 text-sm text-slate-600">高垫资项目</p>
          <table className="min-w-full text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500">
                <th className="px-2 py-2">项目</th>
                <th className="px-2 py-2">方案</th>
                <th className="px-2 py-2">峰值占用</th>
                <th className="px-2 py-2">净毛利</th>
                <th className="px-2 py-2">风险</th>
              </tr>
            </thead>
            <tbody>
              {highOccupation.map((row) => (
                <tr
                  key={row.snapshot_id || row.project_id}
                  className="border-b border-slate-100"
                >
                  <td className="px-2 py-2">{row.project_id || "-"}</td>
                  <td className="px-2 py-2">
                    {row.scheme_name || row.payment_scheme}
                  </td>
                  <td className="px-2 py-2">{money(row.peak_occupation)}</td>
                  <td className="px-2 py-2">{pct(row.net_margin_after)}</td>
                  <td className="px-2 py-2">
                    <span
                      className={
                        "rounded px-2 py-0.5 text-xs " +
                        (LIGHT_CLASS[row.risk_level] || "")
                      }
                    >
                      {row.risk_level}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
