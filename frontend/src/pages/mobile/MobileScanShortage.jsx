/**
 * Mobile Scan Shortage - 移动端扫码上报缺料
 * 扫工单码进入缺料表单；扫物料码带入物料；支持摄像头/PDA/手工
 */
import { useState, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  QrCode,
  Scan,
  Package,
  AlertCircle,
  Camera,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Card, CardContent } from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { mobileWorkshopApi } from "../../services/api";
import {
  detectBarcodeFromFile,
  extractErrorMessage,
  handleScannerKeyDown,
  unwrapApiData,
} from "./mobileScanHelpers";

export default function MobileScanShortage() {
  const navigate = useNavigate();
  const [scanInput, setScanInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [workOrder, setWorkOrder] = useState(null);
  const [error, setError] = useState("");
  const cameraInputRef = useRef(null);

  const handleScan = async (value) => {
    const input = String(value ?? scanInput).trim();
    if (!input) {
      setError("请输入工单号或物料编码");
      return;
    }

    try {
      setLoading(true);
      setError("");
      const res = await mobileWorkshopApi.resolveScan(input);
      const resolved = unwrapApiData(res);

      if (resolved.scan_type === "WO" && resolved.entity_id) {
        setWorkOrder(resolved.entity);
        navigate(`/mobile/shortage-report?workOrderId=${resolved.entity_id}`);
        return;
      }
      if (resolved.scan_type === "MAT" && resolved.entity_id) {
        navigate(`/mobile/shortage-report?materialId=${resolved.entity_id}`);
        return;
      }
      if (resolved.scan_type === "WS" && resolved.entity_id) {
        const code = encodeURIComponent(resolved.code || "");
        navigate(
          `/mobile/exception-report?workstationId=${resolved.entity_id}&workstationCode=${code}`,
        );
        return;
      }
      setError(resolved.message || "未识别有效扫码内容");
    } catch (err) {
      console.error("Failed to scan:", err);
      setError("查找失败: " + extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleCameraScan = async (file) => {
    const detected = await detectBarcodeFromFile(file);
    if (!detected.ok) {
      setError(detected.error);
      return;
    }
    setScanInput(detected.rawValue);
    await handleScan(detected.rawValue);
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
            <h1 className="text-lg font-semibold">扫码上报缺料</h1>
          </div>
        </div>
      </div>

      <div className="p-4 space-y-4">
        <Card>
          <CardContent className="pt-6">
            <div className="space-y-4">
              <div className="text-center">
                <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-red-50 mb-4">
                  <QrCode className="w-10 h-10 text-red-500" />
                </div>
                <h2 className="text-lg font-semibold mb-2">扫描工单/物料码</h2>
                <p className="text-sm text-slate-500">
                  支持摄像头 / PDA 扫码枪回车 / 手工输入
                </p>
              </div>

              <div className="space-y-3">
                <div className="flex gap-2">
                  <Input
                    value={scanInput}
                    onChange={(e) => setScanInput(e.target.value)}
                    onKeyDown={(e) =>
                      handleScannerKeyDown(e, (v) => handleScan(v))
                    }
                    placeholder="扫描或输入工单号 / 物料编码"
                    className="flex-1 text-lg"
                    autoFocus
                  />
                  <Button
                    onClick={() => handleScan()}
                    disabled={loading}
                    className="px-6"
                  >
                    <Scan className="w-5 h-5" />
                  </Button>
                </div>

                <Button
                  variant="outline"
                  className="w-full"
                  onClick={() => cameraInputRef.current?.click()}
                >
                  <Camera className="w-4 h-4 mr-2" />
                  打开相机扫码
                </Button>
                <input
                  ref={cameraInputRef}
                  type="file"
                  accept="image/*"
                  capture="environment"
                  className="hidden"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    await handleCameraScan(file);
                  }}
                />
              </div>
            </div>
          </CardContent>
        </Card>

        {error && (
          <div className="bg-red-50 border border-red-200 rounded-lg p-4 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-red-500 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <div className="text-sm font-medium text-red-800">{error}</div>
            </div>
          </div>
        )}

        {workOrder && (
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <h3 className="font-medium">工单信息</h3>
                  <Badge className="bg-blue-500">{workOrder.status}</Badge>
                </div>
                <div>
                  <div className="text-sm text-slate-500 mb-1">工单号</div>
                  <div className="font-mono text-base">
                    {workOrder.work_order_no}
                  </div>
                </div>
                <div>
                  <div className="text-sm text-slate-500 mb-1">任务名称</div>
                  <div className="font-medium text-base">
                    {workOrder.task_name}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardContent className="pt-6">
            <div className="space-y-3">
              <h3 className="font-medium mb-3">快捷操作</h3>
              <Button
                variant="outline"
                className="w-full justify-start"
                onClick={() => navigate("/mobile/shortage-report")}
              >
                <Package className="w-4 h-4 mr-2" />
                直接上报缺料（不扫码）
              </Button>
              <Button
                variant="outline"
                className="w-full justify-start"
                onClick={() => navigate("/mobile/my-shortage-reports")}
              >
                <Package className="w-4 h-4 mr-2" />
                我的上报记录 / 催料进度
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
