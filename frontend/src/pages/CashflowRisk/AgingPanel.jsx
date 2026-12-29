import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { cashflowRiskApi } from "../../services/api/cashflowRisk";
import { errText, METHOD_LABEL, money } from "./utils";

const EMPTY_FORM = {
  contact_name: "",
  collection_method: "CALL",
  promised_payment_date: "",
  next_follow_up_date: "",
  result_note: "",
};

export function AgingPanel() {
  const [data, setData] = useState(null);
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);

  const load = async () => {
    try {
      const [agingRes, followRes] = await Promise.all([
        cashflowRiskApi.agingOverdue(),
        cashflowRiskApi.listCollections(),
      ]);
      setData(agingRes.data?.data || null);
      setRows(followRes.data?.data?.items || []);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const openFollowup = (item) => {
    setSelected(item);
    setForm(EMPTY_FORM);
  };

  const save = async () => {
    if (!selected) return;
    try {
      await cashflowRiskApi.createCollection({
        payment_plan_id: selected.payment_plan_id,
        contact_name: form.contact_name,
        collection_method: form.collection_method,
        result_note: form.result_note,
        promised_payment_date: form.promised_payment_date || null,
        next_follow_up_date: form.next_follow_up_date || null,
      });
      setSelected(null);
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const buckets = data?.aging_buckets || {};
  const items = data?.items || [];

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="button" variant="outline" onClick={load}>
          刷新账龄
        </Button>
        {data && (
          <p className="text-sm text-slate-600">
            逾期合计 {data.total_count || 0} 笔 · {money(data.total_amount)}
          </p>
        )}
      </div>
      <div className="grid gap-3 md:grid-cols-4">
        {Object.entries(buckets).map(([key, b]) => (
          <div key={key} className="rounded border border-slate-200 p-3">
            <p className="text-xs text-slate-500">{b.label || key}</p>
            <p className="mt-1 text-lg font-medium">{money(b.amount)}</p>
            <p className="text-xs text-slate-400">{b.count} 笔</p>
          </div>
        ))}
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">项目</th>
              <th className="px-2 py-2">节点</th>
              <th className="px-2 py-2">计划日</th>
              <th className="px-2 py-2">逾期天数</th>
              <th className="px-2 py-2">未收金额</th>
              <th className="px-2 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {items.map((item) => (
              <tr key={item.payment_plan_id} className="border-b border-slate-100">
                <td className="px-2 py-2">{item.project_id || "-"}</td>
                <td className="px-2 py-2">{item.payment_name}</td>
                <td className="px-2 py-2">{item.planned_date}</td>
                <td className="px-2 py-2">{item.overdue_days}</td>
                <td className="px-2 py-2">{money(item.outstanding)}</td>
                <td className="px-2 py-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => openFollowup(item)}
                  >
                    催收跟进
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="overflow-x-auto">
        <p className="mb-2 text-sm text-slate-600">催收跟进记录</p>
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">计划</th>
              <th className="px-2 py-2">联系人</th>
              <th className="px-2 py-2">方式</th>
              <th className="px-2 py-2">承诺回款</th>
              <th className="px-2 py-2">下次跟进</th>
              <th className="px-2 py-2">备注</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100">
                <td className="px-2 py-2">{r.payment_plan_id}</td>
                <td className="px-2 py-2">{r.contact_name}</td>
                <td className="px-2 py-2">
                  {METHOD_LABEL[r.collection_method] || r.collection_method}
                </td>
                <td className="px-2 py-2">{r.promised_payment_date || "-"}</td>
                <td className="px-2 py-2">{r.next_follow_up_date || "-"}</td>
                <td className="px-2 py-2">{r.result_note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {selected && (
        <div className="fixed inset-0 z-40 flex justify-end bg-black/30">
          <div className="h-full w-full max-w-md overflow-y-auto bg-white p-4 shadow-lg">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-medium">催收跟进</h2>
              <Button
                type="button"
                variant="outline"
                onClick={() => setSelected(null)}
              >
                关闭
              </Button>
            </div>
            <p className="mb-3 text-sm text-slate-600">
              {selected.payment_name} · 未收 {money(selected.outstanding)} · 逾期{" "}
              {selected.overdue_days} 天
            </p>
            <div className="space-y-3">
              <label className="block text-sm">
                联系人
                <input
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5"
                  value={form.contact_name}
                  onChange={(e) =>
                    setForm({ ...form, contact_name: e.target.value })
                  }
                />
              </label>
              <label className="block text-sm">
                催收方式
                <select
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5"
                  value={form.collection_method}
                  onChange={(e) =>
                    setForm({ ...form, collection_method: e.target.value })
                  }
                >
                  {Object.entries(METHOD_LABEL).map(([code, label]) => (
                    <option key={code} value={code}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                承诺回款日
                <input
                  type="date"
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5"
                  value={form.promised_payment_date}
                  onChange={(e) =>
                    setForm({ ...form, promised_payment_date: e.target.value })
                  }
                />
              </label>
              <label className="block text-sm">
                下次跟进日
                <input
                  type="date"
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5"
                  value={form.next_follow_up_date}
                  onChange={(e) =>
                    setForm({ ...form, next_follow_up_date: e.target.value })
                  }
                />
              </label>
              <label className="block text-sm">
                跟进备注
                <textarea
                  className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5"
                  rows={3}
                  value={form.result_note}
                  onChange={(e) =>
                    setForm({ ...form, result_note: e.target.value })
                  }
                />
              </label>
              <Button type="button" onClick={save}>
                登记跟进
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
