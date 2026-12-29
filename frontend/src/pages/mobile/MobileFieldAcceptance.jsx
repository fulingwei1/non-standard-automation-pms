/**
 * Mobile Field Acceptance - 现场调试与验收移动端闭环
 * 功能：按项目查看验收单、更新检查项、上传客户签署件、回显终验状态
 */
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  AlertCircle,
  ArrowLeft,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  RefreshCw,
  Upload,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Card, CardContent } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import { cn } from "../../lib/utils";
import { acceptanceApi, projectApi } from "../../services/api";
import {
  EVIDENCE_TYPES,
  SEAL_TYPES,
  isMissingSignedEvidence,
  statusLabel,
  todayIsoDate,
} from "./mobileFieldAcceptanceHelpers";

export default function MobileFieldAcceptance() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const initialProjectId = searchParams.get("projectId") || "";

  const [loading, setLoading] = useState(true);
  const [projects, setProjects] = useState([]);
  const [orders, setOrders] = useState([]);
  const [selectedProjectId, setSelectedProjectId] = useState(initialProjectId);
  const [selectedOrder, setSelectedOrder] = useState(null);
  const [items, setItems] = useState([]);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [uploading, setUploading] = useState(false);
  const [issueNote, setIssueNote] = useState("");
  const [evidenceForm, setEvidenceForm] = useState({
    evidence_type: "FINAL_REPORT",
    seal_type: "CUSTOMER_OFFICIAL",
    customer_signed_at: todayIsoDate(),
    file: null,
  });

  useEffect(() => {
    fetchProjects();
  }, []);

  useEffect(() => {
    if (selectedProjectId) {
      fetchOrders(selectedProjectId);
    } else {
      setOrders([]);
      setSelectedOrder(null);
      setItems([]);
      setLoading(false);
    }
  }, [selectedProjectId]);

  const fetchProjects = async () => {
    try {
      const res = await projectApi.list({ page: 1, page_size: 100 });
      const list = res.data?.items || res.data || [];
      setProjects(list);
      if (!selectedProjectId && list.length > 0) {
        setSelectedProjectId(String(list[0].id));
      }
    } catch (err) {
      console.error("Failed to fetch projects:", err);
      setError("加载项目失败");
    }
  };

  const fetchOrders = async (projectId) => {
    try {
      setLoading(true);
      setError("");
      const res = await acceptanceApi.orders.list({
        project_id: Number(projectId),
        page: 1,
        page_size: 50,
      });
      const list = res.data?.items || res.data || [];
      setOrders(list);
      if (list.length > 0) {
        await openOrder(list[0].id);
      } else {
        setSelectedOrder(null);
        setItems([]);
      }
    } catch (err) {
      console.error("Failed to fetch acceptance orders:", err);
      setError(err.response?.data?.detail || "加载验收单失败");
    } finally {
      setLoading(false);
    }
  };

  const openOrder = async (orderId) => {
    try {
      setError("");
      const [orderRes, itemsRes] = await Promise.all([
        acceptanceApi.orders.get(orderId),
        acceptanceApi.orders.getItems(orderId),
      ]);
      const order = orderRes.data?.data || orderRes.data;
      const itemList = itemsRes.data?.items || itemsRes.data || [];
      setSelectedOrder(order);
      setItems(Array.isArray(itemList) ? itemList : []);
    } catch (err) {
      console.error("Failed to open acceptance order:", err);
      setError(err.response?.data?.detail || "加载验收单详情失败");
    }
  };

  const handleUpdateItem = async (itemId, resultStatus) => {
    try {
      setError("");
      await acceptanceApi.orders.updateItem(itemId, {
        result_status: resultStatus,
        remark: issueNote || undefined,
      });
      setSuccess("检查项已更新");
      if (selectedOrder?.id) await openOrder(selectedOrder.id);
    } catch (err) {
      console.error("Failed to update check item:", err);
      setError(err.response?.data?.detail || "更新检查项失败");
    }
  };

  const handleReportIssue = async () => {
    if (!selectedOrder?.id || !issueNote.trim()) {
      setError("请填写调试问题或进度说明");
      return;
    }
    try {
      setError("");
      await acceptanceApi.issues.create(selectedOrder.id, {
        issue_type: "OTHER",
        severity: "MINOR",
        description: issueNote.trim(),
        title: "现场调试记录",
      });
      setSuccess("调试问题已记录");
      setIssueNote("");
    } catch (err) {
      console.error("Failed to report issue:", err);
      setError(err.response?.data?.detail || "记录调试问题失败");
    }
  };

  const handleComplete = async () => {
    if (!selectedOrder?.id) return;
    try {
      setError("");
      await acceptanceApi.orders.complete(selectedOrder.id, {
        overall_result: "PASSED",
        conclusion: issueNote || "现场验收通过",
      });
      setSuccess("验收已提交完成");
      await openOrder(selectedOrder.id);
      await fetchOrders(selectedProjectId);
    } catch (err) {
      console.error("Failed to complete acceptance:", err);
      setError(err.response?.data?.detail || "完成验收失败");
    }
  };

  const handleUploadEvidence = async () => {
    if (!selectedOrder?.id) return;
    if (!evidenceForm.file) {
      setError("请拍照或选择客户签署件");
      return;
    }
    if (!evidenceForm.evidence_type || !evidenceForm.seal_type || !evidenceForm.customer_signed_at) {
      setError("请填写证据类型、盖章类型和客户签署日期");
      return;
    }
    try {
      setUploading(true);
      setError("");
      const formData = new FormData();
      formData.append("file", evidenceForm.file);
      formData.append("evidence_type", evidenceForm.evidence_type);
      formData.append("seal_type", evidenceForm.seal_type);
      formData.append("customer_signed_at", evidenceForm.customer_signed_at);
      await acceptanceApi.signOff(selectedOrder.id, formData);
      setSuccess("签署件已上传，终验状态已刷新");
      setEvidenceForm((prev) => ({ ...prev, file: null }));
      await openOrder(selectedOrder.id);
      await fetchOrders(selectedProjectId);
    } catch (err) {
      console.error("Failed to upload signed evidence:", err);
      setError(err.response?.data?.detail || "上传签署件失败");
    } finally {
      setUploading(false);
    }
  };

  const missingEvidence = isMissingSignedEvidence(selectedOrder);

  return (
    <div className="min-h-screen bg-slate-50 pb-24">
      <div className="sticky top-0 z-10 border-b border-slate-200 bg-white shadow-sm">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <Button variant="ghost" size="sm" className="p-2" onClick={() => navigate(-1)}>
              <ArrowLeft className="h-5 w-5" />
            </Button>
            <h1 className="text-lg font-semibold">现场调试与验收</h1>
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="p-2"
            onClick={() => selectedProjectId && fetchOrders(selectedProjectId)}
          >
            <RefreshCw className={cn("h-5 w-5", loading && "animate-spin")} />
          </Button>
        </div>
      </div>

      <div className="space-y-4 p-4">
        {error ? (
          <div className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        ) : null}
        {success ? (
          <div className="flex items-start gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{success}</span>
          </div>
        ) : null}

        <Card>
          <CardContent className="space-y-3 p-4">
            <label className="text-sm font-medium text-slate-700">选择项目</label>
            <Select value={selectedProjectId} onValueChange={setSelectedProjectId}>
              <SelectTrigger>
                <SelectValue placeholder="请选择项目" />
              </SelectTrigger>
              <SelectContent>
                {projects.map((project) => (
                  <SelectItem key={project.id} value={String(project.id)}>
                    {project.project_name || project.name || `项目 ${project.id}`}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </CardContent>
        </Card>

        <div className="space-y-3">
          <h2 className="text-sm font-semibold text-slate-700">调试 / 验收单</h2>
          {loading ? (
            <p className="text-sm text-slate-500">加载中...</p>
          ) : orders.length === 0 ? (
            <p className="text-sm text-slate-500">当前项目暂无验收单</p>
          ) : (
            orders.map((order) => {
              const missing = isMissingSignedEvidence(order);
              return (
                <button
                  key={order.id}
                  type="button"
                  onClick={() => openOrder(order.id)}
                  className={cn(
                    "w-full rounded-lg border bg-white p-3 text-left shadow-sm",
                    selectedOrder?.id === order.id
                      ? "border-blue-400 ring-1 ring-blue-200"
                      : "border-slate-200",
                    missing && "border-amber-400 bg-amber-50",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ClipboardCheck className="h-4 w-4 text-slate-500" />
                      <span className="font-medium text-slate-900">
                        {order.order_no || `#${order.id}`}
                      </span>
                    </div>
                    <span
                      className={cn(
                        "rounded px-2 py-0.5 text-xs",
                        missing
                          ? "bg-amber-100 text-amber-800"
                          : "bg-slate-100 text-slate-600",
                      )}
                    >
                      {statusLabel(order)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-slate-500">
                    {order.acceptance_type} · {order.machine_name || "未指定机台"}
                  </p>
                </button>
              );
            })
          )}
        </div>

        {selectedOrder ? (
          <>
            <Card>
              <CardContent className="space-y-3 p-4">
                <div className="flex items-center justify-between">
                  <h3 className="font-semibold text-slate-900">终验状态</h3>
                  <span className="text-sm text-slate-600">{statusLabel(selectedOrder)}</span>
                </div>
                <p className="text-sm text-slate-600">
                  生效日期：
                  {selectedOrder.officially_completed_at ||
                    selectedOrder.customer_signed_at ||
                    "尚未正式完成"}
                </p>
                {missingEvidence ? (
                  <p className="rounded bg-amber-50 px-2 py-1 text-sm text-amber-800">
                    缺少有效客户签署件，请补传证据类型、盖章类型与签署日期
                  </p>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardContent className="space-y-3 p-4">
                <h3 className="font-semibold text-slate-900">检查项</h3>
                {items.length === 0 ? (
                  <p className="text-sm text-slate-500">暂无检查项</p>
                ) : (
                  items.slice(0, 8).map((item) => (
                    <div
                      key={item.id}
                      className="flex items-center justify-between gap-2 rounded border border-slate-100 p-2"
                    >
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium">
                          {item.item_name || item.item_code || `项 ${item.id}`}
                        </p>
                        <p className="text-xs text-slate-500">
                          {item.result_status || "未检"}
                        </p>
                      </div>
                      <div className="flex gap-1">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleUpdateItem(item.id, "PASSED")}
                        >
                          通过
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleUpdateItem(item.id, "FAILED")}
                        >
                          不通过
                        </Button>
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardContent className="space-y-3 p-4">
                <h3 className="font-semibold text-slate-900">现场调试记录</h3>
                <Input
                  value={issueNote}
                  onChange={(e) => setIssueNote(e.target.value)}
                  placeholder="记录调试问题或进度"
                />
                <div className="grid grid-cols-2 gap-2">
                  <Button variant="outline" className="h-11" onClick={handleReportIssue}>
                    记录问题
                  </Button>
                  <Button className="h-11" onClick={handleComplete}>
                    完成验收
                  </Button>
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardContent className="space-y-3 p-4">
                <h3 className="font-semibold text-slate-900">客户签署件上传</h3>
                <Select
                  value={evidenceForm.evidence_type}
                  onValueChange={(value) =>
                    setEvidenceForm((prev) => ({ ...prev, evidence_type: value }))
                  }
                >
                  <SelectTrigger>
                    <SelectValue placeholder="证据类型" />
                  </SelectTrigger>
                  <SelectContent>
                    {EVIDENCE_TYPES.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Select
                  value={evidenceForm.seal_type}
                  onValueChange={(value) =>
                    setEvidenceForm((prev) => ({ ...prev, seal_type: value }))
                  }
                >
                  <SelectTrigger>
                    <SelectValue placeholder="盖章类型" />
                  </SelectTrigger>
                  <SelectContent>
                    {SEAL_TYPES.map((item) => (
                      <SelectItem key={item.value} value={item.value}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Input
                  type="date"
                  value={evidenceForm.customer_signed_at}
                  onChange={(e) =>
                    setEvidenceForm((prev) => ({
                      ...prev,
                      customer_signed_at: e.target.value,
                    }))
                  }
                />
                <label className="flex h-11 cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-slate-300 bg-slate-50 text-sm text-slate-600">
                  <Camera className="h-4 w-4" />
                  {evidenceForm.file ? evidenceForm.file.name : "拍照 / 选择签署件"}
                  <input
                    type="file"
                    accept="image/*,application/pdf"
                    capture="environment"
                    className="hidden"
                    onChange={(e) =>
                      setEvidenceForm((prev) => ({
                        ...prev,
                        file: e.target.files?.[0] || null,
                      }))
                    }
                  />
                </label>
                <Button
                  className="h-12 w-full text-base"
                  disabled={uploading}
                  onClick={handleUploadEvidence}
                >
                  <Upload className="mr-2 h-4 w-4" />
                  {uploading ? "上传中..." : "提交签署件"}
                </Button>
              </CardContent>
            </Card>
          </>
        ) : null}
      </div>
    </div>
  );
}
