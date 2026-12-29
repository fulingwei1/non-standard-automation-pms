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
import { outsourcingApi, projectApi } from "../../services/api";
import { outsourcingClosedLoopApi } from "../../services/api/procurement";
import IssueCreateDialog from "./IssueCreateDialog";
import {
  ISSUE_STATUS,
  emptyIssueForm,
  errorText,
  unwrapList,
} from "./helpers";

const toPayload = (form) => ({
  order_id: Number(form.order_id),
  project_id: Number(form.project_id),
  vendor_id: Number(form.vendor_id),
  process_type: form.process_type,
  items: (form.items || [])
    .filter((item) => item.drawing_no || item.part_no)
    .map((item) => ({
      drawing_no: item.drawing_no,
      part_no: item.part_no,
      quantity: Number(item.quantity || 0),
      weight: item.weight === "" ? null : Number(item.weight || 0),
      batch_no: item.batch_no,
      project_id: Number(form.project_id),
    })),
});

export default function IssueTab({ canCreate, canApprove }) {
  const [loading, setLoading] = useState(true);
  const [issues, setIssues] = useState([]);
  const [orders, setOrders] = useState([]);
  const [projects, setProjects] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(emptyIssueForm);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  const loadIssues = async () => {
    try {
      setLoading(true);
      const res = await outsourcingClosedLoopApi.issues.list({
        page: 1,
        page_size: 100,
      });
      setIssues(unwrapList(res));
    } catch (err) {
      console.error("Failed to load issue list:", err);
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  };

  const loadLookups = async () => {
    try {
      const [orderRes, projectRes, vendorRes] = await Promise.all([
        outsourcingApi.orders.list({ page_size: 200 }),
        projectApi.list({ page_size: 200 }),
        outsourcingApi.vendors.list({ page_size: 200 }),
      ]);
      setOrders(unwrapList(orderRes));
      setProjects(unwrapList(projectRes));
      setVendors(unwrapList(vendorRes));
    } catch (err) {
      console.error("Failed to load issue lookups:", err);
    }
  };

  useEffect(() => {
    loadIssues();
    loadLookups();
  }, []);

  const handleCreate = async () => {
    if (!form.order_id || !form.project_id || !form.vendor_id) {
      setError("请选择外协订单、项目和外协商");
      return;
    }
    const payload = toPayload(form);
    if (!payload.items.length || payload.items.some((item) => item.quantity <= 0)) {
      setError("请填写发料明细，且数量必须大于 0");
      return;
    }
    try {
      setSubmitting(true);
      setError("");
      await outsourcingClosedLoopApi.issues.create(payload);
      setOpen(false);
      setForm(emptyIssueForm());
      await loadIssues();
    } catch (err) {
      console.error("Failed to create issue:", err);
      setError(errorText(err));
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirm = async (id) => {
    try {
      setError("");
      await outsourcingClosedLoopApi.issues.confirm(id);
      await loadIssues();
    } catch (err) {
      console.error("Failed to confirm issue:", err);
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
            创建发料
          </Button>
        )}
      </div>
      <Card>
        <CardHeader>
          <CardTitle>外协发料单</CardTitle>
          <CardDescription>共 {issues.length} 张发料单</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-slate-400">加载中...</div>
          ) : issues.length === 0 ? (
            <div className="text-center py-8 text-slate-400">暂无发料单</div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>发料单号</TableHead>
                  <TableHead>订单</TableHead>
                  <TableHead>项目</TableHead>
                  <TableHead>外协商</TableHead>
                  <TableHead>工序</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {issues.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell className="font-mono text-sm">
                      {row.issue_no || `#${row.id}`}
                    </TableCell>
                    <TableCell>{row.order_no || row.order_id || "-"}</TableCell>
                    <TableCell>
                      {row.project_code || ""} {row.project_name || `#${row.project_id || "-"}`}
                    </TableCell>
                    <TableCell>{row.vendor_name || `#${row.vendor_id || "-"}`}</TableCell>
                    <TableCell>{row.process_type || "-"}</TableCell>
                    <TableCell>
                      <Badge variant="outline">
                        {ISSUE_STATUS[row.status] || row.status || "-"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      {(canCreate || canApprove) && row.status === "DRAFT" && (
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleConfirm(row.id)}
                        >
                          确认发料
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
      <IssueCreateDialog
        open={open}
        onOpenChange={setOpen}
        form={form}
        setForm={setForm}
        orders={orders}
        projects={projects}
        vendors={vendors}
        onSubmit={handleCreate}
        submitting={submitting}
      />
    </div>
  );
}
