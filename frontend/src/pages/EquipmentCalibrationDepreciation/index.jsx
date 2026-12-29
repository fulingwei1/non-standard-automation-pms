import { useCallback, useEffect, useState } from "react";
import { Button, Input, Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui";
import { equipmentCalibrationApi } from "../../services/api/equipmentCalibrationDepreciation";
import AssetsTab from "./AssetsTab";
import DepreciationTab from "./DepreciationTab";
import HoursTab from "./HoursTab";
import { currentMonth, unwrapList } from "./utils";

export default function EquipmentCalibrationDepreciation() {
  const [tab, setTab] = useState("assets");
  const [assets, setAssets] = useState([]);
  const [hours, setHours] = useState([]);
  const [allocations, setAllocations] = useState([]);
  const [period, setPeriod] = useState(currentMonth());
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [assetForm, setAssetForm] = useState({
    asset_no: "",
    name: "",
    category: "INSTRUMENT",
    ownership_type: "SHARED",
    original_value: "120000",
    residual_rate: "0.05",
    depreciation_years: "10",
    calibration_cycle_days: "365",
    calibration_valid_until: "",
  });
  const [hourForm, setHourForm] = useState({
    asset_id: "",
    period: currentMonth(),
    target_type: "RD_PROJECT",
    target_code: "",
    target_name: "",
    hours: "",
  });
  const [certForm, setCertForm] = useState({
    asset_id: "",
    certificate_no: "",
    calibrated_at: "",
    valid_until: "",
  });

  const loadAssets = useCallback(async () => {
    const res = await equipmentCalibrationApi.listAssets({ page: 1, page_size: 100 });
    setAssets(unwrapList(res));
  }, []);

  const loadHours = useCallback(async () => {
    const res = await equipmentCalibrationApi.listMachineHours({
      period,
      page: 1,
      page_size: 100,
    });
    setHours(unwrapList(res));
  }, [period]);

  const loadAllocations = useCallback(async () => {
    const res = await equipmentCalibrationApi.listDepreciation(period);
    const payload = res?.data?.data || res?.data || res || [];
    setAllocations(Array.isArray(payload) ? payload : []);
  }, [period]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      await Promise.all([loadAssets(), loadHours(), loadAllocations()]);
    } catch (e) {
      console.error(e);
      setError(e.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [loadAssets, loadHours, loadAllocations]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const onCreateAsset = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await equipmentCalibrationApi.createAsset({
        ...assetForm,
        original_value: Number(assetForm.original_value),
        residual_rate: Number(assetForm.residual_rate),
        depreciation_years: Number(assetForm.depreciation_years),
        calibration_cycle_days: Number(assetForm.calibration_cycle_days),
        calibration_valid_until: assetForm.calibration_valid_until || null,
      });
      setMessage("台账已创建");
      await loadAssets();
    } catch (err) {
      setError(err.response?.data?.detail || "创建台账失败");
    }
  };

  const onPreUse = async (assetId) => {
    setError("");
    setMessage("");
    try {
      const res = await equipmentCalibrationApi.preUseCheck(assetId, {
        purpose: "inspection",
      });
      const data = res?.data?.data || res?.data || res;
      setMessage(data.message || "校验通过");
      await loadAssets();
    } catch (err) {
      const detail = err.response?.data?.detail;
      const msg =
        typeof detail === "object" ? detail.message : detail || "使用前校验拦截";
      setError(msg);
      await loadAssets();
    }
  };

  const onUploadCert = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await equipmentCalibrationApi.uploadCertificate(Number(certForm.asset_id), {
        certificate_no: certForm.certificate_no,
        calibrated_at: certForm.calibrated_at,
        valid_until: certForm.valid_until || null,
      });
      setMessage("校准证书已上传，状态已复检");
      await loadAssets();
    } catch (err) {
      setError(err.response?.data?.detail || "上传证书失败");
    }
  };

  const onCreateHour = async (e) => {
    e.preventDefault();
    setError("");
    setMessage("");
    try {
      await equipmentCalibrationApi.createMachineHour({
        asset_id: Number(hourForm.asset_id),
        period: hourForm.period,
        target_type: hourForm.target_type,
        target_code: hourForm.target_code,
        target_name: hourForm.target_name || null,
        hours: Number(hourForm.hours),
      });
      setMessage("机时已登记");
      await loadHours();
    } catch (err) {
      setError(err.response?.data?.detail || "机时登记失败");
    }
  };

  const onGenerate = async () => {
    setError("");
    setMessage("");
    try {
      await equipmentCalibrationApi.generateDepreciation({ period });
      setMessage(`已生成 ${period} 月折旧分摊底稿`);
      await loadAllocations();
    } catch (err) {
      setError(err.response?.data?.detail || "生成分摊失败");
    }
  };

  const onExport = async () => {
    setError("");
    try {
      const res = await equipmentCalibrationApi.exportDepreciationCsv(period);
      const blob = new Blob([res.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `depreciation_${period}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      setMessage("CSV 已导出");
    } catch (err) {
      setError(err.response?.data?.detail || "导出失败");
    }
  };

  return (
    <div className="space-y-6 p-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          设备校准与研发折旧分摊
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          仪器台账校准到期拦截 · 共用设备机时 · 直线法月折旧 IPO 分摊底稿
        </p>
      </div>

      {(error || message) && (
        <div
          className={`rounded-md px-3 py-2 text-sm ${
            error ? "bg-rose-50 text-rose-700" : "bg-emerald-50 text-emerald-700"
          }`}
        >
          {error || message}
        </div>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          核算月份
          <Input
            type="month"
            className="mt-1 w-44"
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
        </label>
        <Button variant="outline" onClick={refresh} disabled={loading}>
          刷新
        </Button>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="grid w-full grid-cols-3">
          <TabsTrigger value="assets">仪器台账</TabsTrigger>
          <TabsTrigger value="hours">机时登记</TabsTrigger>
          <TabsTrigger value="depr">月度折旧分摊</TabsTrigger>
        </TabsList>

        <TabsContent value="assets">
          <AssetsTab
            assets={assets}
            assetForm={assetForm}
            setAssetForm={setAssetForm}
            certForm={certForm}
            setCertForm={setCertForm}
            onCreateAsset={onCreateAsset}
            onUploadCert={onUploadCert}
            onPreUse={onPreUse}
          />
        </TabsContent>

        <TabsContent value="hours">
          <HoursTab
            assets={assets}
            hours={hours}
            hourForm={hourForm}
            setHourForm={setHourForm}
            onCreateHour={onCreateHour}
          />
        </TabsContent>

        <TabsContent value="depr">
          <DepreciationTab
            allocations={allocations}
            onGenerate={onGenerate}
            onExport={onExport}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
