import { useEffect, useState } from "react";
import { Button } from "../../components/ui";
import { creditAgingProvisionApi } from "../../services/api/creditAgingProvision";
import { errText, money } from "./utils";

export function OverridesPanel() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    customer_id: "",
    proposed_amount: "",
    justification: "",
  });

  const load = async () => {
    try {
      const res = await creditAgingProvisionApi.listOverrides({ status: "PENDING" });
      setRows(res.data?.data?.items || []);
      setError("");
    } catch (e) {
      setError(errText(e));
    }
  };

  useEffect(() => {
    load();
  }, []);

  const submit = async () => {
    try {
      await creditAgingProvisionApi.submitOverride({
        customer_id: Number(form.customer_id),
        proposed_amount: form.proposed_amount,
        justification: form.justification,
      });
      setForm({ customer_id: "", proposed_amount: "", justification: "" });
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  const review = async (id, approve) => {
    try {
      await creditAgingProvisionApi.reviewOverride(id, {
        approve,
        review_note: approve ? "同意特批放行" : "驳回",
      });
      await load();
    } catch (e) {
      setError(errText(e));
    }
  };

  return (
    <div className="space-y-4">
      {error && <p className="text-sm text-rose-600">{error}</p>}
      <div className="grid gap-3 md:grid-cols-4">
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="客户ID"
          value={form.customer_id}
          onChange={(e) => setForm({ ...form, customer_id: e.target.value })}
        />
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="拟占用金额"
          value={form.proposed_amount}
          onChange={(e) => setForm({ ...form, proposed_amount: e.target.value })}
        />
        <input
          className="rounded border border-slate-300 px-2 py-1.5 text-sm"
          placeholder="特批说明"
          value={form.justification}
          onChange={(e) => setForm({ ...form, justification: e.target.value })}
        />
        <Button type="button" onClick={submit}>
          提交特批
        </Button>
      </div>
      <div className="overflow-x-auto">
        <table className="min-w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-slate-500">
              <th className="px-2 py-2">单号</th>
              <th className="px-2 py-2">客户</th>
              <th className="px-2 py-2">金额</th>
              <th className="px-2 py-2">原因</th>
              <th className="px-2 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-b border-slate-100">
                <td className="px-2 py-2">{r.request_no}</td>
                <td className="px-2 py-2">{r.customer_id}</td>
                <td className="px-2 py-2">{money(r.proposed_amount)}</td>
                <td className="px-2 py-2">{(r.reason_codes || []).join(",")}</td>
                <td className="space-x-2 px-2 py-2">
                  <Button type="button" size="sm" onClick={() => review(r.id, true)}>
                    批准
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => review(r.id, false)}
                  >
                    驳回
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
