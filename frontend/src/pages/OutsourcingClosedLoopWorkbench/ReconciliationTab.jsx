import { useEffect, useState } from "react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  CardDescription,
} from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Badge } from "../../components/ui/badge";
import { Input } from "../../components/ui/input";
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
import {
  RECON_STATUS,
  downloadBlob,
  emptyReconForm,
  errorText,
  unwrapList,
} from "./helpers";

export default function ReconciliationTab({ canCreate, canApprove }) {
  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [projects, setProjects] = useState([]);
  const [form, setForm] = useState(emptyReconForm);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState(null);

  const loadRows = async () => {
    try {
      setLoading(true);
      const res = await outsourcingClosedLoopApi.reconciliations.list({
        page: 1,
        page_size: 100,
      });
      setRows(unwrapList(res));
    } catch (err) {
      console.error("Failed to load reconciliations:", err);
      setError(errorText(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRows();
    Promise.all([
      outsourcingApi.vendors.list({ page_size: 200 }),
      projectApi.list({ page_size: 200 }),
    ])
      .then(([vendorRes, projectRes]) => {
        setVendors(unwrapList(vendorRes));
        setProjects(unwrapList(projectRes));
      })
      .catch((err) => console.error("Failed to load recon lookups:", err));
  }, []);

  const handleGenerate = async () => {
    if ((!form.vendor_id && !form.project_id) || !form.period_start || !form.period_end) {
      setError("请选择供应商或项目，并填写对账期间");
      return;
    }
    try {
      setError("");
      await outsourcingClosedLoopApi.reconciliations.generate({
        vendor_id: form.vendor_id ? Number(form.vendor_id) : null,
        project_id: form.project_id ? Number(form.project_id) : null,
        period_start: form.period_start,
        period_end: form.period_end,
      });
      setForm(emptyReconForm());
      await loadRows();
    } catch (err) {
      console.error("Failed to generate reconciliation:", err);
      setError(errorText(err));
    }
  };

  const handleConfirm = async (id) => {
    try {
      setBusyId(id);
      setError("");
      await outsourcingClosedLoopApi.reconciliations.confirm(id);
      await loadRows();
    } catch (err) {
      console.error("Failed to confirm reconciliation:", err);
      setError(errorText(err));
    } finally {
      setBusyId(null);
    }
  };

  const handleExport = async (id) => {
    try {
      setBusyId(id);
      setError("");
      const res = await outsourcingClosedLoopApi.reconciliations.exportCsv(id);
      downloadBlob(res.data, `outsourcing-reconciliation-${id}.csv`);
    } catch (err) {
      console.error("Failed to export reconciliation CSV:", err);
      setError(errorText(err));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      {error && (
        <div role="alert" className="text-sm text-red-400">
          {error}
        </div>
      )}
      {canCreate && (
        <Card>
          <CardHeader>
            <CardTitle>生成对账单</CardTitle>
            <CardDescription>按供应商 + 期间，或按项目生成</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
              <select
                aria-label="对账供应商"
                className="rounded-md border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={form.vendor_id}
                onChange={(e) => setForm({ ...form, vendor_id: e.target.value })}
              >
                <option value="">选择供应商</option>
                {vendors.map((vendor) => (
                  <option key={vendor.id} value={vendor.id}>
                    {vendor.vendor_name || vendor.name || `#${vendor.id}`}
                  </option>
                ))}
              </select>
              <select
                aria-label="对账项目"
                className="rounded-md border border-white/10 bg-transparent px-3 py-2 text-sm"
                value={form.project_id}
                onChange={(e) => setForm({ ...form, project_id: e.target.value })}
              >
                <option value="">选择项目（可选）</option>
                {projects.map((project) => (
                  <option key={project.id} value={project.id}>
                    {project.project_name || project.name || `#${project.id}`}
                  </option>
                ))}
              </select>
              <Input
                type="date"
                aria-label="期间开始"
                value={form.period_start}
                onChange={(e) =>
                  setForm({ ...form, period_start: e.target.value })
                }
              />
              <Input
                type="date"
                aria-label="期间结束"
                value={form.period_end}
                onChange={(e) => setForm({ ...form, period_end: e.target.value })}
              />
            </div>
            <div className="mt-3">
              <Button onClick={handleGenerate}>生成对账单</Button>
            </div>
          </CardContent>
        </Card>
      )}
      <Card>
        <CardHeader>
          <CardTitle>对账单列表</CardTitle>
          <CardDescription>共 {rows.length} 张对账单</CardDescription>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="text-center py-8 text-slate-400">加载中...</div>
          ) : rows.length === 0 ? (
            <div className="text-center py-8 text-slate-400">暂无对账单</div>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>对账单号</TableHead>
                  <TableHead>供应商</TableHead>
                  <TableHead>项目</TableHead>
                  <TableHead>期间</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead className="text-right">操作</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell className="font-mono text-sm">
                      {row.statement_no || row.recon_no || `#${row.id}`}
                    </TableCell>
                    <TableCell>{row.vendor_name || row.vendor_id || "-"}</TableCell>
                    <TableCell>{row.project_name || row.project_id || "-"}</TableCell>
                    <TableCell>
                      {row.period_start || "-"} ~ {row.period_end || "-"}
                    </TableCell>
                    <TableCell>
                      <Badge variant="outline">
                        {RECON_STATUS[row.status] || row.status || "-"}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <div className="flex justify-end gap-2">
                        {canApprove && row.status !== "LOCKED" && (
                          <Button
                            size="sm"
                            variant="outline"
                            disabled={busyId === row.id}
                            onClick={() => handleConfirm(row.id)}
                          >
                            确认锁定
                          </Button>
                        )}
                        <Button
                          size="sm"
                          variant="outline"
                          disabled={busyId === row.id}
                          onClick={() => handleExport(row.id)}
                        >
                          CSV 导出
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
