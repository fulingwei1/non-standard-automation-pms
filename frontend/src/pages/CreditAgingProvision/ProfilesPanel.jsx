import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { creditAgingProvisionApi } from "../../services/api/creditAgingProvision";
import { errText, LIGHT_CLASS, money } from "./utils";

export function ProfilesPanel() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    customer_id: "",
    credit_grade: "B",
    credit_limit: "100000",
    account_period_days: "30",
    remark: "",
  });
  const [check, setCheck] = useState(null);

  const load = async () => {
    try {
      const res = await creditAgingProvisionApi.listProfiles();
      setRows(res.data?.data || []);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const save = async () => {
    try {
      await creditAgingProvisionApi.upsertProfile({
        customer_id: Number(form.customer_id),
        credit_grade: form.credit_grade,
        credit_limit: form.credit_limit,
        account_period_days: Number(form.account_period_days),
        remark: form.remark,
      });
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const runCheck = async () => {
    try {
      const res = await creditAgingProvisionApi.creditCheck({
        customer_id: Number(form.customer_id),
        proposed_amount: form.credit_limit,
      });
      setCheck(res.data?.data || null);
    } catch (e) {
      setError(errText(e));
    }
  };

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="grid gap-3 md:grid-cols-5">
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="客户ID"
          value={form.customer_id}
          onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
        />
        <select
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          value={form.credit_grade}
          onChange={(e) => setForm({ ...form, credit_grade: e.target.value })}
        >
          {["AAA", "AA", "A", "B", "C", "BLACKLIST"].map((g) => (
            <option key={g} value={g}>
              {g}
            </option>
          ))}
        </select>
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="授信额度"
          value={form.credit_limit}
          onChange={(e) => setForm({ ...form, credit_limit: e.target.value })}
        />
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="账期天数"
          value={form.account_period_days}
          onChange={(e) => setForm({ ...form, account_period_days: e.target.value })}
        />
        <div className="flex gap-2">
          <Button type="button" onClick={save}>
            保存授信
          </Button>
          <Button type="button" variant="outline" onClick={runCheck}>
            信用校验
          </Button>
        </div>
      </div>
      {check && (
        <div className="rounded border border-slate-200 bg-slate-50 p-3 text-sm">
          <p>
            校验结果：{check.allowed ? "通过" : "硬拦截"} —{" "}
            {(check.reason_messages || []).join("；") || "无拦截原因"}
          </p>
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">客户</th>
              <th className="px-2 py-2">等级</th>
              <th className="px-2 py-2">额度</th>
              <th className="px-2 py-2">已占应收</th>
              <th className="px-2 py-2">逾期</th>
              <th className="px-2 py-2">可用</th>
              <th className="px-2 py-2">灯号</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100">
                <td className="px-2 py-2">{r.customer_name || r.customer_id}</td>
                <td className="px-2 py-2">{r.credit_grade}</td>
                <td className="px-2 py-2">{money(r.credit_limit)}</td>
                <td className="px-2 py-2">{money(r.occupied_ar)}</td>
                <td className="px-2 py-2">{money(r.overdue_amount)}</td>
                <td className="px-2 py-2">{money(r.available_limit)}</td>
                <td className="px-2 py-2">
                  <span
                    className={
                      "rounded px-2 py-0.5 text-xs " +
                      (LIGHT_CLASS[r.traffic_light] || "")
                    }
                  >
                    {r.traffic_light}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
