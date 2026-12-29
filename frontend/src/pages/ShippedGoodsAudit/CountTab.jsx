import { useState } from "react";

import { Button, Input } from "../../components/ui";
import { money } from "./constants";

export default function CountTab({
  tasks,
  variances,
  onCreateTask,
  onSubmitVariance,
  onApprove,
}) {
  const [form, setForm] = useState({
    title: "",
    count_type: "FULL",
    count_date: "",
    warehouse_name: "",
    material_name: "",
    book_qty: "0",
    counted_qty: "0",
    unit_cost: "0",
  });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Input
          placeholder="盘点任务标题"
          value={form.title}
          onChange={(e) => setForm({ ...form, title: e.target.value })}
          className="w-48"
        />
        <select
          className="h-10 rounded-md border px-2 text-sm"
          value={form.count_type}
          onChange={(e) => setForm({ ...form, count_type: e.target.value })}
        >
          <option value="FULL">全盘</option>
          <option value="SAMPLE">抽盘</option>
          <option value="WIP">在产品</option>
          <option value="CUSTOMER_SITE">客户现场</option>
        </select>
        <Input
          type="date"
          value={form.count_date}
          onChange={(e) => setForm({ ...form, count_date: e.target.value })}
          className="w-40"
        />
        <Input
          placeholder="仓库/现场"
          value={form.warehouse_name}
          onChange={(e) => setForm({ ...form, warehouse_name: e.target.value })}
          className="w-36"
        />
        <Input
          placeholder="物料/在产品"
          value={form.material_name}
          onChange={(e) => setForm({ ...form, material_name: e.target.value })}
          className="w-40"
        />
        <Input
          type="number"
          placeholder="账面数量"
          value={form.book_qty}
          onChange={(e) => setForm({ ...form, book_qty: e.target.value })}
          className="w-28"
        />
        <Input
          type="number"
          placeholder="实盘数量"
          value={form.counted_qty}
          onChange={(e) => setForm({ ...form, counted_qty: e.target.value })}
          className="w-28"
        />
        <Input
          type="number"
          placeholder="单位成本"
          value={form.unit_cost}
          onChange={(e) => setForm({ ...form, unit_cost: e.target.value })}
          className="w-28"
        />
        <Button
          onClick={async () => {
            if (!form.title || !form.count_date || !form.material_name) return;
            await onCreateTask({
              title: form.title,
              count_type: form.count_type,
              count_date: form.count_date,
              warehouse_name: form.warehouse_name || null,
              lines: [
                {
                  material_name: form.material_name,
                  book_qty: Number(form.book_qty || 0),
                  counted_qty: Number(form.counted_qty || 0),
                  unit_cost: Number(form.unit_cost || 0),
                },
              ],
            });
          }}
        >
          创建盘点任务
        </Button>
      </div>

      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="px-3 py-2 text-left">任务编号</th>
              <th className="px-3 py-2 text-left">标题</th>
              <th className="px-3 py-2 text-left">类型</th>
              <th className="px-3 py-2 text-right">差异金额</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">操作</th>
            </tr>
          </thead>
          <tbody>
            {tasks.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="px-3 py-2">{row.task_no}</td>
                <td className="px-3 py-2">{row.title}</td>
                <td className="px-3 py-2">{row.count_type}</td>
                <td className="px-3 py-2 text-right">{money(row.total_diff_amount)}</td>
                <td className="px-3 py-2">{row.status}</td>
                <td className="px-3 py-2">
                  {(row.status === "COUNTING" || row.status === "DRAFT") && (
                    <Button size="sm" variant="outline" onClick={() => onSubmitVariance(row.id)}>
                      提交差异审批
                    </Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="overflow-x-auto rounded-md border">
        <table className="w-full text-sm">
          <thead className="bg-muted/50">
            <tr>
              <th className="px-3 py-2 text-left">差异单号</th>
              <th className="px-3 py-2 text-right">差异金额</th>
              <th className="px-3 py-2 text-left">状态</th>
              <th className="px-3 py-2 text-left">审批</th>
            </tr>
          </thead>
          <tbody>
            {variances.map((row) => (
              <tr key={row.id} className="border-t">
                <td className="px-3 py-2">{row.variance_no}</td>
                <td className="px-3 py-2 text-right">{money(row.total_diff_amount)}</td>
                <td className="px-3 py-2">{row.status}</td>
                <td className="px-3 py-2">
                  <div className="flex flex-wrap gap-1">
                    {row.status === "PENDING_WAREHOUSE" && (
                      <Button size="sm" onClick={() => onApprove(row.id, "warehouse")}>
                        仓库复核
                      </Button>
                    )}
                    {row.status === "PENDING_FINANCE" && (
                      <Button size="sm" onClick={() => onApprove(row.id, "finance")}>
                        财务审批
                      </Button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
            {!variances.length && (
              <tr>
                <td colSpan={4} className="px-3 py-8 text-center text-muted-foreground">
                  暂无差异审批单
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
