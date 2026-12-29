/**
 * Mobile Scan Start - 移动端扫码开工
 * 摄像头扫码 / PDA 回车 / 手工输入；扫工单码直达开工
 */
import { useState, useEffect, useRef } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  ArrowLeft,
  QrCode,
  Scan,
  CheckCircle2,
  AlertCircle,
  Camera,
} from "lucide-react";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Card, CardContent } from "../../components/ui/card";
import { Badge } from "../../components/ui/badge";
import { productionApi, mobileWorkshopApi } from "../../services/api";
import {
  enqueueOfflineStartWorkReport,
  flushOfflineStartWorkReports,
  isLikelyOfflineStartError,
  readOfflineStartQueue,
} from "./mobileScanStartHelpers";
import {
  detectBarcodeFromFile,
  extractErrorMessage,
  handleScannerKeyDown,
  navigateFromScanResult,
  unwrapApiData,
} from "./mobileScanHelpers";

const statusConfigs = {
  PENDING: { label: "待派工", color: "bg-slate-500" },
  ASSIGNED: { label: "待开工", color: "bg-blue-500" },
  STARTED: { label: "已开始", color: "bg-amber-500" },
  PAUSED: { label: "已暂停", color: "bg-purple-500" },
};

export default function MobileScanStart() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const workOrderId = searchParams.get("workOrderId");
  const cameraInputRef = useRef(null);

  const [scanInput, setScanInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [workOrder, setWorkOrder] = useState(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [offlineQueued, setOfflineQueued] = useState(false);
  const [queuedCount, setQueuedCount] = useState(0);

  useEffect(() => {
    if (workOrderId) {
      fetchWorkOrder(workOrderId);
    }
  }, [workOrderId]);

  useEffect(() => {
    const refreshQueuedCount = () => {
      setQueuedCount(readOfflineStartQueue().length);
    };
    const replayQueuedStarts = async () => {
      if (navigator.onLine === false) {
        refreshQueuedCount();
        return;
      }
      const result = await flushOfflineStartWorkReports((payload) =>
        productionApi.workReports.start(payload),
      );
      setQueuedCount(result.remaining);
    };

    refreshQueuedCount();
    replayQueuedStarts();
    window.addEventListener("online", replayQueuedStarts);
    return () => window.removeEventListener("online", replayQueuedStarts);
  }, []);

  const fetchWorkOrder = async (id) => {
    try {
      setLoading(true);
      setError("");
      const res = await productionApi.workOrders.get(id);
      const order = unwrapApiData(res);

      if (order.status !== "ASSIGNED") {
        setError(
          `工单状态为"${statusConfigs[order.status]?.label || order.status}"，无法开工`,
        );
        setWorkOrder(order);
        return;
      }

      setWorkOrder(order);
    } catch (err) {
      console.error("Failed to fetch work order:", err);
      setError("查找工单失败: " + extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleScan = async (value) => {
    const input = String(value ?? scanInput).trim();
    if (!input) {
      setError("请输入或扫描工单号");
      return;
    }

    try {
      setLoading(true);
      setError("");
      setOfflineQueued(false);
      const res = await mobileWorkshopApi.resolveScan(input);
      const resolved = unwrapApiData(res);

      if (resolved.scan_type === "WS") {
        navigateFromScanResult(navigate, resolved);
        return;
      }
      if (resolved.scan_type === "MAT") {
        navigateFromScanResult(navigate, resolved);
        return;
      }
      if (resolved.scan_type !== "WO" || !resolved.entity_id) {
        setError(resolved.message || "未识别为工单码");
        return;
      }

      const orderRes = await productionApi.workOrders.get(resolved.entity_id);
      const order = unwrapApiData(orderRes);

      if (order.status !== "ASSIGNED") {
        if (order.status === "STARTED" || order.status === "PAUSED") {
          navigate(`/mobile/progress-report?workOrderId=${order.id}`);
          return;
        }
        setError(
          `工单状态为"${statusConfigs[order.status]?.label || order.status}"，无法开工`,
        );
        setWorkOrder(order);
        return;
      }

      setWorkOrder(order);
      setScanInput(order.work_order_no || input);
    } catch (err) {
      console.error("Failed to scan work order:", err);
      setError("查找工单失败: " + extractErrorMessage(err));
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

  const handleStart = async () => {
    if (!workOrder) {
      return;
    }

    try {
      setLoading(true);
      setError("");
      setOfflineQueued(false);
      await productionApi.workReports.start({
        work_order_id: workOrder.id,
        report_note: "",
      });
      setSuccess(true);
      setTimeout(() => {
        navigate("/mobile/tasks");
      }, 1500);
    } catch (err) {
      console.error("Failed to start work:", err);
      if (isLikelyOfflineStartError(err, navigator)) {
        enqueueOfflineStartWorkReport(workOrder, "", localStorage);
        setQueuedCount(readOfflineStartQueue().length);
        setOfflineQueued(true);
        setSuccess(true);
        setTimeout(() => {
          navigate("/mobile/tasks");
        }, 1500);
        return;
      }
      setError("开工失败: " + extractErrorMessage(err));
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
            <h1 className="text-lg font-semibold">扫码开工</h1>
          </div>
        </div>
      </div>

      <div className="p-4 space-y-4">
        {!workOrder && (
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-4">
                <div className="text-center">
                  <div className="inline-flex items-center justify-center w-20 h-20 rounded-full bg-blue-50 mb-4">
                    <QrCode className="w-10 h-10 text-blue-500" />
                  </div>
                  <h2 className="text-lg font-semibold mb-2">扫描工单二维码</h2>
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
                      placeholder="扫描或输入工单号 (WO:...)"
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
        )}

        {queuedCount > 0 && !success && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg p-4 flex items-start gap-3">
            <AlertCircle className="w-5 h-5 text-amber-500 flex-shrink-0 mt-0.5" />
            <div className="flex-1">
              <div className="text-sm font-medium text-amber-800">
                有 {queuedCount} 条离线开工待同步，恢复网络后自动补传
              </div>
            </div>
          </div>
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
          <div className="bg-emerald-50 border border-emerald-200 rounded-lg p-4 flex items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
            <div className="flex-1">
              <div className="text-sm font-medium text-emerald-800">
                {offlineQueued
                  ? "当前离线，开工请求已暂存，联网后自动补传"
                  : "开工成功！"}
              </div>
            </div>
          </div>
        )}

        {workOrder && !success && (
          <Card>
            <CardContent className="pt-6">
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <h2 className="text-lg font-semibold">工单信息</h2>
                  <Badge
                    className={
                      statusConfigs[workOrder.status]?.color || "bg-slate-500"
                    }
                  >
                    {statusConfigs[workOrder.status]?.label || workOrder.status}
                  </Badge>
                </div>

                <div className="space-y-3">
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
                  <div>
                    <div className="text-sm text-slate-500 mb-1">项目</div>
                    <div className="text-base">
                      {workOrder.project_name || "-"}
                    </div>
                  </div>
                  <div>
                    <div className="text-sm text-slate-500 mb-1">车间/工位</div>
                    <div className="text-base">
                      {workOrder.workshop_name || "-"} /{" "}
                      {workOrder.workstation_name || "-"}
                    </div>
                  </div>
                  <div>
                    <div className="text-sm text-slate-500 mb-1">计划数量</div>
                    <div className="font-medium text-base">
                      {workOrder.plan_qty || 0}
                    </div>
                  </div>
                </div>

                {workOrder.status === "ASSIGNED" && (
                  <div className="pt-4 border-t border-slate-200 space-y-2">
                    <Button
                      onClick={handleStart}
                      disabled={loading}
                      className="w-full bg-blue-500 hover:bg-blue-600 h-12 text-base"
                    >
                      {loading ? "开工中..." : "确认开工"}
                    </Button>
                    <Button
                      variant="outline"
                      className="w-full"
                      onClick={() =>
                        navigate(
                          `/mobile/material-requisition?workOrderId=${workOrder.id}`,
                        )
                      }
                    >
                      领料申请
                    </Button>
                  </div>
                )}
              </div>
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
