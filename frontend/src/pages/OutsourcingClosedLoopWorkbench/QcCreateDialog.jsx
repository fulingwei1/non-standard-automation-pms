import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogBody,
  DialogFooter,
} from "../../components/ui/dialog";

function Field({ label, children }) {
  return (
    <label className="block space-y-1 text-sm">
      <span className="text-slate-300">{label}</span>
      {children}
    </label>
  );
}

export default function QcCreateDialog({
  open,
  onOpenChange,
  form,
  setForm,
  issues,
  orders,
  onSubmit,
  submitting,
}) {
  const setField = (key, value) => setForm({ ...form, [key]: value });

  const handleIssueChange = (issueId) => {
    const issue = (issues || []).find((row) => String(row.id) === String(issueId));
    setForm({
      ...form,
      issue_id: issueId,
      order_id: issue?.order_id ? String(issue.order_id) : form.order_id,
      project_id: issue?.project_id ? String(issue.project_id) : form.project_id,
      vendor_id: issue?.vendor_id ? String(issue.vendor_id) : form.vendor_id,
    });
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <DialogTitle>创建质检入库</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Field label="发料单">
              <select
                className="w-full rounded-md border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={form.issue_id}
                onChange={(e) => handleIssueChange(e.target.value)}
              >
                <option value="">请选择发料单</option>
                {(issues || []).map((issue) => (
                  <option key={issue.id} value={issue.id}>
                    {issue.issue_no || `#${issue.id}`}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="外协订单">
              <select
                className="w-full rounded-md border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={form.order_id}
                onChange={(e) => setField("order_id", e.target.value)}
              >
                <option value="">请选择订单</option>
                {(orders || []).map((order) => (
                  <option key={order.id} value={order.id}>
                    {order.order_no || order.order_title || `#${order.id}`}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="项目 ID">
              <Input
                value={form.project_id}
                onChange={(e) => setField("project_id", e.target.value)}
              />
            </Field>
            <Field label="外协商 ID">
              <Input
                value={form.vendor_id}
                onChange={(e) => setField("vendor_id", e.target.value)}
              />
            </Field>
            <Field label="预计回厂日">
              <Input
                type="date"
                value={form.expected_return_date}
                onChange={(e) => setField("expected_return_date", e.target.value)}
              />
            </Field>
            <Field label="图纸号">
              <Input
                value={form.drawing_no}
                onChange={(e) => setField("drawing_no", e.target.value)}
              />
            </Field>
            <Field label="件号">
              <Input
                value={form.part_no}
                onChange={(e) => setField("part_no", e.target.value)}
              />
            </Field>
            <Field label="收货数量">
              <Input
                type="number"
                value={form.received_qty}
                onChange={(e) => setField("received_qty", e.target.value)}
              />
            </Field>
            <Field label="合格数量">
              <Input
                type="number"
                value={form.qualified_qty}
                onChange={(e) => setField("qualified_qty", e.target.value)}
              />
            </Field>
            <Field label="不良数量">
              <Input
                type="number"
                value={form.defective_qty}
                onChange={(e) => setField("defective_qty", e.target.value)}
              />
            </Field>
            <Field label="返工数量">
              <Input
                type="number"
                value={form.rework_qty}
                onChange={(e) => setField("rework_qty", e.target.value)}
              />
            </Field>
            <Field label="报废数量">
              <Input
                type="number"
                value={form.scrap_qty}
                onChange={(e) => setField("scrap_qty", e.target.value)}
              />
            </Field>
            <Field label="扣款金额">
              <Input
                type="number"
                value={form.scrap_deduction}
                onChange={(e) => setField("scrap_deduction", e.target.value)}
              />
            </Field>
          </div>
        </DialogBody>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button onClick={onSubmit} disabled={submitting}>
            保存质检单
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
