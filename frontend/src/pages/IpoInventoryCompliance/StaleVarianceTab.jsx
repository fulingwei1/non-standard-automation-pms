import { useState } from "react";
import { Button } from "../../components/ui";

const emptyForm = {
  material_code: "",
  material_name: "",
  location: "",
  book_qty: "0",
  count_qty: "0",
  unit_price: "0",
  reason: "",
};

export default function StaleVarianceTab({
  stale,
  variances,
  canWrite,
  busy,
  onCreateVariance,
  onUpdateVariance,
}) {
  const [form, setForm] = useState(emptyForm);
  const items = stale?.items || [];

  const submit = async (e) => {
    e.preventDefault();
    await onCreateVariance({
      material_code: form.material_code.trim(),
      material_name: form.material_name.trim(),
      location: form.location || undefined,
      book_qty: Number(form.book_qty || 0),
      count_qty: Number(form.count_qty || 0),
      unit_price: Number(form.unit_price || 0),
      reason: form.reason || undefined,
    });
    setForm(emptyForm);
  };

  return (
    <div className="space-y-6">
      <div className="overflow-x-auto rounded-lg border border-border">
        <table className="min-w-full text-sm">
          <thead className="bg-surface-200 text-left text-muted-foreground">
            <tr>
              <th className="px-3 py-2">类别</th>
              <th className="px-3 py-2">物料</th>
              <th className="px-3 py-2">数量</th>
              <th className="px-3 py-2">金额</th>
              <th className="px-3 py-2">库龄天</th>
              <th className="px-3 py-2">红灯</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 ? (
              <tr>
                <td className="px-3 py-4 text-muted-foreground" colSpan={6}>
                  暂无在途/呆滞记录
                </td>
              </tr>
            ) : null}
            {items.map((row) => (
              <tr key={row.id} className="border-t border-border">
                <td className="px-3 py-2">{row.category}</td>
                <td className="px-3 py-2">
                  {row.material_code} {row.material_name || ""}
                </td>
                <td className="px-3 py-2 tabular-nums">{row.qty || "-"}</td>
                <td className="px-3 py-2 tabular-nums">{row.amount}</td>
                <td className="px-3 py-2 tabular-nums">{row.aging_days ?? "-"}</td>
                <td className="px-3 py-2">
                  {row.is_red_flag ? (
                    <span className="font-medium text-red-600 dark:text-red-300">红灯</span>
                  ) : (
                    "—"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="space-y-3">
        <h3 className="text-sm font-semibold text-foreground">盘点账实差异</h3>
        {canWrite ? (
          <form
            onSubmit={submit}
            className="grid gap-3 rounded-lg border border-border bg-card-muted p-4 md:grid-cols-3"
          >
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="物料编码"
              value={form.material_code}
              onChange={(e) =>
                setForm((s) => ({ ...s, material_code: e.target.value }))
              }
              required
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="物料名称"
              value={form.material_name}
              onChange={(e) =>
                setForm((s) => ({ ...s, material_name: e.target.value }))
              }
              required
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="仓位"
              value={form.location}
              onChange={(e) =>
                setForm((s) => ({ ...s, location: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="账面数量"
              type="number"
              step="0.0001"
              value={form.book_qty}
              onChange={(e) =>
                setForm((s) => ({ ...s, book_qty: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="实盘数量"
              type="number"
              step="0.0001"
              value={form.count_qty}
              onChange={(e) =>
                setForm((s) => ({ ...s, count_qty: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="单价"
              type="number"
              step="0.01"
              value={form.unit_price}
              onChange={(e) =>
                setForm((s) => ({ ...s, unit_price: e.target.value }))
              }
            />
            <input
              className="form-control-theme rounded border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 md:col-span-2 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100"
              placeholder="差异原因"
              value={form.reason}
              onChange={(e) =>
                setForm((s) => ({ ...s, reason: e.target.value }))
              }
            />
            <Button type="submit" disabled={busy}>
              登记差异
            </Button>
          </form>
        ) : null}

        <div className="overflow-x-auto rounded-lg border border-border">
          <table className="min-w-full text-sm">
            <thead className="bg-surface-200 text-left text-muted-foreground">
              <tr>
                <th className="px-3 py-2">单号</th>
                <th className="px-3 py-2">物料</th>
                <th className="px-3 py-2">账面/实盘</th>
                <th className="px-3 py-2">差异金额</th>
                <th className="px-3 py-2">原因</th>
                <th className="px-3 py-2">状态</th>
                <th className="px-3 py-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {(variances || []).length === 0 ? (
                <tr>
                  <td className="px-3 py-4 text-muted-foreground" colSpan={7}>
                    暂无盘点差异
                  </td>
                </tr>
              ) : null}
              {(variances || []).map((row) => (
                <tr key={row.id} className="border-t border-border">
                  <td className="px-3 py-2">{row.variance_no}</td>
                  <td className="px-3 py-2">
                    {row.material_code} {row.material_name}
                  </td>
                  <td className="px-3 py-2 tabular-nums">
                    {row.book_qty} / {row.count_qty}
                  </td>
                  <td className="px-3 py-2 tabular-nums">{row.diff_amount}</td>
                  <td className="px-3 py-2">{row.reason || "-"}</td>
                  <td className="px-3 py-2">{row.status}</td>
                  <td className="px-3 py-2">
                    {canWrite && row.status !== "CLOSED" ? (
                      <div className="flex gap-2">
                        {row.status === "OPEN" ? (
                          <button
                            type="button"
                            className="text-xs text-primary"
                            onClick={() =>
                              onUpdateVariance(row.id, { status: "EXPLAINED" })
                            }
                          >
                            登记原因
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="text-xs text-emerald-600 dark:text-emerald-300"
                          onClick={() =>
                            onUpdateVariance(row.id, { status: "CLOSED" })
                          }
                        >
                          闭环
                        </button>
                      </div>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
