import { useEffect, useState } from "react";
import { PageHeader } from "../components/layout";
import { Button, Card, CardContent, Input, Badge } from "../components/ui";
import { rdTaxLedgerApi } from "../services/api";
import {
  AlertTriangle,
  Download,
  FileText,
  RefreshCw,
  Users,
} from "lucide-react";

const STATUS_LABEL = {
  DRAFT: "草稿",
  PENDING_APPROVAL: "待审批",
  APPROVED: "已立项",
  IN_PROGRESS: "执行中",
  CLOSED: "已结题",
  TERMINATED: "已终止",
};

const CATEGORY_LABEL = {
  PERSONNEL: "人员人工",
  DIRECT_INPUT: "直接投入",
  DEPRECIATION: "折旧费用",
  INTANGIBLE_AMORT: "无形资产摊销",
  DESIGN: "新产品设计费",
  OTHER: "其他相关费用",
};

function money(value) {
  const n = Number(value || 0);
  return n.toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

export default function RdTaxLedgerPage() {
  const year = new Date().getFullYear();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [dashboard, setDashboard] = useState(null);
  const [projects, setProjects] = useState([]);
  const [personnel, setPersonnel] = useState([]);
  const [ipAssets, setIpAssets] = useState([]);
  const [ledger, setLedger] = useState(null);
  const [fiscalYear, setFiscalYear] = useState(year);
  const [exporting, setExporting] = useState(false);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dashRes, projRes, personRes, ipRes, ledgerRes] = await Promise.all([
        rdTaxLedgerApi.getDashboard({ year: fiscalYear }),
        rdTaxLedgerApi.listProjects({ page: 1, page_size: 20 }),
        rdTaxLedgerApi.listPersonnelHours({ year: fiscalYear, page: 1, page_size: 50 }),
        rdTaxLedgerApi.listIpAssets({ page: 1, page_size: 20 }),
        rdTaxLedgerApi.previewLedger({ fiscal_year: fiscalYear }),
      ]);
      setDashboard(dashRes.data || dashRes);
      setProjects(projRes.data?.items || projRes.items || []);
      setPersonnel(personRes.data?.items || personRes.items || []);
      setIpAssets(ipRes.data?.items || ipRes.items || []);
      setLedger(ledgerRes.data || ledgerRes);
    } catch (err) {
      console.error("加载研发税务辅助账失败:", err);
      setError(err?.response?.data?.detail || err.message || "加载失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [fiscalYear]);

  const handleExport = async (format, reportType = "auxiliary") => {
    setExporting(true);
    try {
      const response = await rdTaxLedgerApi.exportLedger({
        fiscal_year: fiscalYear,
        format,
        report_type: reportType,
      });
      const blob = response.data instanceof Blob ? response.data : new Blob([response.data]);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const ext = format === "csv" ? "csv" : "xlsx";
      const prefix = reportType === "high_tech" ? "高新研发占比报表" : "研发支出辅助账";
      a.download = `${prefix}_${fiscalYear}.${ext}`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error("导出失败:", err);
      setError(err?.response?.data?.detail || "导出失败");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="研发税务辅助账"
        description="立项结题闭环 · 专职研发工时占比 · 知识产权映射 · 加计扣除辅助账（2021版）"
        actions={
          <div className="flex items-center gap-2">
            <Input
              type="number"
              className="w-28"
              value={fiscalYear}
              onChange={(e) => setFiscalYear(Number(e.target.value) || year)}
            />
            <Button variant="outline" onClick={loadAll}>
              <RefreshCw className="h-4 w-4 mr-1" />
              刷新
            </Button>
          </div>
        }
      />

      {error && (
        <div className="rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {String(error)}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-muted-foreground">加载中...</div>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-4">
            <Card>
              <CardContent className="pt-6">
                <div className="text-sm text-muted-foreground">立项项目</div>
                <div className="mt-1 text-2xl font-semibold">{dashboard?.project_total ?? 0}</div>
                <div className="mt-1 text-xs text-muted-foreground">
                  执行中 {dashboard?.project_in_progress ?? 0} · 已结题 {dashboard?.project_closed ?? 0}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6">
                <div className="text-sm text-muted-foreground flex items-center gap-1">
                  <Users className="h-4 w-4" /> 专职研发
                </div>
                <div className="mt-1 text-2xl font-semibold">{dashboard?.full_time_count ?? 0}</div>
                <div className="mt-1 text-xs text-amber-600 flex items-center gap-1">
                  <AlertTriangle className="h-3 w-3" />
                  混同预警 {dashboard?.mix_warning_count ?? 0}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6">
                <div className="text-sm text-muted-foreground">知识产权</div>
                <div className="mt-1 text-2xl font-semibold">{dashboard?.ip_total ?? 0}</div>
                <div className="mt-1 text-xs text-muted-foreground">
                  已授权 {dashboard?.ip_granted ?? 0}
                </div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-6">
                <div className="text-sm text-muted-foreground">{fiscalYear} 年研发费用</div>
                <div className="mt-1 text-2xl font-semibold">
                  ¥{money(dashboard?.expense_year_total)}
                </div>
              </CardContent>
            </Card>
          </div>

          <Card>
            <CardContent className="pt-6 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-medium">研发立项与结题看板</h2>
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 pr-3">立项编号</th>
                      <th className="py-2 pr-3">项目名称</th>
                      <th className="py-2 pr-3">预算</th>
                      <th className="py-2 pr-3">起止</th>
                      <th className="py-2">状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projects.length === 0 && (
                      <tr>
                        <td colSpan={5} className="py-6 text-center text-muted-foreground">
                          暂无立项数据
                        </td>
                      </tr>
                    )}
                    {projects.map((p) => (
                      <tr key={p.id} className="border-b last:border-0">
                        <td className="py-2 pr-3 font-mono text-xs">{p.initiation_no}</td>
                        <td className="py-2 pr-3">{p.project_name}</td>
                        <td className="py-2 pr-3">¥{money(p.budget_amount)}</td>
                        <td className="py-2 pr-3 text-xs">
                          {p.planned_start_date} ~ {p.planned_end_date}
                        </td>
                        <td className="py-2">
                          <Badge variant="outline">{STATUS_LABEL[p.status] || p.status}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-6 space-y-3">
              <h2 className="text-lg font-medium">研发人员工时占比与混同预警</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 pr-3">姓名</th>
                      <th className="py-2 pr-3">期间</th>
                      <th className="py-2 pr-3">研发/总工时</th>
                      <th className="py-2 pr-3">占比</th>
                      <th className="py-2">判定</th>
                    </tr>
                  </thead>
                  <tbody>
                    {personnel.length === 0 && (
                      <tr>
                        <td colSpan={5} className="py-6 text-center text-muted-foreground">
                          暂无工时核算数据
                        </td>
                      </tr>
                    )}
                    {personnel.map((row) => (
                      <tr key={row.id} className="border-b last:border-0">
                        <td className="py-2 pr-3">{row.employee_name}</td>
                        <td className="py-2 pr-3">
                          {row.year}{row.month ? `-${String(row.month).padStart(2, "0")}` : "（年度）"}
                        </td>
                        <td className="py-2 pr-3">
                          {row.rd_hours} / {row.total_hours}
                        </td>
                        <td className="py-2 pr-3">{row.rd_ratio}%</td>
                        <td className="py-2">
                          {row.mix_warning ? (
                            <Badge className="bg-amber-100 text-amber-800">混同预警</Badge>
                          ) : row.is_full_time ? (
                            <Badge className="bg-emerald-100 text-emerald-800">专职研发</Badge>
                          ) : (
                            <Badge variant="outline">兼职</Badge>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-6 space-y-3">
              <h2 className="text-lg font-medium">专利 / 软著映射台账</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      <th className="py-2 pr-3">类型</th>
                      <th className="py-2 pr-3">名称</th>
                      <th className="py-2 pr-3">申请/授权号</th>
                      <th className="py-2 pr-3">法律状态</th>
                      <th className="py-2">核心技术收入</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ipAssets.length === 0 && (
                      <tr>
                        <td colSpan={5} className="py-6 text-center text-muted-foreground">
                          暂无知识产权记录
                        </td>
                      </tr>
                    )}
                    {ipAssets.map((ip) => (
                      <tr key={ip.id} className="border-b last:border-0">
                        <td className="py-2 pr-3">{ip.ip_type}</td>
                        <td className="py-2 pr-3">{ip.title}</td>
                        <td className="py-2 pr-3 text-xs font-mono">
                          {ip.grant_no || ip.application_no || "-"}
                        </td>
                        <td className="py-2 pr-3">{ip.legal_status}</td>
                        <td className="py-2">¥{money(ip.core_tech_revenue)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardContent className="pt-6 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-medium flex items-center gap-2">
                    <FileText className="h-5 w-5" />
                    加计扣除辅助账预览（{fiscalYear}）
                  </h2>
                  <p className="text-xs text-muted-foreground mt-1">
                    国税总局《研发支出辅助账（2021版）》六大类；其他相关费用限额{" "}
                    {ledger?.other_cap_ratio ?? 10}%
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    disabled={exporting}
                    onClick={() => handleExport("csv", "auxiliary")}
                  >
                    <Download className="h-4 w-4 mr-1" />
                    导出 CSV
                  </Button>
                  <Button
                    variant="outline"
                    disabled={exporting}
                    onClick={() => handleExport("excel", "auxiliary")}
                  >
                    <Download className="h-4 w-4 mr-1" />
                    导出 Excel
                  </Button>
                  <Button
                    disabled={exporting}
                    onClick={() => handleExport("excel", "high_tech")}
                  >
                    <Download className="h-4 w-4 mr-1" />
                    高新占比报表
                  </Button>
                </div>
              </div>

              <div className="text-sm">
                合计费用 ¥{money(ledger?.grand_total_amount)} · 可加计扣除 ¥
                {money(ledger?.grand_total_deductible)}
              </div>

              {(ledger?.projects || []).map((proj) => (
                <div key={proj.project_id} className="rounded-md border p-3 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="font-medium">
                      {proj.initiation_no} · {proj.project_name}
                    </div>
                    {!proj.other_cap_ok && (
                      <Badge className="bg-red-100 text-red-800">其他费用超限</Badge>
                    )}
                  </div>
                  {proj.other_cap_message && (
                    <div className="text-xs text-red-600">{proj.other_cap_message}</div>
                  )}
                  <div className="grid gap-2 sm:grid-cols-3 md:grid-cols-6">
                    {proj.categories.map((c) => (
                      <div key={c.category} className="rounded bg-muted/40 px-2 py-2">
                        <div className="text-xs text-muted-foreground">
                          {CATEGORY_LABEL[c.category] || c.category_label}
                        </div>
                        <div className="text-sm font-medium">¥{money(c.amount)}</div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}

              {(ledger?.projects || []).length === 0 && (
                <div className="py-6 text-center text-sm text-muted-foreground">
                  本年度暂无辅助账归集数据
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
