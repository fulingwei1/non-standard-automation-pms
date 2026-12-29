import { useState } from "react";
import { Download, Plus, Recycle, RefreshCw, Search, Eye } from "lucide-react";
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
import { useRdScrapDisposalLedger } from "./hooks/useRdScrapDisposalLedger";
import { DISPOSAL_METHOD_MAP, SCRAP_STATUS_MAP } from "./constants";

export default function RdScrapDisposalLedger() {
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
    formOpen,
    setFormOpen,
    fetchList,
    openDetail,
    handleCreate,
    handleSubmit,
    handleApprove,
    handleDispose,
    handleExport,
  } = useRdScrapDisposalLedger();

  const [form, setForm] = useState({
    scrap_reason: "",
    technical_conclusion: "",
    book_cost: 0,
    residual_value_assessed: 0,
    disposal_method: "SALE",
    prototype_id: "",
    remark: "",
  });
  const [disposeOpen, setDisposeOpen] = useState(false);
  const [disposeForm, setDisposeForm] = useState({
    disposal_method: "SALE",
    residual_received_amount: 0,
    voucher_no: "",
    attachment_refs: "",
  });
  const [activeId, setActiveId] = useState(null);

  const onCreate = async () => {
    try {
      const payload = {
        scrap_reason: form.scrap_reason,
        technical_conclusion: form.technical_conclusion || undefined,
        book_cost: Number(form.book_cost) || 0,
        residual_value_assessed: Number(form.residual_value_assessed) || 0,
        disposal_method: form.disposal_method,
        remark: form.remark || undefined,
      };
      if (form.prototype_id) payload.prototype_id = Number(form.prototype_id);
      await handleCreate(payload);
      setForm({
        scrap_reason: "",
        technical_conclusion: "",
        book_cost: 0,
        residual_value_assessed: 0,
        disposal_method: "SALE",
        prototype_id: "",
        remark: "",
      });
    } catch (err) {
      alert(err.response?.data?.detail || err.message || "创建失败");
    }
  };

  const onDispose = async () => {
    try {
      await handleDispose(activeId, {
        ...disposeForm,
        residual_received_amount: Number(disposeForm.residual_received_amount) || 0,
      });
      setDisposeOpen(false);
    } catch (err) {
      alert(err.response?.data?.detail || err.message || "处置失败");
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="研发报废处置台账"
        description="样机/废料报废审批、残值评估与财务入账闭环（IPO ZG-031）"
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
              新建报废单
            </Button>
          </div>
        }
      />

      <div className="flex gap-3 items-center">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
          <Input
            className="pl-9"
            placeholder="搜索单号/原因/凭证号..."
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
            {Object.entries(SCRAP_STATUS_MAP).map(([k, v]) => (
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
              <TableHead>报废单号</TableHead>
              <TableHead>样机ID</TableHead>
              <TableHead>账面成本</TableHead>
              <TableHead>残值评估</TableHead>
              <TableHead>处置方式</TableHead>
              <TableHead>状态</TableHead>
              <TableHead className="text-right">操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={7} className="text-center py-8 text-muted-foreground">
                  加载中...
                </TableCell>
              </TableRow>
            ) : items.length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} className="text-center py-8 text-muted-foreground">
                  <Recycle className="h-8 w-8 mx-auto mb-2 opacity-40" />
                  暂无报废台账
                </TableCell>
              </TableRow>
            ) : (
              items.map((row) => (
                <TableRow key={row.id}>
                  <TableCell className="font-mono text-sm">{row.scrap_no}</TableCell>
                  <TableCell>{row.prototype_id || "-"}</TableCell>
                  <TableCell>{Number(row.book_cost || 0).toFixed(2)}</TableCell>
                  <TableCell>
                    {Number(row.residual_value_assessed || 0).toFixed(2)}
                  </TableCell>
                  <TableCell>
                    {DISPOSAL_METHOD_MAP[row.disposal_method] ||
                      row.disposal_method ||
                      "-"}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={`${SCRAP_STATUS_MAP[row.status]?.color || ""} text-white text-xs`}
                    >
                      {SCRAP_STATUS_MAP[row.status]?.label || row.status}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right space-x-1">
                    <Button variant="ghost" size="sm" onClick={() => openDetail(row.id)}>
                      <Eye className="h-4 w-4" />
                    </Button>
                    {row.status === "DRAFT" && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() =>
                          handleSubmit(row.id).catch((err) =>
                            alert(err.response?.data?.detail || err.message)
                          )
                        }
                      >
                        提交审批
                      </Button>
                    )}
                    {row.status === "PENDING" && (
                      <>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() =>
                            handleApprove(row.id, true, "同意报废").catch((err) =>
                              alert(err.response?.data?.detail || err.message)
                            )
                          }
                        >
                          通过
                        </Button>
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() =>
                            handleApprove(row.id, false, "退回修改").catch((err) =>
                              alert(err.response?.data?.detail || err.message)
                            )
                          }
                        >
                          驳回
                        </Button>
                      </>
                    )}
                    {row.status === "APPROVED" && (
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setActiveId(row.id);
                          setDisposeForm({
                            disposal_method: row.disposal_method || "SALE",
                            residual_received_amount: row.residual_value_assessed || 0,
                            voucher_no: "",
                            attachment_refs: "",
                          });
                          setDisposeOpen(true);
                        }}
                      >
                        执行处置
                      </Button>
                    )}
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
            <DialogTitle>新建报废单</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>报废原因</Label>
              <Textarea
                value={form.scrap_reason}
                onChange={(e) => setForm({ ...form, scrap_reason: e.target.value })}
              />
            </div>
            <div>
              <Label>技术鉴定结论</Label>
              <Textarea
                value={form.technical_conclusion}
                onChange={(e) =>
                  setForm({ ...form, technical_conclusion: e.target.value })
                }
              />
            </div>
            <div>
              <Label>关联样机ID（可选）</Label>
              <Input
                value={form.prototype_id}
                onChange={(e) => setForm({ ...form, prototype_id: e.target.value })}
              />
            </div>
            <div>
              <Label>账面成本</Label>
              <Input
                type="number"
                value={form.book_cost}
                onChange={(e) => setForm({ ...form, book_cost: e.target.value })}
              />
            </div>
            <div>
              <Label>残值评估</Label>
              <Input
                type="number"
                value={form.residual_value_assessed}
                onChange={(e) =>
                  setForm({ ...form, residual_value_assessed: e.target.value })
                }
              />
            </div>
            <div>
              <Label>拟处置方式</Label>
              <Select
                value={form.disposal_method}
                onValueChange={(v) => setForm({ ...form, disposal_method: v })}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(DISPOSAL_METHOD_MAP).map(([k, v]) => (
                    <SelectItem key={k} value={k}>
                      {v}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setFormOpen(false)}>
              取消
            </Button>
            <Button onClick={onCreate} disabled={!form.scrap_reason.trim()}>
              创建
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={disposeOpen} onOpenChange={setDisposeOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>执行报废处置</DialogTitle>
          </DialogHeader>
          <div className="space-y-3">
            <div>
              <Label>处置方式</Label>
              <Select
                value={disposeForm.disposal_method}
                onValueChange={(v) =>
                  setDisposeForm({ ...disposeForm, disposal_method: v })
                }
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(DISPOSAL_METHOD_MAP).map(([k, v]) => (
                    <SelectItem key={k} value={k}>
                      {v}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>残值回款金额</Label>
              <Input
                type="number"
                value={disposeForm.residual_received_amount}
                onChange={(e) =>
                  setDisposeForm({
                    ...disposeForm,
                    residual_received_amount: e.target.value,
                  })
                }
              />
            </div>
            <div>
              <Label>财务入账凭证号</Label>
              <Input
                value={disposeForm.voucher_no}
                onChange={(e) =>
                  setDisposeForm({ ...disposeForm, voucher_no: e.target.value })
                }
              />
            </div>
            <div>
              <Label>附件记录</Label>
              <Textarea
                value={disposeForm.attachment_refs}
                onChange={(e) =>
                  setDisposeForm({
                    ...disposeForm,
                    attachment_refs: e.target.value,
                  })
                }
              />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDisposeOpen(false)}>
              取消
            </Button>
            <Button onClick={onDispose}>确认处置</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog open={!!detail} onOpenChange={(open) => !open && setDetail(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader>
            <DialogTitle>报废单明细 · {detail?.scrap_no}</DialogTitle>
          </DialogHeader>
          {detail && (
            <div className="space-y-2 text-sm">
              <div>状态：{SCRAP_STATUS_MAP[detail.status]?.label || detail.status}</div>
              <div>报废原因：{detail.scrap_reason}</div>
              <div>技术鉴定：{detail.technical_conclusion || "-"}</div>
              <div>账面成本：{Number(detail.book_cost || 0).toFixed(2)}</div>
              <div>
                残值评估：{Number(detail.residual_value_assessed || 0).toFixed(2)}
              </div>
              <div>
                处置方式：
                {DISPOSAL_METHOD_MAP[detail.disposal_method] ||
                  detail.disposal_method ||
                  "-"}
              </div>
              <div>
                残值回款：{Number(detail.residual_received_amount || 0).toFixed(2)}
              </div>
              <div>凭证号：{detail.voucher_no || "-"}</div>
              <div>附件：{detail.attachment_refs || "-"}</div>
              <div>审批意见：{detail.approval_remark || "-"}</div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
