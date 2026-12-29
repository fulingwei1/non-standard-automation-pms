import { useCallback, useEffect, useState } from "react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { outsourcingIqcApi } from "../../services/api/procurement";
import {
  GRADE_COLORS,
  currentPeriodKey,
  errorText,
  unwrapList,
} from "./helpers";

export default function PerformanceTab({ canCreate }) {
  const [periodKey, setPeriodKey] = useState(currentPeriodKey());
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await outsourcingIqcApi.performance.leaderboard({
        period_type: "MONTH",
        period_key: periodKey,
      });
      setRows(unwrapList(res));
    } catch (err) {
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  }, [periodKey]);

  useEffect(() => {
    load();
  }, [load]);

  const handleEvaluate = async () => {
    setMessage("");
    try {
      await outsourcingIqcApi.performance.evaluate({
        period_type: "MONTH",
        period_key: periodKey,
      });
      setMessage("Performance evaluated");
      await load();
    } catch (err) {
      setError(errorText(err));
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <div>
          <label className="mb-1 block text-sm text-slate-600" htmlFor="period-key">
            Period (YYYY-MM)
          </label>
          <Input
            id="period-key"
            value={periodKey}
            onChange={(e) => setPeriodKey(e.target.value)}
            className="w-40"
          />
        </div>
        <Button type="button" variant="outline" onClick={load} disabled={loading}>
          Refresh
        </Button>
        {canCreate ? (
          <Button type="button" onClick={handleEvaluate}>
            Evaluate
          </Button>
        ) : null}
        {message ? <span className="text-sm text-emerald-600">{message}</span> : null}
        {error ? <span className="text-sm text-rose-600">{error}</span> : null}
      </div>

      <div className="overflow-x-auto rounded border border-slate-200">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-3 py-2">Rank</th>
              <th className="px-3 py-2">Vendor</th>
              <th className="px-3 py-2">OTD%</th>
              <th className="px-3 py-2">FPY%</th>
              <th className="px-3 py-2">Quality loss</th>
              <th className="px-3 py-2">Score</th>
              <th className="px-3 py-2">Grade</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr
                key={row.id || `${row.vendor_id}-${row.period_key}`}
                className={`border-t border-slate-100 ${
                  row.elimination_warn ? "bg-rose-50/50" : ""
                }`}
              >
                <td className="px-3 py-2">{row.rank_no ?? "-"}</td>
                <td className="px-3 py-2">
                  {row.vendor_name || `#${row.vendor_id}`}
                  {row.elimination_warn ? " (淘汰预警)" : ""}
                </td>
                <td className="px-3 py-2">{Number(row.otd_rate || 0).toFixed(2)}</td>
                <td className="px-3 py-2">{Number(row.fpy_rate || 0).toFixed(2)}</td>
                <td className="px-3 py-2">
                  {Number(row.quality_loss_amount || 0).toFixed(2)}
                </td>
                <td className="px-3 py-2">
                  {Number(row.overall_score || 0).toFixed(2)}
                </td>
                <td className={`px-3 py-2 font-semibold ${GRADE_COLORS[row.grade] || ""}`}>
                  {row.grade}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {!loading && rows.length === 0 ? (
          <p className="p-4 text-slate-500">
            No scores yet. Run Evaluate for the selected period.
          </p>
        ) : null}
      </div>
    </div>
  );
}
