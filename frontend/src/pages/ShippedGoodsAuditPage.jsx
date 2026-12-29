import { useCallback, useEffect, useState } from "react";
import { Download, Package, RefreshCw } from "lucide-react";

import { PageHeader } from "../components/layout";
import { Button, Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui";
import { shippedGoodsAuditApi } from "../services/api/shippedGoodsAudit";
import ConfirmationTab from "./ShippedGoodsAudit/ConfirmationTab";
import CountTab from "./ShippedGoodsAudit/CountTab";
import LedgerTab from "./ShippedGoodsAudit/LedgerTab";
import SummaryCards from "./ShippedGoodsAudit/SummaryCards";

export default function ShippedGoodsAuditPage() {
  const [summary, setSummary] = useState(null);
  const [ledgers, setLedgers] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [letters, setLetters] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [variances, setVariances] = useState([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [s, l, c, lettersRes, t, v] = await Promise.all([
        shippedGoodsAuditApi.summary(),
        shippedGoodsAuditApi.listLedgers({ page: 1, page_size: 50 }),
        shippedGoodsAuditApi.listCampaigns({ page: 1, page_size: 20 }),
        shippedGoodsAuditApi.listLetters({ page: 1, page_size: 50 }),
        shippedGoodsAuditApi.listCountTasks({ page: 1, page_size: 50 }),
        shippedGoodsAuditApi.listVariances({ page: 1, page_size: 50 }),
      ]);
      setSummary(s.data?.data || s.data);
      setLedgers(l.data?.data?.items || []);
      setCampaigns(c.data?.data?.items || []);
      setLetters(lettersRes.data?.data?.items || []);
      setTasks(t.data?.data?.items || []);
      setVariances(v.data?.data?.items || []);
    } catch (e) {
      console.error("加载发出商品审计失败:", e);
      setError(e.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const downloadWorkpaper = async () => {
    const res = await shippedGoodsAuditApi.exportWorkpaper("zip");
    const blob = new Blob([res.data], { type: "application/zip" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ipo_shipped_goods_workpaper.zip";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="发出商品审计"
        subtitle="发出商品台账 · IPO 函证 · 存货盘点差异闭环"
        icon={<Package className="h-6 w-6" />}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={loadAll}>
              <RefreshCw className="mr-2 h-4 w-4" />
              刷新
            </Button>
            <Button onClick={downloadWorkpaper}>
              <Download className="mr-2 h-4 w-4" />
              导出 IPO 底稿
            </Button>
          </div>
        }
      />

      {error && (
        <div className="rounded-md border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      <SummaryCards summary={summary} />

      {loading ? (
        <div className="text-sm text-muted-foreground">加载中…</div>
      ) : (
        <Tabs defaultValue="ledgers">
          <TabsList>
            <TabsTrigger value="ledgers">发出商品台账</TabsTrigger>
            <TabsTrigger value="confirmations">年底函证追踪</TabsTrigger>
            <TabsTrigger value="counts">存货盘点与差异审批</TabsTrigger>
          </TabsList>
          <TabsContent value="ledgers" className="mt-4">
            <LedgerTab
              ledgers={ledgers}
              onRefresh={async () => {
                await shippedGoodsAuditApi.refreshOverdue();
                await loadAll();
              }}
              onCreate={async (data) => {
                await shippedGoodsAuditApi.createLedger(data);
                await loadAll();
              }}
            />
          </TabsContent>
          <TabsContent value="confirmations" className="mt-4">
            <ConfirmationTab
              campaigns={campaigns}
              letters={letters}
              onCreateCampaign={async (data) => {
                await shippedGoodsAuditApi.createCampaign(data);
                await loadAll();
              }}
              onGenerate={async (id) => {
                await shippedGoodsAuditApi.generateLetters(id, {
                  send_date: new Date().toISOString().slice(0, 10),
                });
                await loadAll();
              }}
              onUpdateLetter={async (id, data) => {
                await shippedGoodsAuditApi.updateLetter(id, data);
                await loadAll();
              }}
            />
          </TabsContent>
          <TabsContent value="counts" className="mt-4">
            <CountTab
              tasks={tasks}
              variances={variances}
              onCreateTask={async (data) => {
                await shippedGoodsAuditApi.createCountTask(data);
                await loadAll();
              }}
              onSubmitVariance={async (id) => {
                await shippedGoodsAuditApi.submitVariance(id);
                await loadAll();
              }}
              onApprove={async (id, kind) => {
                if (kind === "warehouse") {
                  await shippedGoodsAuditApi.warehouseApprove(id, { note: "仓库复核通过" });
                } else {
                  await shippedGoodsAuditApi.financeApprove(id, { note: "财务审批通过" });
                }
                await loadAll();
              }}
            />
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
