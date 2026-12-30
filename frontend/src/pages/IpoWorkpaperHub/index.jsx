import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileArchive,
  Loader2,
  RefreshCw,
  Shield,
  X,
} from "lucide-react";
import { PageHeader } from "../../components/layout";
import { Button, Card, CardContent, CardHeader, CardTitle, Input } from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { useDeployMode } from "../../hooks/useDeployMode";
import { ipoWorkpaperHubApi } from "../../services/api/ipoWorkpaperHub";
import { DEFAULT_META, RDM_PATH } from "../ErpConnectorWorkbench/helpers";
import RdmSummaryCard from "./RdmSummaryCard";

const DEFAULT_CYCLES = [
  { key: "REVENUE", name: "收入循环", health_score: null, issue_count: 0, table_count: 0 },
  { key: "COST", name: "成本循环", health_score: null, issue_count: 0, table_count: 0 },
  { key: "INVENTORY", name: "存货循环", health_score: null, issue_count: 0, table_count: 0 },
  { key: "VOUCHER", name: "凭证与研发循环", health_score: null, issue_count: 0, table_count: 0 },
];

const CYCLE_COLORS = {
  REVENUE: "border-border bg-card text-foreground",
  COST: "border-border bg-card text-foreground",
  INVENTORY: "border-border bg-card text-foreground",
  VOUCHER: "border-border bg-card text-foreground",
};

const GUIDE_DISMISS_KEY = "ipo_hub_guide_dismissed";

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

