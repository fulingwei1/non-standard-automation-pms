import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
} from "../../components/ui";

export function ImpactBanner({ impact }) {
  if (!impact) return null;
  const tone =
    impact.level === "BLOCK"
      ? "border-red-300 bg-red-50 text-red-800"
      : impact.level === "WARN"
        ? "border-amber-300 bg-amber-50 text-amber-900"
        : "border-emerald-300 bg-emerald-50 text-emerald-900";
  return (
    <div className={`rounded-md border px-3 py-2 text-sm ${tone}`}>
      <strong>{impact.level}</strong> · {impact.message}
      <div className="mt-1 text-xs opacity-80">
        可用 {impact.available_qty} / 调后剩余 {impact.remaining_after}
      </div>
    </div>
  );
}

export function TransferForm({ form, setForm, impact, canEdit, onPreview, onSubmit }) {
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  return (
    <Card>
      <CardHeader>
        <CardTitle>发起调拨</CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-3">
          <div>
            <Label>源项目 ID</Label>
            <Input value={form.from_project_id} onChange={set("from_project_id")} onBlur={onPreview} />
          </div>
          <div>
            <Label>目标项目 ID</Label>
            <Input value={form.to_project_id} onChange={set("to_project_id")} />
          </div>
          <div>
            <Label>物料 ID</Label>
            <Input value={form.material_id} onChange={set("material_id")} onBlur={onPreview} />
          </div>
          <div>
            <Label>数量</Label>
            <Input value={form.quantity} onChange={set("quantity")} onBlur={onPreview} />
          </div>
          <div>
            <Label>单价</Label>
            <Input value={form.unit_price} onChange={set("unit_price")} />
          </div>
          <div>
            <Label>幂等键（可选）</Label>
            <Input value={form.idempotency_key} onChange={set("idempotency_key")} />
          </div>
        </div>
        <div>
          <Label>调拨原因</Label>
          <Textarea value={form.transfer_reason} onChange={set("transfer_reason")} />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.require_return}
            onChange={(e) => setForm({ ...form, require_return: e.target.checked })}
          />
          需原项目还料
        </label>
        <ImpactBanner impact={impact} />
        <Button disabled={!canEdit} onClick={onSubmit}>
          提交调拨申请
        </Button>
      </CardContent>
    </Card>
  );
}

export function TransferTable({ transfers, statusLabel, canEdit, onApprove, onExecute }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>调拨单列表</CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>单号</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>物料</TableHead>
              <TableHead>数量</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {transfers.map((row) => (
              <TableRow key={row.id}>
                <TableCell>{row.transfer_no}</TableCell>
                <TableCell>
                  {row.from_project_id} → {row.to_project_id}
                </TableCell>
                <TableCell>{row.material_code}</TableCell>
                <TableCell>{row.quantity}</TableCell>
                <TableCell>
                  <Badge variant="secondary">{statusLabel[row.status] || row.status}</Badge>
                </TableCell>
                <TableCell className="space-x-2">
                  {row.status === "PENDING" && canEdit ? (
                    <>
                      <Button size="sm" onClick={() => onApprove(row.id, true)}>
                        审批
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => onApprove(row.id, false)}>
                        驳回
                      </Button>
                    </>
                  ) : null}
                  {row.status === "APPROVED" && canEdit ? (
                    <Button size="sm" onClick={() => onExecute(row.id)}>
                      出库交接记账
                    </Button>
                  ) : null}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function CostPanel({ costs, onExport }) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between">
        <CardTitle>双边成本冲回 / 补计对账</CardTitle>
        <Button variant="outline" onClick={onExport}>
          导出 CSV
        </Button>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>调拨单</TableHead>
              <TableHead>物料</TableHead>
              <TableHead>金额</TableHead>
              <TableHead>源项目冲回</TableHead>
              <TableHead>目标项目补计</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {costs.map((row) => (
              <TableRow key={row.transfer_id}>
                <TableCell>{row.transfer_no}</TableCell>
                <TableCell>{row.material_code}</TableCell>
                <TableCell>{row.amount}</TableCell>
                <TableCell>{row.source_cost_amount}</TableCell>
                <TableCell>{row.target_cost_amount}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export function ReturnPanel({ form, setForm, returns, canEdit, onSubmit, onExport }) {
  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle>余料 / 坏料退库</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <Label>项目 ID</Label>
              <Input value={form.project_id} onChange={set("project_id")} />
            </div>
            <div>
              <Label>物料 ID</Label>
              <Input value={form.material_id} onChange={set("material_id")} />
            </div>
            <div>
              <Label>数量</Label>
              <Input value={form.quantity} onChange={set("quantity")} />
            </div>
            <div>
              <Label>原领用单价</Label>
              <Input value={form.unit_price} onChange={set("unit_price")} />
            </div>
          </div>
          <div>
            <Label>退料类型</Label>
            <Select
              value={form.return_type}
              onValueChange={(v) => setForm({ ...form, return_type: v })}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="GOOD">好料退公共仓</SelectItem>
                <SelectItem value="DEFECTIVE">不良隔离</SelectItem>
                <SelectItem value="STAGNANT">呆滞隔离</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button disabled={!canEdit} onClick={onSubmit}>
            确认退库冲回
          </Button>
        </CardContent>
      </Card>
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>退库流水</CardTitle>
          <Button variant="outline" onClick={onExport}>
            导出 CSV
          </Button>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>单号</TableHead>
                <TableHead>项目</TableHead>
                <TableHead>物料</TableHead>
                <TableHead>类型</TableHead>
                <TableHead>冲回金额</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {returns.map((row) => (
                <TableRow key={row.id}>
                  <TableCell>{row.return_no}</TableCell>
                  <TableCell>{row.project_id}</TableCell>
                  <TableCell>{row.material_code}</TableCell>
                  <TableCell>{row.return_type}</TableCell>
                  <TableCell>{row.amount}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
