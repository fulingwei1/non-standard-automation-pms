import { useCallback, useEffect, useState } from "react";
import { Building2, Download, RefreshCw } from "lucide-react";

import { PageHeader } from "../components/layout";
import { Button, Tabs, TabsContent, TabsList, TabsTrigger } from "../components/ui";
import { fixedAssetLifecycleApi } from "../services/api/fixedAssetLifecycle";

type Summary = {
  asset_total?: number;
  in_use?: number;
  idle?: number;
  pending_scrap?: number;
  disposed?: number;
  policy_deviation_pending?: number;
  conversion_pending?: number;
  disposal_pending?: number;
  audit_finding_count?: number;
};

function pickItems(res: { data?: any }) {
  return res?.data?.data?.items || res?.data?.items || [];
}

function pickData(res: { data?: any }) {
  return res?.data?.data || res?.data || null;
}

export default function FixedAssetLifecyclePage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [policies, setPolicies] = useState<any[]>([]);
  const [assets, setAssets] = useState<any[]>([]);
  const [runs, setRuns] = useState<any[]>([]);
  const [inventories, setInventories] = useState<any[]>([]);
  const [disposals, setDisposals] = useState<any[]>([]);
  const [conversions, setConversions] = useState<any[]>([]);
  const [audit, setAudit] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [s, p, a, r, inv, d, c, scan] = await Promise.all([
        fixedAssetLifecycleApi.summary(),
        fixedAssetLifecycleApi.listPolicies({ page: 1, page_size: 50 }),
        fixedAssetLifecycleApi.listAssets({ page: 1, page_size: 50 }),
        fixedAssetLifecycleApi.listDepreciationRuns({ page: 1, page_size: 20 }),
        fixedAssetLifecycleApi.listInventories({ page: 1, page_size: 20 }),
        fixedAssetLifecycleApi.listDisposals({ page: 1, page_size: 20 }),
        fixedAssetLifecycleApi.listConversions({ page: 1, page_size: 20 }),
        fixedAssetLifecycleApi.auditScan(),
      ]);
      setSummary(pickData(s));
      setPolicies(pickItems(p));
      setAssets(pickItems(a));
      setRuns(pickItems(r));
      setInventories(pickItems(inv));
      setDisposals(pickItems(d));
      setConversions(pickItems(c));
      setAudit(pickData(scan));
    } catch (e: any) {
      console.error("加载固定资产全生命周期失败:", e);
      setError(e.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const downloadAudit = async (fmt: "json" | "csv") => {
    const res = await fixedAssetLifecycleApi.auditExport(fmt);
    const blob = new Blob([res.data], {
      type: fmt === "csv" ? "text/csv" : "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `fal_audit_workpaper.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="固定资产全生命周期"
        subtitle="折旧政策 · 资产卡片 · 月折/盘点/处置 · 样机用途转换 · IPO 审计"
        icon={<Building2 className="h-6 w-6" />}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={loadAll}>
              <RefreshCw className="mr-2 h-4 w-4" />
              刷新
            </Button>
            <Button variant="outline" onClick={() => downloadAudit("csv")}>
              <Download className="mr-2 h-4 w-4" />
              导出 CSV
            </Button>
            <Button onClick={() => downloadAudit("json")}>
              <Download className="mr-2 h-4 w-4" />
              导出 JSON
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="text-sm text-muted-foreground">加载中…</div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4 lg:grid-cols-5">
            {[
              ["资产总数", summary?.asset_total],
              ["在用", summary?.in_use],
              ["闲置", summary?.idle],
              ["待报废", summary?.pending_scrap],
              ["审计发现", summary?.audit_finding_count],
            ].map(([label, value]) => (
              <div key={String(label)} className="rounded-lg border bg-white p-4">
                <div className="text-xs text-muted-foreground">{label}</div>
                <div className="mt-1 text-2xl font-semibold">{value ?? 0}</div>
              </div>
            ))}
          </div>

          <Tabs defaultValue="assets">
            <TabsList>
              <TabsTrigger value="assets">资产卡片</TabsTrigger>
              <TabsTrigger value="policies">折旧政策</TabsTrigger>
              <TabsTrigger value="depr">月度折旧</TabsTrigger>
              <TabsTrigger value="inventory">盘点</TabsTrigger>
              <TabsTrigger value="disposal">处置</TabsTrigger>
              <TabsTrigger value="conversion">样机转换</TabsTrigger>
              <TabsTrigger value="audit">审计扫描</TabsTrigger>
            </TabsList>

            <TabsContent value="assets" className="space-y-3">
              <SimpleTable
                columns={["编码", "名称", "主体", "原值", "净值", "状态", "偏离政策"]}
                rows={assets.map((r) => [
                  r.asset_code,
                  r.asset_name,
                  r.company_entity,
                  r.original_cost,
                  r.net_book_value,
                  r.status,
                  r.policy_deviation ? (r.deviation_approved ? "已审批" : "待审批") : "否",
                ])}
              />
            </TabsContent>

            <TabsContent value="policies">
              <SimpleTable
                columns={["政策编码", "类别", "年限", "残值率", "方法"]}
                rows={policies.map((r) => [
                  r.policy_code,
                  r.asset_category,
                  r.useful_life_years,
                  r.residual_rate,
                  r.depreciation_method,
                ])}
              />
            </TabsContent>

            <TabsContent value="depr">
              <SimpleTable
                columns={["批次", "期间", "资产数", "合计", "状态"]}
                rows={runs.map((r) => [
                  r.run_no,
                  r.period,
                  r.asset_count,
                  r.total_amount,
                  r.status,
                ])}
              />
            </TabsContent>

            <TabsContent value="inventory">
              <SimpleTable
                columns={["盘点单", "标题", "日期", "盘盈", "盘亏", "状态"]}
                rows={inventories.map((r) => [
                  r.inventory_no,
                  r.title,
                  r.inventory_date,
                  r.surplus_count,
                  r.deficit_count,
                  r.status,
                ])}
              />
            </TabsContent>

            <TabsContent value="disposal">
              <SimpleTable
                columns={["处置单", "资产", "类型", "净值", "收入", "损益", "状态"]}
                rows={disposals.map((r) => [
                  r.disposal_no,
                  r.asset_code,
                  r.disposal_type,
                  r.net_book_value,
                  r.disposal_proceeds,
                  r.gain_or_loss,
                  r.status,
                ])}
              />
            </TabsContent>

            <TabsContent value="conversion">
              <SimpleTable
                columns={["转换单", "路径", "源编号", "转换前净值", "后科目", "状态"]}
                rows={conversions.map((r) => [
                  r.conversion_no,
                  r.conversion_path,
                  r.source_ref,
                  r.before_net_value,
                  r.after_account,
                  r.status,
                ])}
              />
            </TabsContent>

            <TabsContent value="audit" className="space-y-3">
              <div className="text-sm text-muted-foreground">
                扫描时间：{audit?.scanned_at || "-"} · 发现数：
                {audit?.total_findings ?? 0}
              </div>
              <SimpleTable
                columns={["类型", "严重度", "资产", "主体", "说明"]}
                rows={[
                  ...(audit?.missing_acceptance || []),
                  ...(audit?.policy_inconsistency || []),
                  ...(audit?.long_idle_no_impairment || []),
                  ...(audit?.disposed_still_on_books || []),
                ].map((f: any) => [
                  f.finding_type,
                  f.severity,
                  f.asset_code || "-",
                  f.company_entity || "-",
                  f.message,
                ])}
              />
            </TabsContent>
          </Tabs>
        </>
      )}
    </div>
  );
}

function SimpleTable({
  columns,
  rows,
}: {
  columns: string[];
  rows: Array<Array<string | number | null | undefined>>;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border bg-white">
      <table className="min-w-full text-sm">
        <thead className="bg-slate-50 text-left">
          <tr>
            {columns.map((c) => (
              <th key={c} className="px-3 py-2 font-medium text-slate-600">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 ? (
            <tr>
              <td className="px-3 py-4 text-muted-foreground" colSpan={columns.length}>
                暂无数据
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => (
              <tr key={idx} className="border-t">
                {row.map((cell, i) => (
                  <td key={i} className="px-3 py-2">
                    {cell ?? "-"}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
