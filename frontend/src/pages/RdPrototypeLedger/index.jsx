import { useState } from "react";
import { Cpu, Download, Plus, RefreshCw, Search, Eye } from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Badge } from "../../components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "../../components/ui/dialog";
import { Label } from "../../components/ui/label";
import { Textarea } from "../../components/ui/textarea";
import { useRdPrototypeLedger } from "./hooks/useRdPrototypeLedger";
import { NEXT_STATUS, SOURCE_MAP, STATUS_MAP } from "./constants";

export default function RdPrototypeLedger() {
  const {
    loading,
    items,
    total,
    page,
    setPage,
    keyword,
    setKeyword,
    statusFilter,
    setStatusFilter,
    detail,
    setDetail,
    summary,
    formOpen,
    setFormOpen,
    statusOpen,
    setStatusOpen,
    fetchList,
    openDetail,
    handleCreate,
    handleChangeStatus,
    handleExport,
  } = useRdPrototypeLedger();

  const [form, setForm] = useState({
    name: "",
    spec_model: "",
    source: "SELF_MADE",
    material_cost: 0,
    custodian_name: "",
    storage_location: "",
    remark: "",
  });
  const [statusForm, setStatusForm] = useState({
    to_status: "",
    approval_ref: "",
    basis_note: "",
  });
  const [activeId, setActiveId] = useState(null);

  const onCreate = async () => {
    try {
      await handleCreate({
        ...form,
        material_cost: Number(form.material_cost) || 0,
      });
      setForm({
        name: "",
        spec_model: "",
        source: "SELF_MADE",
        material_cost: 0,
        custodian_name: "",
        storage_location: "",
        remark: "",
      });
    } catch (err) {
      alert(err.response?.data?.detail || err.message || "创建失败");
    }
  };

  const onStatusChange = async () => {
    try {
      await handleChangeStatus(activeId, statusForm);
      setStatusForm({ to_status: "", approval_ref: "", basis_note: "" });
    } catch (err) {
      alert(err.response?.data?.detail || err.message || "状态变更失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="研发样机台账"
        description="记录样机实物去向、领料成本归集与状态审计（IPO ZG-030）"
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={() => handleExport("csv")}>
              <Download className="h-4 w-4 mr-2" />
              CSV
            </Button>
            <Button variant="outline" onClick={() => handleExport("excel")}>
              <Download className="h-4 w-4 mr-2" />
              Excel
            </Button>
            <Button onClick={() => setFormOpen(true)}>
              <Plus className="h-4 w-4 mr-2" />
              新建样机
            </Button>
          </div>
        }
      />

      {summary.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {summary.slice(0, 3).map((row) => (
            <div
              key={row.rd_project_id || "none"}
              className="border border-border rounded-lg p-4 bg-background"
            >
              <div className="text-sm text-muted-foreground">
                {row.rd_project_name || "未关联项目"}
              </div>
              <div className="mt-1 text-lg font-medium">
                样机 {row.prototype_count} 台 · 成本{" "}
                {Number(row.total_material_cost || 0).toFixed(2)}
              </div>
              <div className="text-xs text-muted-foreground mt-1">
                残值回收率{" "}
                {row.residual_recovery_rate == null
                  ? "-"
                  : `${(row.residual_recovery_rate * 100).toFixed(1)}%`}
              </div>
            </div>
          ))}
        </div>
      )}

      <div className="flex gap-3 items-center">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="搜索编号/名称/保管人..."
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchList()}
          />
        </div>
        <Select
          value={statusFilter}
          onValueChange={(v) => {
            setStatusFilter(v);
            setPage(1);
          }}
        >
          <SelectTrigger className="w-40">
            <SelectValue placeholder="全部状态" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">全部状态</SelectItem>
            {Object.entries(STATUS_MAP).map(([k, v]) => (
              <SelectItem key={k} value={k}>
                {v.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Button variant="outline" size="icon" onClick={fetchList}>
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
        </Button>
      </div>

      <div className="border border-border rounded-lg overflow-hidden bg-background">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>样机编号</TableHead>
              <TableHead>名称</TableHead>
              <TableHead>来源</TableHead>
              <TableHead>归集成本</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>保管人</TableHead>
              <TableHead>存放位置</TableHead>
              <TableHead className="text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-8 text-muted-foreground">
                  加载中...
                </TableCell>
              </TableRow>
            ) : items.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-8 text-muted-foreground">
                  <Cpu className="h-8 w-8 mx-auto mb-2 opacity-40" />
                  暂无样机台账
                </TableCell>
              </TableRow>
            ) : (
              items.map((row) => (
                <TableRow key={row.id}>
                  <TableCell className="font-mono text-sm">{row.prototype_no}</TableCell>
                  <TableCell>{row.name}</TableCell>
                  <TableCell>{SOURCE_MAP[row.source] || row.source}</TableCell>
                  <TableCell>{Number(row.material_cost || 0).toFixed(2)}</TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={`${STATUS_MAP[row.status]?.color || ""} text-white text-xs`}
                    >
                      {STATUS_MAP[row.status]?.label || row.status}
                    </Badge>
                  </TableCell>
                  <TableCell>{row.custodian_name || "-"}</TableCell>
                  <TableCell>{row.storage_location || "-"}</TableCell>
                  <TableCell className="text-right space-x-1">
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => openDetail(row.id)}
                    >
                      <Eye className="h-4 w-4" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={!NEXT_STATUS[row.status]?.length}
                      onClick={() => {
                        setActiveId(row.id);
                        setStatusForm({
                          to_status: NEXT_STATUS[row.status]?.[0] || "",
                          approval_ref: "",
                          basis_note: "",
                        });
                        setStatusOpen(true);
                      }}
                    >
                      状态变更
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {total > 20 && (
        <div className="flex justify-between items-center text-sm text-muted-foreground">
          <span>共 {total} 条</span>
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              上一页
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page * 20 >= total}
              onClick={() => setPage(page + 1)}
            >
              下一页
            </Button>
          </div>
        </div>
      )}

      <Dialog open={formOpen} onOpenChange={setFormOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>新建样机</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>名称</Label>
              <Input
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
              />
            </div>
            <div>
              <Label>规格型号</Label>
              <Input
                value={form.spec_model}
                onChange={(e) => setForm({ ...form, spec_model: e.target.value })}
              />
            </div>
            <div>
              <Label>来源</Label>
              <Select
                value={form.source}
                onValueChange={(v) => setForm({ ...form, source: v })}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(SOURCE_MAP).map(([k, v]) => (
                    <SelectItem key={k} value={k}>
                      {v}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>物料归集成本</Label>
              <Input
                type="number"
                value={form.material_cost}
                onChange={(e) => setForm({ ...form, material_cost: e.target.value })}
              />
            </div>
            <div>
              <Label>保管人</Label>
              <Input
                value={form.custodian_name}
                onChange={(e) => setForm({ ...form, custodian_name: e.target.value })}
              />
            </div>
            <div>
              <Label>存放位置</Label>
              <Input
                value={form.storage_location}
                onChange={(e) =>
                  setForm({ ...form, storage_location: e.target.value })
                }
              />
            </div>
            <div>
              <Label>备注</Label>
              <Textarea
                value={form.remark}
                onChange={(e) => setForm({ ...form, remark: e.target.value })}
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setFormOpen(false)}>
              取消
            </Button>
            <Button onClick={onCreate} disabled={!form.name.trim()}>
              创建
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={statusOpen} onOpenChange={setStatusOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>样机状态变更</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>目标状态</Label>
              <Select
                value={statusForm.to_status}
                onValueChange={(v) =>
                  setStatusForm({ ...statusForm, to_status: v })
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {(
                    NEXT_STATUS[items.find((i) => i.id === activeId)?.status] || []
                  ).map((k) => (
                    <SelectItem key={k} value={k}>
                      {STATUS_MAP[k]?.label || k}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>审批/依据编号</Label>
              <Input
                value={statusForm.approval_ref}
                onChange={(e) =>
                  setStatusForm({ ...statusForm, approval_ref: e.target.value })
                }
              />
            </div>
            <div>
              <Label>依据说明</Label>
              <Textarea
                value={statusForm.basis_note}
                onChange={(e) =>
                  setStatusForm({ ...statusForm, basis_note: e.target.value })
                }
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setStatusOpen(false)}>
              取消
            </Button>
            <Button onClick={onStatusChange} disabled={!statusForm.to_status}>
              确认变更
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!detail} onOpenChange={(open) => !open && setDetail(null)}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>
              样机明细 · {detail?.prototype_no}
            </DialogTitle>
          </DialogHeader>
          {detail && (
            <div className="space-y-4 text-sm">
              <div className="grid grid-cols-2 gap-3">
                <div>名称：{detail.name}</div>
                <div>规格：{detail.spec_model || "-"}</div>
                <div>来源：{SOURCE_MAP[detail.source] || detail.source}</div>
                <div>
                  状态：{STATUS_MAP[detail.status]?.label || detail.status}
                </div>
                <div>成本：{Number(detail.material_cost || 0).toFixed(2)}</div>
                <div>保管人：{detail.custodian_name || "-"}</div>
                <div>位置：{detail.storage_location || "-"}</div>
                <div>入库：{detail.inbound_date || "-"}</div>
              </div>
              <div>
                <div className="font-medium mb-2">状态审计日志</div>
                <ul className="space-y-1 text-muted-foreground">
                  {(detail.status_logs || []).map((log) => (
                    <li key={log.id}>
                      {log.changed_at}: {log.from_status || "-"} → {log.to_status}
                      {log.basis_note ? `（${log.basis_note}）` : ""}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <div className="font-medium mb-2">入库与去向记录</div>
                <ul className="space-y-1 text-muted-foreground">
                  {(detail.movements || []).map((m) => (
                    <li key={m.id}>
                      {m.recorded_at}: {m.movement_type}
                      {m.note ? ` - ${m.note}` : ""}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
