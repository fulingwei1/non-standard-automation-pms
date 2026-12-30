import { useCallback, useEffect, useState } from "react";
import { Download, PackageSearch, RefreshCw } from "lucide-react";

import { PageHeader } from "../../components/layout";
import { Button, Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { ipoInventoryComplianceApi as api } from "../../services/api/ipoInventoryCompliance";
import ConsumptionTab from "./ConsumptionTab";
import ShippedGoodsTab from "./ShippedGoodsTab";
import StaleVarianceTab from "./StaleVarianceTab";
import SummaryCards from "./SummaryCards";

function unwrap(res) {
  return res?.data?.data ?? res?.data ?? res;
}

export default function IpoInventoryCompliancePage() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const canRead = hasPermission("finance:inventory_compliance:read");
  const canWrite = hasPermission("finance:inventory_compliance:write");

  const [summary, setSummary] = useState(null);
  const [shipped, setShipped] = useState({ items: [], aging_summary: [], total: 0 });
  const [stale, setStale] = useState({ items: [], total: 0 });
  const [variances, setVariances] = useState([]);
  const [alerts, setAlerts] = useState({ items: [], total: 0 });
  const [category, setCategory] = useState("");
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const loadAll = useCallback(async () => {
    if (!canRead) return;
    setLoading(true);
    setError("");
    try {
      const [sumRes, shippedRes, staleRes, varRes, alertRes] = await Promise.all([
        api.summary(),
        api.listShippedGoods({ page: 1, page_size: 50 }),
        api.listStaleAging({ page: 1, page_size: 50 }),
        api.listStocktakeVariances({ page: 1, page_size: 50 }),
        api.listConsumptionAlerts({ page: 1, page_size: 50, red_only: true }),
      ]);
      setSummary(unwrap(sumRes));
      setShipped(unwrap(shippedRes) || { items: [], aging_summary: [], total: 0 });
      setStale(unwrap(staleRes) || { items: [], total: 0 });
      const varData = unwrap(varRes);
      setVariances(varData?.items || []);
      setAlerts(unwrap(alertRes) || { items: [], total: 0 });
    } catch (e) {
      console.error("加载存货账实核查失败:", e);
      setError(e.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [canRead]);

  useEffect(() => {
    if (permLoading || !canRead) return undefined;
    loadAll();
    return undefined;
  }, [permLoading, canRead, loadAll]);

  const runScan = async () => {
    if (!canWrite || busy) return;
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const res = await api.runSnapshot({ notes: "IPO 存货账实核查扫描" });
      const snap = unwrap(res);
      setMsg(`已生成快照 ${snap?.snapshot_no || ""}`);
      await loadAll();
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "扫描失败");
    } finally {
      setBusy(false);
    }
  };

  const exportFile = async (fmt) => {
    try {
      const res = await api.exportWorkpaper({ fmt });
      const blob = new Blob([res.data], {
        type: fmt === "csv" ? "text/csv;charset=utf-8" : "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo_inventory_compliance.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "导出失败");
    }
  };

  const filterAlerts = async (cat) => {
    setCategory(cat);
    try {
      const res = await api.listConsumptionAlerts({
        page: 1,
        page_size: 50,
        red_only: true,
        ...(cat ? { category: cat } : {}),
      });
      setAlerts(unwrap(res) || { items: [], total: 0 });
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "筛选失败");
    }
  };

  const createVariance = async (payload) => {
    if (!canWrite) return;
    setBusy(true);
    setError("");
    try {
      await api.createStocktakeVariance(payload);
      setMsg("已登记盘点账实差异");
      await loadAll();
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "登记失败");
    } finally {
      setBusy(false);
    }
  };

  const updateVariance = async (id, body) => {
    if (!canWrite) return;
    try {
      await api.updateStocktakeVariance(id, body);
      await loadAll();
    } catch (e) {
      setError(e.response?.data?.detail || e.message || "更新失败");
    }
  };

  if (permLoading) {
    return <p className="p-6 text-slate-600">正在核对权限…</p>;
  }
  if (!canRead) {
    return (
      <p className="p-6 text-slate-600">
        当前账号缺少 finance:inventory_compliance:read 权限。
      </p>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="IPO 存货账实核查"
        subtitle="发出商品超期未验收 · 在途/呆滞库龄 · 项目异常耗用"
        icon={<PackageSearch className="h-6 w-6" />}
        actions={
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={loadAll} disabled={loading}>
              <RefreshCw className="mr-2 h-4 w-4" />
              刷新
            </Button>
            {canWrite ? (
              <Button onClick={runScan} disabled={busy}>
                执行核查扫描
              </Button>
            ) : null}
            <Button variant="outline" onClick={() => exportFile("csv")}>
              <Download className="mr-2 h-4 w-4" />
              导出 CSV
            </Button>
            <Button variant="outline" onClick={() => exportFile("json")}>
              <Download className="mr-2 h-4 w-4" />
              导出 JSON
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}
      {msg ? (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          {msg}
        </div>
      ) : null}

      <SummaryCards summary={summary} loading={loading} />

      <Tabs defaultValue="shipped">
        <TabsList>
          <TabsTrigger value="shipped">发出商品超期未验收</TabsTrigger>
          <TabsTrigger value="stale">在途/呆滞与账实差异</TabsTrigger>
          <TabsTrigger value="consumption">项目异常耗用核查</TabsTrigger>
        </TabsList>
        <TabsContent value="shipped" className="mt-4">
          <ShippedGoodsTab data={shipped} loading={loading} />
        </TabsContent>
        <TabsContent value="stale" className="mt-4">
          <StaleVarianceTab
            stale={stale}
            variances={variances}
            canWrite={canWrite}
            busy={busy}
            onCreateVariance={createVariance}
            onUpdateVariance={updateVariance}
          />
        </TabsContent>
        <TabsContent value="consumption" className="mt-4">
          <ConsumptionTab
            data={alerts}
            category={category}
            onFilter={filterAlerts}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
