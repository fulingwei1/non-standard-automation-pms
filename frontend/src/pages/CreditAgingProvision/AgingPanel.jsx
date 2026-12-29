import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { creditAgingProvisionApi } from "../../services/api/creditAgingProvision";
import { downloadBlob, errText, money } from "./utils";

export function AgingPanel() {
  const [data, setData] = useState(null);
  const [period, setPeriod] = useState(() => {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
  });
  const [worksheetId, setWorksheetId] = useState(null);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await creditAgingProvisionApi.agingProvision({
        aging_basis: "ISSUE_DATE",
      });
      setData(res.data?.data || null);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const createWs = async () => {
    try {
      const res = await creditAgingProvisionApi.createWorksheet({
        period,
        aging_basis: "ISSUE_DATE",
      });
      setWorksheetId(res.data?.data?.id);
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const exportCsv = async () => {
    if (!worksheetId) {
      setError("请先生成测算底稿");
      return;
    }
    try {
      const res = await creditAgingProvisionApi.exportWorksheetCsv(worksheetId);
      downloadBlob(res.data, `provision-worksheet-${period}.csv`);
    } catch (e) {
      setError(errText(e));
    }
  };

  const buckets = data?.aging_buckets || {};

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          会计期间
          <input
            type="month"
            className="ml-2 rounded border border-slate-300 px-2 py-1.5"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
        </label>
        <Button type="button" onClick={createWs}>
          生成测算底稿
        </Button>
        <Button type="button" variant="outline" onClick={exportCsv}>
          导出 CSV
        </Button>
        <Button type="button" variant="outline" onClick={load}>
          刷新测算
        </Button>
      </div>
      {data && (
        <>
          <p className="text-sm text-slate-600">
            应收合计 {money(data.total_ar)} · 坏账准备 {money(data.total_provision)}
            {worksheetId ? ` · 底稿#${worksheetId}` : ""}
          </p>
          <div className="grid gap-3 md:grid-cols-3 lg:grid-cols-6">
            {Object.entries(buckets).map(([key, b]) => (
              <div key={key} className="rounded border border-slate-200 p-3">
                <p className="text-xs text-slate-500">{b.label || key}</p>
                <p className="mt-1 text-lg font-medium">{money(b.amount)}</p>
                <p className="text-xs text-slate-400">{b.count} 笔</p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
