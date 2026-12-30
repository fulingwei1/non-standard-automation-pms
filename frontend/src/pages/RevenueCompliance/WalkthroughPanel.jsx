import { useEffect, useState } from "react";
import { revenueComplianceApi } from "../../services/api/revenueCompliance";
import { formatMoney, riskClass } from "./utils";

export function WalkthroughPanel() {
  const [items, setItems] = useState([]);
  const [redOnly, setRedOnly] = useState(false);
  const [contractId, setContractId] = useState("");
  const [detail, setDetail] = useState(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);

  const load = async () => {
    try {
      setError("");
      if (contractId) {
        const res = await revenueComplianceApi.walkthrough({
          contract_id: Number(contractId),
        });
        const data = res?.data || res;
        setDetail(data);
        setItems([data]);
        return;
      }
      const res = await revenueComplianceApi.walkthrough({
        red_flags_only: redOnly,
      });
      const data = res?.data || res;
      setItems(data?.items || []);
      setDetail(null);
    } catch (e) {
      setError(e?.message || "加载失败");
    }
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [redOnly]);

  const doExport = async (fmt) => {
    try {
      setExporting(true);
      setError("");
      const blob = await revenueComplianceApi.exportPack({ fmt });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo_revenue_walkthrough.${fmt === "markdown" ? "md" : fmt}`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (e) {
      setError(e?.message || "导出失败");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <p className="rounded-md status-danger px-3 py-2 text-sm">{error}</p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <input
          className="form-control-theme rounded border border-slate-200 bg-white px-2 py-1.5 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
          placeholder="按合同ID查询"
          value={contractId}
          onChange={(e) => setContractId(e.target.value)}
        />
        <button
          type="button"
          className="rounded bg-primary px-3 py-1.5 text-sm text-primary-foreground"
          onClick={load}
        >
          查询穿行
        </button>
        <label className="flex items-center gap-1 text-sm text-foreground">
          <input
            type="checkbox"
            checked={redOnly}
            onChange={(e) => setRedOnly(e.target.checked)}
          />
          仅红灯
        </label>
        <button
          type="button"
          className="rounded bg-surface-200 text-foreground px-3 py-1.5 text-sm"
          disabled={exporting}
          onClick={() => doExport("json")}
        >
          导出 JSON
        </button>
        <button
          type="button"
          className="rounded bg-surface-200 text-foreground px-3 py-1.5 text-sm"
          disabled={exporting}
          onClick={() => doExport("csv")}
        >
          导出 CSV
        </button>
        <button
          type="button"
          className="rounded bg-surface-200 text-foreground px-3 py-1.5 text-sm"
          disabled={exporting}
          onClick={() => doExport("markdown")}
        >
          导出 Markdown
        </button>
      </div>

      {detail && (
        <div className="space-y-3 rounded-md border border-border p-4">
          <h3 className="text-sm font-semibold">
            合同 {detail.contract_code} · 完整率{" "}
            {Math.round((detail.completeness_ratio || 0) * 100)}%
          </h3>
          <div className="overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="border-b text-muted-foreground">
                <tr>
                  <th className="py-2 pr-3">六单</th>
                  <th className="py-2 pr-3">具备</th>
                  <th className="py-2 pr-3">单号</th>
                  <th className="py-2 pr-3">日期</th>
                </tr>
              </thead>
              <tbody>
                {(detail.documents || []).map((d) => (
                  <tr key={d.key} className="border-b border-border">
                    <td className="py-2 pr-3">{d.label}</td>
                    <td
                      className={
                        "py-2 pr-3 " + (d.present ? "text-emerald-700 dark:text-emerald-300" : "text-red-700 dark:text-red-300")
                      }
                    >
                      {d.present ? "是" : "缺失"}
                    </td>
                    <td className="py-2 pr-3">{d.ref_no || "-"}</td>
                    <td className="py-2 pr-3">{d.date || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-muted-foreground">
            合同 {formatMoney(detail.contract_amount_gross)} · 发票{" "}
            {formatMoney(detail.invoice_amount_gross)} · 收入确认{" "}
            {formatMoney(detail.recognized_amount_gross)} · 回款{" "}
            {formatMoney(detail.paid_amount)}
          </p>
          {(detail.red_flags || []).length > 0 && (
            <ul className="space-y-1 text-sm">
              {detail.red_flags.map((f, idx) => (
                <li key={idx} className={riskClass(f.flag)}>
                  [{f.flag}] {f.message}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {!detail && (
        <div className="overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">合同</th>
                <th className="py-2 pr-3">客户</th>
                <th className="py-2 pr-3">六单完整率</th>
                <th className="py-2 pr-3">红灯数</th>
              </tr>
            </thead>
            <tbody>
              {items.map((w) => (
                <tr key={w.contract_id} className="border-b border-border">
                  <td className="py-2 pr-3">{w.contract_code}</td>
                  <td className="py-2 pr-3">{w.customer_name}</td>
                  <td className="py-2 pr-3">
                    {Math.round((w.completeness_ratio || 0) * 100)}%
                  </td>
                  <td
                    className={
                      "py-2 pr-3 " +
                      (w.red_flag_count > 0 ? "font-medium text-red-700 dark:text-red-300" : "")
                    }
                  >
                    {w.red_flag_count}
                  </td>
                </tr>
              ))}
              {!items.length && (
                <tr>
                  <td colSpan={4} className="py-4 text-muted-foreground">
                    暂无穿行数据。
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
