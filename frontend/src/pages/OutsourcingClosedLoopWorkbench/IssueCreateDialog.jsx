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
import { PROCESS_TYPES, emptyIssueItem } from "./helpers";

function Field({ label, children }) {
  return (
    <label className="block space-y-1 text-sm">
      <span className="text-slate-300">{label}</span>
      {children}
    </label>
  );
}

function NativeSelect({ value, onChange, children }) {
  return (
    <select
      className="w-full rounded-md border border-white/10 bg-transparent px-3 py-2 text-sm"
      value={value}
      onChange={onChange}
    >
      {children}
    </select>
  );
}

export default function IssueCreateDialog({
  open,
  onOpenChange,
  form,
  setForm,
  orders,
  projects,
  vendors,
  onSubmit,
  submitting,
}) {
  const updateItem = (index, key, value) => {
    setForm((prev) => ({
      ...prev,
      items: prev.items.map((item, i) =>
        i === index ? { ...item, [key]: value } : item,
      ),
    }));
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>创建发料单</DialogTitle>
        </DialogHeader>
        <DialogBody>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Field label="外协订单">
              <NativeSelect
                value={form.order_id}
                onChange={(e) => setForm({ ...form, order_id: e.target.value })}
              >
                <option value="">请选择订单</option>
                {(orders || []).map((order) => (
                  <option key={order.id} value={order.id}>
                    {order.order_no || order.order_title || order.order_name || `#${order.id}`}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="项目">
              <NativeSelect
                value={form.project_id}
                onChange={(e) =>
                  setForm({ ...form, project_id: e.target.value })
                }
              >
                <option value="">请选择项目</option>
                {(projects || []).map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.project_code || project.code || ""}{" "}
                    {project.project_name || project.name || `#${project.id}`}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="外协商">
              <NativeSelect
                value={form.vendor_id}
                onChange={(e) => setForm({ ...form, vendor_id: e.target.value })}
              >
                <option value="">请选择外协商</option>
                {(vendors || []).map((vendor) => (
                  <option key={vendor.id} value={vendor.id}>
                    {vendor.vendor_name || vendor.name || `#${vendor.id}`}
                  </option>
                ))}
              </NativeSelect>
            </Field>
            <Field label="工序类型">
              <NativeSelect
                value={form.process_type}
                onChange={(e) =>
                  setForm({ ...form, process_type: e.target.value })
                }
              >
                {PROCESS_TYPES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          </div>
          <div className="mt-4 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium">发料明细</span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() =>
                  setForm((prev) => ({
                    ...prev,
                    items: [...prev.items, emptyIssueItem()],
                  }))
                }
              >
                增加明细
              </Button>
            </div>
            {(form.items || []).map((item, index) => (
              <div key={index} className="grid grid-cols-2 md:grid-cols-5 gap-2">
                <Input
                  placeholder="图纸号"
                  value={item.drawing_no}
                  onChange={(e) => updateItem(index, "drawing_no", e.target.value)}
                />
                <Input
                  placeholder="件号"
                  value={item.part_no}
                  onChange={(e) => updateItem(index, "part_no", e.target.value)}
                />
                <Input
                  placeholder="数量"
                  type="number"
                  value={item.quantity}
                  onChange={(e) => updateItem(index, "quantity", e.target.value)}
                />
                <Input
                  placeholder="重量"
                  type="number"
                  value={item.weight}
                  onChange={(e) => updateItem(index, "weight", e.target.value)}
                />
                <Input
                  placeholder="批次"
                  value={item.batch_no}
                  onChange={(e) => updateItem(index, "batch_no", e.target.value)}
                />
              </div>
            ))}
          </div>
        </DialogBody>
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            取消
          </Button>
          <Button onClick={onSubmit} disabled={submitting}>
            保存发料单
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
