import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { creditAgingProvisionApi } from "../../services/api/creditAgingProvision";
import { downloadBlob, errText, money } from "./utils";

export function CollectionsPanel() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    customer_id: "",
    action_type: "LETTER",
    action_date: new Date().toISOString().slice(0, 10),
    content: "",
    overdue_amount: "0",
  });

  const load = async () => {
    try {
      const res = await creditAgingProvisionApi.listCollections();
      setRows(res.data?.data?.items || []);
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
      await creditAgingProvisionApi.createCollection({
        customer_id: Number(form.customer_id),
        action_type: form.action_type,
        action_date: form.action_date,
        content: form.content,
        overdue_amount: form.overdue_amount,
      });
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const exportCsv = async () => {
    try {
      const res = await creditAgingProvisionApi.exportCollectionsCsv();
      downloadBlob(res.data, "collection-records.csv");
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
          value={form.action_type}
          onChange={(e) => setForm({ ...form, action_type: e.target.value })}
        >
          {["LETTER", "CALL", "VISIT", "LEGAL", "OTHER"].map((a) => (
            <option key={a} value={a}>
              {a}
            </option>
          ))}
        </select>
        <input
          type="date"
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          value={form.action_date}
          onChange={(e) => setForm({ ...form, action_date: e.target.value })}
        />
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="催收内容"
          value={form.content}
          onChange={(e) => setForm({ ...form, content: e.target.value })}
        />
        <div className="flex gap-2">
          <Button type="button" onClick={save}>
            登记催收
          </Button>
          <Button type="button" variant="outline" onClick={exportCsv}>
            导出 CSV
          </Button>
        </div>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">日期</th>
              <th className="px-2 py-2">客户</th>
              <th className="px-2 py-2">动作</th>
              <th className="px-2 py-2">逾期额</th>
              <th className="px-2 py-2">结果</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100">
                <td className="px-2 py-2">{r.action_date}</td>
                <td className="px-2 py-2">{r.customer_id}</td>
                <td className="px-2 py-2">{r.action_type}</td>
                <td className="px-2 py-2">{money(r.overdue_amount)}</td>
                <td className="px-2 py-2">{r.result}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
