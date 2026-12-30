import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileArchive,
  Loader2,
  RefreshCw,
  Shield,
} from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { useDeployMode } from "../../hooks/useDeployMode";
import { ipoWorkpaperHubApi } from "../../services/api/ipoWorkpaperHub";
import { DEFAULT_META, RDM_PATH } from "../ErpConnectorWorkbench/helpers";
import RdmSummaryCard from "./RdmSummaryCard";

// 各循环配色：浅色与深色模式成对定义
const CYCLE_COLORS = {
  REVENUE: "border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-800/60 dark:bg-sky-950/40 dark:text-sky-100",
  COST: "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-100",
  INVENTORY: "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-800/60 dark:bg-emerald-950/40 dark:text-emerald-100",
  VOUCHER: "border-indigo-200 bg-indigo-50 text-indigo-900 dark:border-indigo-800/60 dark:bg-indigo-950/40 dark:text-indigo-100",
};

function downloadBlob(blob, filename) {
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || "ipo_four_cycle.zip";
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.URL.revokeObjectURL(url);
}

export default function IpoWorkpaperHub() {
  const { hasPermission, isLoading: permLoading } = usePermission();
  const { isIpoStandalone } = useDeployMode();
  const canRead = hasPermission("finance:ipo_workpaper:read");
  const canWrite = hasPermission("finance:ipo_workpaper:write");
  const canExport = hasPermission("finance:ipo_workpaper:export");

  const [reportPeriod, setReportPeriod] = useState("2026-Q4");
  const [dashboard, setDashboard] = useState(null);
  const [findings, setFindings] = useState([]);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState("");
  const [evidenceDrafts, setEvidenceDrafts] = useState({});

  const loadAll = useCallback(async () => {
    if (!canRead) return;
    setLoading(true);
    setError("");
    try {
      const [dashRes, findRes] = await Promise.all([
        ipoWorkpaperHubApi.getDashboard({ report_period: reportPeriod }),
        ipoWorkpaperHubApi.listFindings({ page: 1, page_size: 50 }),
      ]);
      setDashboard(dashRes?.data?.data || null);
      setFindings(findRes?.data?.data?.items || []);
    } catch (err) {
      console.error("IPO workpaper hub load failed:", err);
      setError(err?.response?.data?.detail || err?.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [canRead, reportPeriod]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleExport = async () => {
    if (!canExport) return;
    setExporting(true);
    setError("");
    try {
      const res = await ipoWorkpaperHubApi.exportPackage({
        report_period: reportPeriod,
        persist_findings: true,
      });
      const blob = res?.data instanceof Blob ? res.data : new Blob([res?.data]);
      const disposition = res?.headers?.["content-disposition"] || "";
      const match = /filename\*=UTF-8''([^;]+)|filename="?([^";]+)"?/i.exec(
        disposition
      );
      const filename = decodeURIComponent(match?.[1] || match?.[2] || `ipo_four_cycle_${reportPeriod}.zip`);
      downloadBlob(blob, filename);
      await loadAll();
    } catch (err) {
      console.error("IPO workpaper export failed:", err);
      setError(err?.response?.data?.detail || err?.message || "导出失败");
    } finally {
      setExporting(false);
    }
  };

  const handleAssign = async (findingId) => {
    if (!canWrite) return;
    try {
      await ipoWorkpaperHubApi.assignFinding(findingId, { owner_id: 1 });
      await loadAll();
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || "指派失败");
    }
  };

  const handleResolve = async (findingId) => {
    if (!canWrite) return;
    const note = (evidenceDrafts[findingId] || "").trim();
    if (!note) {
      setError("请填写整改证据说明");
      return;
    }
    try {
      await ipoWorkpaperHubApi.resolveFinding(findingId, { evidence_note: note });
      await loadAll();
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || "提交整改失败");
    }
  };

  const handleClose = async (findingId) => {
    if (!canWrite) return;
    try {
      await ipoWorkpaperHubApi.closeFinding(findingId, {
        review_note: "复核通过，闭环核销",
      });
      await loadAll();
    } catch (err) {
      console.error(err);
      setError(err?.response?.data?.detail || "闭环失败");
    }
  };

  if (permLoading) {
    return <p className="p-6 text-sm text-muted-foreground">正在核对权限…</p>;
  }
  if (!canRead) {
    return (
      <p className="p-6 text-sm text-muted-foreground">
        当前账号无 IPO 迎检底稿查看权限。
      </p>
    );
  }

  const cycles = dashboard?.cycles || [];
  const totalRed = dashboard?.total_redlights ?? 0;

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="发行人 IPO 合规总控台"
        description="四大循环一键迎检底稿包、跨项目成本串项异常扫描与整改闭环"
        icon={Shield}
        actions={
          <div className="flex gap-2">
            <Button variant="outline" onClick={loadAll} disabled={loading}>
              <RefreshCw className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
            <Button onClick={handleExport} disabled={!canExport || exporting}>
              {exporting ? (
                <Loader2 className="mr-2 h-4 w-4 animate-spin" />
              ) : (
                <Download className="mr-2 h-4 w-4" />
              )}
              一键生成并下载 IPO 四大循环迎检底稿包（ZIP）
            </Button>
          </div>
        }
      />

      {error ? (
        <div className="flex items-center gap-2 status-danger rounded px-4 py-3 text-sm">
          <AlertTriangle className="h-4 w-4" />
          {error}
        </div>
      ) : null}

      {isIpoStandalone ? (
        <Card className="border-border bg-card-muted">
          <CardHeader>
            <CardTitle className="text-base">3 步外挂接入引导</CardTitle>
          </CardHeader>
          <CardContent>
            <ol className="grid gap-3 md:grid-cols-3 text-sm text-foreground">
              <li className="rounded-lg border border-border bg-card p-3">
                <p className="font-medium text-foreground">① 接入 ERP / CSV</p>
                <p className="mt-1 text-muted-foreground">
                  接金蝶/用友或导入 CSV 清洗流水线。
                </p>
                <div className="mt-2 flex flex-wrap gap-3">
                  <Link className="text-primary underline" to="/finance/erp-connector">
                    打开 ERP 数据接口
                  </Link>
                  <Link className="text-primary underline" to={RDM_PATH}>
                    接入飞书 RDM
                  </Link>
                </div>
              </li>
              <li className="rounded-lg border border-border bg-card p-3">
                <p className="font-medium text-foreground">② AI 证据关联与勾稽</p>
                <p className="mt-1 text-muted-foreground">
                  上传扫描件，跑 AI 识别并完成凭证勾稽。
                </p>
                <div className="mt-2 flex flex-wrap gap-3">
                  <Link className="text-primary underline" to="/finance/ai-evidence">
                    AI 证据工作台
                  </Link>
                  <Link
                    className="text-primary underline"
                    to="/finance/voucher-evidence"
                  >
                    凭证勾稽
                  </Link>
                </div>
              </li>
              <li className="rounded-lg border border-border bg-card p-3">
                <p className="font-medium text-foreground">③ 底稿导出 / 中介令牌</p>
                <p className="mt-1 text-muted-foreground">
                  一键导出四大循环底稿 ZIP，或签发中介水印只读令牌。
                </p>
                <Link
                  className="mt-2 inline-block text-primary underline"
                  to="/system/external-audit-access"
                >
                  外部审计授权
                </Link>
              </li>
            </ol>
          </CardContent>
        </Card>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">报告期</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-wrap items-end gap-3">
          <div className="w-48">
            <Input
              aria-label="报告期"
              placeholder="2026-Q4 / 2026-FY"
              value={reportPeriod}
              onChange={(e) => setReportPeriod(e.target.value)}
            />
          </div>
          <Button variant="outline" onClick={loadAll} disabled={loading}>
            应用报告期
          </Button>
          <p className="text-sm text-muted-foreground">
            支持 YYYY-Qn / YYYY-FY / YYYY-MM；当前红灯 {totalRed}，待整改{" "}
            {dashboard?.open_findings ?? 0}
          </p>
        </CardContent>
      </Card>

      <div>
        <h2 className="mb-3 text-sm font-semibold text-foreground">
          四大循环合规健康度总览
        </h2>
        <div className="grid gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-5">
          {cycles.map((c) => (
            <div
              key={c.key}
              className={`rounded-lg border p-4 ${CYCLE_COLORS[c.key] || "border-border bg-card text-foreground"}`}
            >
              <div className="text-sm font-medium">{c.name}</div>
              <div className="mt-2 text-3xl font-semibold">
                {c.health_score}
              </div>
              <div className="mt-1 text-xs opacity-80">
                问题 {c.issue_count} · 纯表 {c.table_count}
              </div>
            </div>
          ))}
          <div className="status-danger rounded-lg p-4">
            <div className="flex items-center gap-2 text-sm font-medium">
              <FileArchive className="h-4 w-4" />
              总红灯数
            </div>
            <div className="mt-2 text-3xl font-semibold">{totalRed}</div>
            <div className="mt-1 text-xs">跨项目成本串项 + 截止性等</div>
          </div>
        </div>
      </div>

      {dashboard?.rdm_summary ? (
        <RdmSummaryCard
          summary={dashboard.rdm_summary}
          canOpenSource={hasPermission("finance:erp_connector:read")}
        />
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">跨项目成本串项异常红灯</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border text-muted-foreground">
              <tr>
                <th className="py-2 pr-3">单号</th>
                <th className="py-2 pr-3">类型</th>
                <th className="py-2 pr-3">标题</th>
                <th className="py-2 pr-3">项目</th>
                <th className="py-2 pr-3">状态</th>
                <th className="py-2 pr-3">整改证据</th>
                <th className="py-2">操作</th>
              </tr>
            </thead>
            <tbody>
              {findings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-6 text-center text-muted-foreground">
                    暂无整改台账记录；导出 ZIP 后会自动沉淀红灯。
                  </td>
                </tr>
              ) : (
                findings.map((f) => (
                  <tr key={f.id} className="border-b border-border align-top">
                    <td className="py-2 pr-3 font-mono text-xs">{f.finding_no}</td>
                    <td className="py-2 pr-3">{DEFAULT_META.rd_alert_codes[f.anomaly_type] || f.anomaly_type}</td>
                    <td className="py-2 pr-3">{f.title}</td>
                    <td className="py-2 pr-3">{f.project_id ?? f.detail?.project_code ?? "-"}</td>
                    <td className="py-2 pr-3">
                      <span className="rounded bg-surface-200 px-2 py-0.5 text-xs text-foreground">
                        {f.status}
                      </span>
                    </td>
                    <td className="py-2 pr-3">
                      {f.status === "CLOSED" ? (
                        <span className="inline-flex items-center gap-1 text-[var(--status-success-fg)]">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          已闭环
                        </span>
                      ) : (
                        <Input
                          className="min-w-[160px]"
                          placeholder="整改证据说明"
                          value={evidenceDrafts[f.id] || ""}
                          onChange={(e) =>
                            setEvidenceDrafts((prev) => ({
                              ...prev,
                              [f.id]: e.target.value,
                            }))
                          }
                          disabled={!canWrite || f.status === "CLOSED"}
                        />
                      )}
                    </td>
                    <td className="py-2">
                      <div className="flex flex-wrap gap-1">
                        {f.status === "OPEN" && canWrite ? (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => handleAssign(f.id)}
                          >
                            指派
                          </Button>
                        ) : null}
                        {["OPEN", "ASSIGNED", "IN_PROGRESS"].includes(f.status) &&
                        canWrite ? (
                          <Button size="sm" onClick={() => handleResolve(f.id)}>
                            提交整改
                          </Button>
                        ) : null}
                        {f.status === "RESOLVED" && canWrite ? (
                          <Button size="sm" onClick={() => handleClose(f.id)}>
                            复核闭环
                          </Button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </CardContent>
      </Card>
    </div>
  );
}