function formatScore(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return value;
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
  const [guideOpen, setGuideOpen] = useState(() => {
    try {
      return localStorage.getItem(GUIDE_DISMISS_KEY) !== "1";
    } catch {
      return true;
    }
  });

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

  const dismissGuide = () => {
    setGuideOpen(false);
    try {
      localStorage.setItem(GUIDE_DISMISS_KEY, "1");
    } catch {
      /* ignore */
    }
  };

  const cycles = useMemo(() => {
    const incoming = dashboard?.cycles || [];
    return DEFAULT_CYCLES.map((fallback) => {
      const hit = incoming.find((c) => c.key === fallback.key);
      return hit ? { ...fallback, ...hit } : fallback;
    });
  }, [dashboard]);

  const totalRed = dashboard?.total_redlights ?? 0;

  if (permLoading) {
    return <p className="p-4 text-[13px] text-muted-foreground">正在核对权限…</p>;
  }
  if (!canRead) {
    return (
      <p className="p-4 text-[13px] text-muted-foreground">
        当前账号无 IPO 迎检底稿查看权限。
      </p>
    );
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="发行人 IPO 合规总控台"
        description="四大循环一键迎检底稿包、跨项目成本串项异常扫描与整改闭环"
        icon={Shield}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5">
              <Input
                aria-label="报告期"
                placeholder="2026-Q4 / 2026-FY"
                value={reportPeriod}
                onChange={(e) => setReportPeriod(e.target.value)}
                className="h-8 w-[132px] text-[13px]"
              />
              <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
                应用报告期
              </Button>
            </div>
            <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              刷新
            </Button>
            <Button size="sm" onClick={handleExport} disabled={!canExport || exporting}>
              {exporting ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Download className="h-3.5 w-3.5" />
              )}
              一键生成并下载 IPO 四大循环迎检底稿包（ZIP）
            </Button>
          </div>
        }
      />

      <p className="text-xs text-muted-foreground -mt-2">
        支持 YYYY-Qn / YYYY-FY / YYYY-MM；当前红灯{" "}
        <span className="tabular-nums text-foreground">{totalRed}</span>
        ，待整改{" "}
        <span className="tabular-nums text-foreground">{dashboard?.open_findings ?? 0}</span>
      </p>

      {error ? (
        <div className="flex items-center gap-2 status-danger rounded-md px-3 py-2 text-[13px]">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      ) : null}

      {isIpoStandalone && guideOpen ? (
        <div
          className="rounded-lg border border-border bg-surface-100"
          data-testid="ipo-onboarding-banner"
        >
          <div className="flex items-center justify-between border-b border-border px-3 py-2">
            <p className="text-[13px] font-medium text-foreground">3 步外挂接入引导</p>
            <button
              type="button"
              aria-label="关闭引导"
              onClick={dismissGuide}
              className="rounded-md p-1 text-muted-foreground hover:bg-surface-200 hover:text-foreground"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
          <ol className="grid divide-y divide-border md:grid-cols-3 md:divide-x md:divide-y-0">
            <li className="px-3 py-2.5 text-[13px]">
              <p className="font-medium text-foreground">① 接入 ERP / CSV</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                接金蝶/用友或导入 CSV 清洗流水线。
              </p>
              <div className="mt-1.5 flex flex-wrap gap-3">
                <Link className="text-primary hover:underline" to="/finance/erp-connector">
                  打开 ERP 数据接口
                </Link>
                <Link className="text-primary hover:underline" to={RDM_PATH}>
                  接入飞书 RDM
                </Link>
              </div>
            </li>
            <li className="px-3 py-2.5 text-[13px]">
              <p className="font-medium text-foreground">② AI 证据关联与勾稽</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                上传扫描件，跑 AI 识别并完成凭证勾稽。
              </p>
              <div className="mt-1.5 flex flex-wrap gap-3">
                <Link className="text-primary hover:underline" to="/finance/ai-evidence">
                  AI 证据工作台
                </Link>
                <Link className="text-primary hover:underline" to="/finance/voucher-evidence">
                  凭证勾稽
                </Link>
              </div>
            </li>
            <li className="px-3 py-2.5 text-[13px]">
              <p className="font-medium text-foreground">③ 底稿导出 / 中介令牌</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                一键导出四大循环底稿 ZIP，或签发中介水印只读令牌。
              </p>
              <Link
                className="mt-1.5 inline-block text-primary hover:underline"
                to="/system/external-audit-access"
              >
                外部审计授权
              </Link>
            </li>
          </ol>
        </div>
      ) : null}

      <div>
        <h2 className="mb-2 text-[13px] font-semibold text-foreground">
          四大循环合规健康度总览
        </h2>
        <div className="grid gap-3 grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 items-stretch">
          {cycles.map((c) => (
            <div
              key={c.key}
              className={`flex h-full min-h-[112px] flex-col rounded-lg border p-3 ${CYCLE_COLORS[c.key] || "border-border bg-card text-foreground"}`}
            >
              <div className="text-[13px] font-medium text-muted-foreground">{c.name}</div>
              <div className="mt-2 text-2xl font-semibold tabular-nums text-foreground">
                {formatScore(c.health_score)}
              </div>
              <div className="mt-auto pt-2 text-xs text-muted-foreground leading-5">
                问题 <span className="tabular-nums">{c.issue_count ?? 0}</span>
                {" · "}
                表 <span className="tabular-nums">{c.table_count ?? 0}</span>
              </div>
            </div>
          ))}
          <div className="status-danger flex h-full min-h-[112px] flex-col rounded-lg border p-3">
            <div className="flex items-center gap-1.5 text-[13px] font-medium">
              <FileArchive className="h-3.5 w-3.5" />
              总红灯数
            </div>
            <div className="mt-2 text-2xl font-semibold tabular-nums">{totalRed}</div>
            <div className="mt-auto pt-2 text-xs leading-5 opacity-80">
              跨项目成本串项 + 截止性等
            </div>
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
          <CardTitle className="text-[13px]">跨项目成本串项异常红灯</CardTitle>
        </CardHeader>
        <CardContent className="overflow-x-auto pt-3">
          <table className="feishu-table">
            <thead>
              <tr>
                <th>单号</th>
                <th>类型</th>
                <th>标题</th>
                <th>项目</th>
                <th>状态</th>
                <th>整改证据</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {findings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="empty-cell">
                    暂无整改台账记录；导出 ZIP 后会自动沉淀红灯。
                  </td>
                </tr>
              ) : (
                findings.map((f) => (
                  <tr key={f.id}>
                    <td className="font-mono text-xs tabular-nums">{f.finding_no}</td>
                    <td>{DEFAULT_META.rd_alert_codes[f.anomaly_type] || f.anomaly_type}</td>
                    <td>{f.title}</td>
                    <td className="tabular-nums">{f.project_id ?? f.detail?.project_code ?? "-"}</td>
                    <td>
                      <span className="feishu-tag feishu-tag-blue">{f.status}</span>
                    </td>
                    <td>
                      {f.status === "CLOSED" ? (
                        <span className="inline-flex items-center gap-1 text-[var(--status-success-fg)]">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          已闭环
                        </span>
                      ) : (
                        <Input
                          className="min-w-[160px] h-7 text-[13px]"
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
                    <td>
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
