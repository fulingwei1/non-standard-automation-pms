import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { cashflowRiskApi } from "../../services/api/cashflowRisk";
import { errText, money } from "./utils";

const STATUS_LABEL = {
  UPCOMING: "即将到期",
  OVERDUE: "已逾期",
};

export function WarrantyPanel() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  const load = async () => {
    try {
      const res = await cashflowRiskApi.warrantyUpcoming();
      setData(res.data?.data || null);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const items = data?.items || [];

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" variant="outline" onClick={load}>
          刷新清单
        </Button>
        {data && (
          <p className="text-sm text-slate-600">
            提醒窗口 {data.remind_days} 天 · 合计 {data.total_count || 0} 笔 ·{" "}
            {money(data.total_amount)}
          </p>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">项目</th>
              <th className="px-2 py-2">节点</th>
              <th className="px-2 py-2">到期日</th>
              <th className="px-2 py-2">剩余天数</th>
              <th className="px-2 py-2">未收金额</th>
              <th className="px-2 py-2">状态</th>
            </tr>
          </thead>
          <tbody>
            {items.map((row) => (
              <tr key={row.payment_plan_id} className="border-b border-slate-100">
                <td className="px-2 py-2">{row.project_id || "-"}</td>
                <td className="px-2 py-2">{row.payment_name || "质保金"}</td>
                <td className="px-2 py-2">{row.due_date}</td>
                <td className="px-2 py-2">{row.days_to_due}</td>
                <td className="px-2 py-2">{money(row.outstanding)}</td>
                <td className="px-2 py-2">
                  {STATUS_LABEL[row.status] || row.status}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
