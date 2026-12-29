/**
 * Mobile Exception Report - 移动端异常上报
 * 拍照/相册多选、压缩预览、删除重拍、提交绑定异常单并回显
 */
import { useState, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  AlertTriangle,
  Camera,
  X,
  CheckCircle2,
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
import { productionApi, mobileWorkshopApi } from "../../services/api";
import {
  compressImageFile,
  extractErrorMessage,
  readImagePreview,
  unwrapApiData,
} from "./mobileScanHelpers";

const exceptionTypes = [
  { value: "QUALITY", label: "质量问题" },
  { value: "EQUIPMENT", label: "设备故障" },
  { value: "MATERIAL", label: "物料问题" },
  { value: "PROCESS", label: "工艺问题" },
  { value: "SAFETY", label: "安全问题" },
  { value: "OTHER", label: "其他" },
];

const urgentLevels = [
  { value: "LOW", label: "低" },
  { value: "MEDIUM", label: "中" },
  { value: "HIGH", label: "高" },
  { value: "URGENT", label: "紧急" },
];

export default function MobileExceptionReport() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const workOrderId = searchParams.get("workOrderId");
  const workstationId = searchParams.get("workstationId");
  const workstationCode = searchParams.get("workstationCode");

  const [loading, setLoading] = useState(false);
  const [workOrder, setWorkOrder] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [photos, setPhotos] = useState([]);
  const [uploadedPhotos, setUploadedPhotos] = useState([]);
  const [formData, setFormData] = useState({
    exception_type: "",
    urgent_level: "MEDIUM",
    description: "",
    location: workstationCode || "",
  });

  useEffect(() => {
    if (workOrderId) {
      fetchWorkOrder();
    }
  }, [workOrderId]);

  const fetchWorkOrder = async () => {
    try {
      const res = await productionApi.workOrders.get(workOrderId);
      setWorkOrder(unwrapApiData(res));
    } catch (err) {
      console.error("Failed to fetch work order:", err);
    }
  };

  const handlePhotoUpload = async (e) => {
    const files = Array.from(e.target.files || []);
    e.target.value = "";
    for (const file of files) {
      try {
        const compressed = await compressImageFile(file);
        const previewUrl = await readImagePreview(compressed);
        setPhotos((prev) => [
          ...prev,
          {
            id: `${Date.now()}-${Math.random().toString(16).slice(2)}`,
            url: previewUrl,
            file: compressed,
          },
        ]);
      } catch (err) {
        console.error("Photo preview failed:", err);
        setError("图片处理失败，请重试");
      }
    }
  };

  const handleSubmit = async () => {
    if (!formData.exception_type) {
      setError("请选择异常类型");
      return;
    }
    if (!formData.description.trim()) {
      setError("请填写异常描述");
      return;
    }

    try {
      setLoading(true);
      setError("");
      const levelMap = {
        LOW: "MINOR",
        MEDIUM: "MINOR",
        HIGH: "MAJOR",
        URGENT: "CRITICAL",
      };

      const exceptionLabel =
        (exceptionTypes || []).find((t) => t.value === formData.exception_type)
          ?.label || formData.exception_type;

      const title = `${
        workOrder?.work_order_no ? `${workOrder.work_order_no} - ` : ""
      }${exceptionLabel}`;

      const locationNote = [
        formData.location ? `位置：${formData.location}` : "",
        workstationId ? `工位ID：${workstationId}` : "",
      ]
        .filter(Boolean)
        .join("\n");

      const createRes = await productionApi.exceptions.create({
        work_order_id: workOrderId ? parseInt(workOrderId, 10) : null,
        project_id: workOrder?.project_id || null,
        workshop_id: workOrder?.workshop_id || null,
        exception_type: formData.exception_type,
        exception_level: levelMap[formData.urgent_level] || "MINOR",
        title,
        description: formData.description,
        remark: locationNote || null,
      });
      const created = unwrapApiData(createRes);
      const exceptionId = created?.id;

      let boundPhotos = [];
      if (exceptionId && photos.length > 0) {
        const uploadRes = await mobileWorkshopApi.uploadExceptionPhotos(
          exceptionId,
          photos.map((p) => p.file),
        );
        boundPhotos = unwrapApiData(uploadRes) || [];
        if (!Array.isArray(boundPhotos)) {
          boundPhotos = boundPhotos?.items || [];
        }
        setUploadedPhotos(boundPhotos);
      }

      setSuccess(true);
      setTimeout(() => {
        if (exceptionId) {
          navigate(`/mobile/tasks`);
        } else {
          navigate("/mobile/tasks");
        }
      }, 1500);
    } catch (err) {
      console.error("Failed to report exception:", err);
      setError("异常上报失败: " + extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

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
            <h1 className="text-lg font-semibold">异常上报</h1>
          </div>
        </div>
      </div>

      <div className="p-4 space-y-4">
        {(workOrder || workstationCode) && (
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-2">
                {workOrder && (
                  <>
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
                  </>
                )}
                {workstationCode && (
                  <div>
                    <div className="text-sm text-slate-500 mb-1">工位</div>
                    <div className="font-mono text-sm">{workstationCode}</div>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        )}

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <AlertTriangle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <div className="text-sm font-medium text-red-800">{error}</div>
            </div>
          </div>
        )}

        {success && (
          <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-4 flex items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
            <div className="flex-1">
              <div className="text-sm font-medium text-emerald-800">
                异常上报成功
                {uploadedPhotos.length
                  ? `，已上传 ${uploadedPhotos.length} 张现场照片`
                  : ""}
                ！
              </div>
            </div>
          </div>
        )}

        <Card>
          <CardContent className="pt-6">
            <div className="space-y-6">
              <div>
                <label className="text-sm font-medium mb-2 block">
                  异常类型 *
                </label>
                <Select
                  value={formData.exception_type}
                  onValueChange={(value) =>
                    setFormData({ ...formData, exception_type: value })
                  }
                >
                  <SelectTrigger>
                    <SelectValue placeholder="请选择异常类型" />
                  </SelectTrigger>
                  <SelectContent>
                    {(exceptionTypes || []).map((type) => (
                      <SelectItem key={type.value} value={type.value}>
                        {type.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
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
                  异常描述 *
                </label>
                <textarea
                  className="w-full min-h-[120px] p-3 border rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
                  value={formData.description}
                  onChange={(e) =>
                    setFormData({ ...formData, description: e.target.value })
                  }
                  placeholder="详细描述异常情况..."
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  发生位置（可选）
                </label>
                <Input
                  value={formData.location}
                  onChange={(e) =>
                    setFormData({ ...formData, location: e.target.value })
                  }
                  placeholder="车间/工位"
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-2 block">
                  现场拍照（可多张）
                </label>
                <div className="space-y-2">
                  <input
                    type="file"
                    accept="image/*"
                    capture="environment"
                    multiple
                    onChange={handlePhotoUpload}
                    className="hidden"
                    id="photo-upload-exception"
                  />
                  <label
                    htmlFor="photo-upload-exception"
                    className="flex items-center justify-center gap-2 px-4 py-3 border-2 border-dashed rounded-lg cursor-pointer hover:bg-slate-50 transition-colors"
                  >
                    <Camera className="w-5 h-5 text-slate-400" />
                    <span className="text-sm text-slate-600">
                      拍照 / 相册多选
                    </span>
                  </label>
                  {photos.length > 0 && (
                    <div className="grid grid-cols-3 gap-2">
                      {(photos || []).map((photo) => (
                        <div
                          key={photo.id}
                          className="relative aspect-square rounded-lg overflow-hidden"
                        >
                          <img
                            src={photo.url}
                            alt="exception preview"
                            className="w-full h-full object-cover"
                          />
                          <button
                            type="button"
                            onClick={() =>
                              setPhotos((prev) =>
                                (prev || []).filter((p) => p.id !== photo.id),
                              )
                            }
                            className="absolute top-1 right-1 p-1 bg-red-500 text-white rounded-full"
                          >
                            <X className="w-3 h-3" />
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  {uploadedPhotos.length > 0 && (
                    <div className="text-xs text-emerald-600">
                      已回显上传 {uploadedPhotos.length} 张：
                      {(uploadedPhotos || [])
                        .map((p) => p.original_filename || p.id)
                        .join(", ")}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </CardContent>
        </Card>

        <Button
          onClick={handleSubmit}
          disabled={loading}
          className="w-full bg-red-500 hover:bg-red-600 h-12 text-base"
        >
          <AlertTriangle className="w-5 h-5 mr-2" />
          {loading ? "提交中..." : "提交异常"}
        </Button>
      </div>
    </div>
  );
}
