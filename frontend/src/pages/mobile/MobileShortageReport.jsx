/**
 * Mobile Shortage Report - 移动端缺料上报 + 一键催采购
 */
import { useState, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  Package,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Card, CardContent } from "../../components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../../components/ui/select";
import {
  productionApi,
  materialApi,
  mobileWorkshopApi,
} from "../../services/api";
import { extractErrorMessage, unwrapApiData } from "./mobileScanHelpers";

const urgentLevels = [
  { value: "NORMAL", label: "普通" },
  { value: "URGENT", label: "紧急" },
  { value: "CRITICAL", label: "特急" },
];

export default function MobileShortageReport() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const workOrderId = searchParams.get("workOrderId");
  const materialIdParam = searchParams.get("materialId");

  const [loading, setLoading] = useState(false);
  const [workOrder, setWorkOrder] = useState(null);
  const [materials, setMaterials] = useState([]);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [expediteInfo, setExpediteInfo] = useState(null);
  const [formData, setFormData] = useState({
    project_id: "",
    machine_id: "",
    material_id: materialIdParam || "",
    required_qty: 0,
    shortage_qty: 0,
    urgent_level: "URGENT",
    expected_arrival_date: "",
    report_location: "",
    remark: "",
  });

  useEffect(() => {
    if (workOrderId) {
      fetchWorkOrder();
    }
    fetchMaterials();
  }, [workOrderId]);

  const fetchWorkOrder = async () => {
    try {
      const res = await productionApi.workOrders.get(workOrderId);
      const order = unwrapApiData(res);
      setWorkOrder(order);
      setFormData((prev) => ({
        ...prev,
        project_id: order.project_id ? String(order.project_id) : "",
        machine_id: order.machine_id ? String(order.machine_id) : "",
        report_location:
          prev.report_location ||
          [order.workshop_name, order.workstation_name].filter(Boolean).join("/"),
      }));
    } catch (err) {
      console.error("Failed to fetch work order:", err);
      setError("获取工单失败: " + extractErrorMessage(err));
    }
  };

  const fetchMaterials = async () => {
    try {
      const res = await materialApi.list({ page: 1, page_size: 100 });
      const data = unwrapApiData(res);
      const materialsList = data?.items || data || [];
      setMaterials(Array.isArray(materialsList) ? materialsList : []);
    } catch (err) {
      console.error("Failed to fetch materials:", err);
    }
  };

  const handleMaterialChange = (materialId) => {
    setFormData((prev) => ({
      ...prev,
      material_id: materialId,
    }));
  };

  const handleSubmit = async () => {
    if (!formData.project_id) {
      setError("请先关联工单以获取项目，或从任务进入本页");
      return;
    }
    if (!formData.material_id) {
      setError("请选择物料");
      return;
    }
    if (!formData.shortage_qty || formData.shortage_qty <= 0) {
      setError("请填写缺料数量");
      return;
    }

    try {
      setLoading(true);
      setError("");

      const payload = {
        project_id: parseInt(formData.project_id, 10),
        machine_id: formData.machine_id
          ? parseInt(formData.machine_id, 10)
          : null,
        work_order_id: workOrderId ? parseInt(workOrderId, 10) : null,
        material_id: parseInt(formData.material_id, 10),
        required_qty: formData.required_qty || formData.shortage_qty,
        shortage_qty: formData.shortage_qty,
        urgent_level: formData.urgent_level,
        expected_arrival_date: formData.expected_arrival_date || null,
        report_location: formData.report_location || null,
        remark: formData.remark || null,
      };

      const res = await mobileWorkshopApi.shortageExpedite(payload);
      const info = unwrapApiData(res);
      setExpediteInfo(info);
      setSuccess(true);
      setTimeout(() => {
        navigate("/mobile/my-shortage-reports");
      }, 1600);
    } catch (err) {
      console.error("Failed to create shortage expedite:", err);
      setError("缺料催采失败: " + extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const selectedMaterial = (materials || []).find(
    (m) => String(m.id) === String(formData.material_id),
  );

  return (
    <div className="min-h-screen bg-slate-50">
      <div className="sticky top-0 z-10 bg-white border-b border-slate-200 shadow-sm">
        <div className="flex items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => navigate(-1)}
              className="p-2"
            >
              <ArrowLeft className="w-5 h-5" />
            </Button>
            <h1 className="text-lg font-semibold">缺料上报并催采</h1>
          </div>
        </div>
      </div>

      <div className="p-4 space-y-4">
        {workOrder && (
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-2">
                <div>
                  <div className="text-sm text-slate-500 mb-1">工单号</div>
                  <div className="font-mono text-sm">
                    {workOrder.work_order_no}
                  </div>
                </div>
                <div>
                  <div className="text-sm text-slate-500 mb-1">任务名称</div>
                  <div className="font-medium text-sm">
                    {workOrder.task_name}
                  </div>
                </div>
                <div>
                  <div className="text-sm text-slate-500 mb-1">项目</div>
                  <div className="text-sm">{workOrder.project_name || "-"}</div>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <div className="text-sm font-medium text-red-800">{error}</div>
            </div>
          </div>
        )}

        {success && (
          <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-4 space-y-1">
            <div className="flex items-center gap-3">
              <CheckCircle2 className="w-5 h-5 text-emerald-500" />
              <div className="text-sm font-medium text-emerald-800">
                缺料上报成功，已触发采购催料！
              </div>
            </div>
            {expediteInfo && (
              <div className="text-xs text-emerald-700 pl-8 space-y-0.5">
                <div>上报单: {expediteInfo.shortage_report_no}</div>
                <div>催料单: {expediteInfo.expedite_request_no}</div>
                <div>
                  状态: {expediteInfo.status} / 通知:{" "}
                  {expediteInfo.notify_status}
                </div>
                {expediteInfo.purchase_order_no && (
                  <div>关联采购单: {expediteInfo.purchase_order_no}</div>
                )}
                {expediteInfo.purchaser_name && (
                  <div>采购员: {expediteInfo.purchaser_name}</div>
                )}
              </div>
            )}
          </div>
        )}

        <Card>
          <CardContent className="pt-6">
            <div className="space-y-6">
              <div>
                <label className="text-sm font-medium mb-2 block">物料 *</label>
                <Select
                  value={
                    formData.material_id ? String(formData.material_id) : ""
                  }
                  onValueChange={handleMaterialChange}
                >
                  <SelectTrigger>
                    <SelectValue placeholder="请选择物料" />
                  </SelectTrigger>
                  <SelectContent>
                    {(materials || []).map((material) => (
                      <SelectItem
                        key={material.id}
                        value={String(material.id)}
                      >
                        {material.material_code} - {material.material_name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                {selectedMaterial && (
                  <div className="mt-2 bg-slate-50 rounded-lg p-3 space-y-1">
                    <div className="text-xs text-slate-500">物料编码</div>
                    <div className="font-mono text-sm">
                      {selectedMaterial.material_code}
                    </div>
                    <div className="text-xs text-slate-500">物料名称</div>
                    <div className="text-sm">
                      {selectedMaterial.material_name}
                    </div>
                  </div>
                )}
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  需求数量
                </label>
                <Input
                  type="number"
                  min="0"
                  value={formData.required_qty}
                  onChange={(e) =>
                    setFormData({
                      ...formData,
                      required_qty: parseInt(e.target.value, 10) || 0,
                    })
                  }
                  placeholder="0"
                  className="text-lg"
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  缺料数量 *
                </label>
                <Input
                  type="number"
                  min="1"
                  value={formData.shortage_qty}
                  onChange={(e) =>
                    setFormData({
                      ...formData,
                      shortage_qty: parseInt(e.target.value, 10) || 0,
                    })
                  }
                  placeholder="0"
                  className="text-lg"
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  期望到货日期
                </label>
                <Input
                  type="date"
                  value={formData.expected_arrival_date}
                  onChange={(e) =>
                    setFormData({
                      ...formData,
                      expected_arrival_date: e.target.value,
                    })
                  }
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  紧急程度
                </label>
                <Select
                  value={formData.urgent_level}
                  onValueChange={(value) =>
                    setFormData({ ...formData, urgent_level: value })
                  }
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {(urgentLevels || []).map((level) => (
                      <SelectItem key={level.value} value={level.value}>
                        {level.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  上报位置（可选）
                </label>
                <Input
                  value={formData.report_location}
                  onChange={(e) =>
                    setFormData({
                      ...formData,
                      report_location: e.target.value,
                    })
                  }
                  placeholder="车间/工位"
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  说明（可选）
                </label>
                <textarea
                  className="w-full min-h-[100px] p-3 border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
                  value={formData.remark}
                  onChange={(e) =>
                    setFormData({ ...formData, remark: e.target.value })
                  }
                  placeholder="填写缺料说明..."
                />
              </div>
            </div>
          </CardContent>
        </Card>

        <Button
          onClick={handleSubmit}
          disabled={loading}
          className="w-full bg-red-500 hover:bg-red-600 h-12 text-base"
        >
          <Package className="w-5 h-5 mr-2" />
          {loading ? "提交中..." : "一键上报并催采购"}
        </Button>
      </div>
    </div>
  );
}
