import { useEffect, useState } from "react";
import { Plus } from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../../components/ui/table";
import { formatDate } from "../../lib/utils";
import { outsourcingApi } from "../../services/api";
import { outsourcingClosedLoopApi } from "../../services/api/procurement";
import QcCreateDialog from "./QcCreateDialog";
import { QC_STATUS, emptyQcForm, errorText, unwrapList } from "./helpers";

const toPayload = (form) => ({
  issue_id: form.issue_id ? Number(form.issue_id) : null,
  order_id: Number(form.order_id),
  project_id: Number(form.project_id),
  vendor_id: Number(form.vendor_id),
  expected_return_date: form.expected_return_date || null,
  items: [
    {
      drawing_no: form.drawing_no || null,
      part_no: form.part_no || null,
      received_qty: Number(form.received_qty || form.qualified_qty || 0),
      qualified_qty: Number(form.qualified_qty || 0),
      defective_qty: Number(form.defective_qty || 0),
      rework_qty: Number(form.rework_qty || 0),
      scrap_qty: Number(form.scrap_qty || 0),
      scrap_deduction: Number(form.scrap_deduction || 0),
    },
  ],
});

export default function QcInboundTab({ canCreate, canApprove }) {
  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState([]);
  const [issues, setIssues] = useState([]);
  const [orders, setOrders] = useState([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(emptyQcForm);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const loadRows = async () => {
    try {
      setLoading(true);
      const res = await outsourcingClosedLoopApi.qcInbounds.list({
        page: 1,
        page_size: 100,
      });
      setRows(unwrapList(res));
    } catch (err) {
      console.error("Failed to load QC inbounds:", err);
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRows();
    outsourcingClosedLoopApi.issues
      .list({ page: 1, page_size: 200 })
      .then((res) => setIssues(unwrapList(res)))
      .catch((err) => console.error("Failed to load issues for QC:", err));
    outsourcingApi.orders
      .list({ page_size: 200 })
      .then((res) => setOrders(unwrapList(res)))
      .catch((err) => console.error("Failed to load orders for QC:", err));
  }, []);

  const handleCreate = async () => {
    if (!form.order_id || !form.project_id || !form.vendor_id) {
      setError("请选择发料单或补齐订单、项目和外协商");
      return;
    }
    try {
      setSubmitting(true);
      setError("");
      await outsourcingClosedLoopApi.qcInbounds.create(toPayload(form));
      setOpen(false);
      setForm(emptyQcForm());
      await loadRows();
    } catch (err) {
      console.error("Failed to create QC inbound:", err);
      setError(errorText(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirm = async (id) => {
    try {
      setError("");
      await outsourcingClosedLoopApi.qcInbounds.confirm(id);
      await loadRows();
    } catch (err) {
      console.error("Failed to confirm QC inbound:", err);
      setError(errorText(err));
    }
  };

  return (
    <div className="space-y-4">
      {error && (
        <div role="alert" className="text-sm text-red-400">
          {error}
        </div>
      )}
      <div className="flex justify-end">
        {canCreate && (
          <Button onClick={() => setOpen(true)}>
            <Plus className="w-4 h-4 mr-2" />
            创建质检入库
          </Button>
        )}
      </div>
      <Card>
        <CardHeader>
          <CardTitle>质检入库</CardTitle>
          <CardDescription>共 {rows.length} 张质检单</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-slate-400">加载中...</div>
          ) : rows.length === 0 ? (
            <div className="text-center py-8 text-slate-400">暂无质检入库</div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>质检单号</TableHead>
                  <TableHead>合格</TableHead>
                  <TableHead>不良</TableHead>
                  <TableHead>返工</TableHead>
                  <TableHead>报废</TableHead>
                  <TableHead>扣款</TableHead>
                  <TableHead>预计回厂日</TableHead>
                  <TableHead>逾期天数</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell className="font-mono text-sm">
                      {row.inbound_no || `#${row.id}`}
                    </TableCell>
                    <TableCell>{row.qualified_qty ?? 0}</TableCell>
                    <TableCell>{row.defective_qty ?? 0}</TableCell>
                    <TableCell>{row.rework_qty ?? 0}</TableCell>
                    <TableCell>{row.scrap_qty ?? 0}</TableCell>
                    <TableCell>{row.scrap_deduction ?? row.deduction_amount ?? 0}</TableCell>
                    <TableCell>
                      {row.expected_return_date
                        ? formatDate(row.expected_return_date)
                        : "-"}
                    </TableCell>
                    <TableCell>{row.overdue_days ?? 0}</TableCell>
                    <TableCell>
                      <Badge variant="outline">
                        {QC_STATUS[row.status] || row.status || "-"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      {(canCreate || canApprove) && row.status === "DRAFT" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleConfirm(row.id)}
                        >
                          确认入库
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <QcCreateDialog
        open={open}
        onOpenChange={setOpen}
        form={form}
        setForm={setForm}
        issues={issues}
        orders={orders}
        onSubmit={handleCreate}
        submitting={submitting}
      />
    </div>
  );
}
