/**
 * 北交所 IPO 研发成本硬隔离工作台（ZG-088/145/146/160/161）
 * - 定制化研发 vs 合同履约成本边界
 * - 工时敏感词清洗
 * - 差旅/报销重分类
 * - 合规体检看板与审计导出
 */

import { useCallback, useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  AlertTriangle,
  Download,
  RefreshCw,
  ShieldCheck,
  FileSearch,
  Wallet,
  Clock,
} from "lucide-react";
import { PageHeader } from "../components/layout";
import { fadeIn, staggerContainer } from "../lib/animations";
import {
  ComplianceDashboard,
  rdCostIsolationApi,
} from "../services/api/rdCostIsolation";
import AttendanceCrossCheckPanel from "./RdCostIsolation/AttendanceCrossCheckPanel";

type TabKey = "dashboard" | "intercept" | "timesheet" | "expense" | "attendance";

function MetricCard({
  label,
  value,
  hint,
  tone = "slate",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "slate" | "amber" | "emerald" | "rose";
}) {
  const tones: Record<string, string> = {
    slate: "text-slate-200",
    amber: "text-amber-300",
    emerald: "text-emerald-300",
    rose: "text-rose-300",
  };
  return (
    <div className="bg-surface-1/50 border border-white/5 rounded-xl p-4">
      <div className="text-[11px] text-slate-500 mb-1">{label}</div>
      <div className={`text-2xl font-semibold ${tones[tone]}`}>{value}</div>
      {hint ? <div className="text-[10px] text-slate-500 mt-1">{hint}</div> : null}
    </div>
  );
}

export default function RdCostIsolationPage() {
  const [tab, setTab] = useState<TabKey>("dashboard");
  const [loading, setLoading] = useState(true);
  const [dashboard, setDashboard] = useState<ComplianceDashboard | null>(null);
  const [intercepts, setIntercepts] = useState<Record<string, unknown>[]>([]);
  const [checks, setChecks] = useState<Record<string, unknown>[]>([]);
  const [expenses, setExpenses] = useState<Record<string, unknown>[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [dashRes, logRes, checkRes, expRes] = await Promise.all([
        rdCostIsolationApi.getDashboard(),
        rdCostIsolationApi.listInterceptLogs(),
        rdCostIsolationApi.listTimesheetChecks(),
        rdCostIsolationApi.listExpenseReclass(),
      ]);
      setDashboard((dashRes.data || dashRes) as ComplianceDashboard);
      setIntercepts((logRes.data || logRes) as Record<string, unknown>[]);
      setChecks((checkRes.data || checkRes) as Record<string, unknown>[]);
      setExpenses((expRes.data || expRes) as Record<string, unknown>[]);
    } catch (err) {
      console.error("Load rd cost isolation failed:", err);
      setError("加载失败，请确认已登录且具备研发项目读权限");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleExportCsv = useCallback(async () => {
    try {
      const res = await rdCostIsolationApi.exportCsv();
      const blob = new Blob([res.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "rd_cost_isolation_audit.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error("Export CSV failed:", err);
      setError("导出失败");
    }
  }, []);

  const handleCleanSelected = useCallback(async () => {
    const ids = checks
      .filter((c) => c.status === "HIT")
      .map((c) => Number(c.id))
      .filter(Boolean);
    if (!ids.length) return;
    try {
      await rdCostIsolationApi.cleanTimesheets({
        check_ids: ids,
        action: "RECLASSIFY",
        target_reclass: "CONTRACT_FULFILLMENT",
      });
      await loadAll();
    } catch (err) {
      console.error("Clean failed:", err);
      setError("工时清洗失败");
    }
  }, [checks, loadAll]);

  const tabs: { key: TabKey; label: string; icon: typeof ShieldCheck }[] = [
    { key: "dashboard", label: "合规看板", icon: ShieldCheck },
    { key: "intercept", label: "越界拦截", icon: AlertTriangle },
    { key: "timesheet", label: "工时清洗", icon: FileSearch },
    { key: "expense", label: "差旅重分类", icon: Wallet },
    { key: "attendance", label: "考勤交叉核验", icon: Clock },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="研发成本硬隔离"
        description="北交所 IPO：定制化研发 vs 合同履约成本边界、工时敏感词清洗、差旅报销重分类（ZG-088/145/146/160/161）"
        actions={
          <div className="flex gap-2">
            <button
              type="button"
              onClick={loadAll}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700"
            >
              <RefreshCw className="w-4 h-4" />
              刷新
            </button>
            <button
              type="button"
              onClick={handleExportCsv}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-emerald-700/80 text-white hover:bg-emerald-600"
            >
              <Download className="w-4 h-4" />
              导出审计底稿
            </button>
          </div>
        }
      />

      {error ? (
        <div className="text-sm text-rose-300 bg-rose-950/40 border border-rose-800/40 rounded-lg px-3 py-2">
          {error}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {tabs.map((item) => {
          const Icon = item.icon;
          const active = tab === item.key;
          return (
            <button
              key={item.key}
              type="button"
              onClick={() => setTab(item.key)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg border ${
                active
                  ? "border-emerald-500/40 bg-emerald-900/30 text-emerald-200"
                  : "border-white/5 bg-surface-1/40 text-slate-400"
              }`}
            >
              <Icon className="w-4 h-4" />
              {item.label}
            </button>
          );
        })}
      </div>

      {loading ? (
        <div className="text-slate-400 text-sm">加载中…</div>
      ) : (
        <motion.div variants={staggerContainer} initial="hidden" animate="show" className="space-y-4">
          {tab === "dashboard" && dashboard ? (
            <motion.div variants={fadeIn} className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <MetricCard
                label="越界拦截次数"
                value={dashboard.intercept_count}
                hint={`金额 ¥${Number(dashboard.intercept_amount).toFixed(2)}`}
                tone="rose"
              />
              <MetricCard
                label="工时敏感词命中"
                value={dashboard.timesheet_hit_count}
                hint={`已清洗 ${dashboard.timesheet_cleaned_count}`}
                tone="amber"
              />
              <MetricCard
                label="报销重分类金额"
                value={`¥${Number(dashboard.expense_reclass_amount).toFixed(2)}`}
                hint={`待处理 ${dashboard.expense_pending_count}`}
                tone="emerald"
              />
              <MetricCard
                label="研发费用率变化"
                value={`${Number(dashboard.rd_expense_rate_delta_pct).toFixed(2)}%`}
                hint={`前 ${dashboard.rd_expense_before} → 后 ${dashboard.rd_expense_after}`}
              />
              <MetricCard
                label="定制化项目"
                value={dashboard.customized_project_count}
              />
              <MetricCard
                label="平台型研发"
                value={dashboard.platform_rd_project_count}
              />
              <MetricCard
                label="待批剥离单"
                value={dashboard.pending_spinoff_count}
                tone="amber"
              />
            </motion.div>
          ) : null}

          {tab === "intercept" ? (
            <motion.div variants={fadeIn} className="overflow-x-auto rounded-xl border border-white/5">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-900/60 text-slate-400 text-left">
                  <tr>
                    <th className="px-3 py-2">ID</th>
                    <th className="px-3 py-2">类型</th>
                    <th className="px-3 py-2">金额</th>
                    <th className="px-3 py-2">原科目</th>
                    <th className="px-3 py-2">强制科目</th>
                    <th className="px-3 py-2">来源</th>
                  </tr>
                </thead>
                <tbody>
                  {intercepts.map((row) => (
                    <tr key={String(row.id)} className="border-t border-white/5 text-slate-300">
                      <td className="px-3 py-2">{String(row.id)}</td>
                      <td className="px-3 py-2">{String(row.attempt_type)}</td>
                      <td className="px-3 py-2">{String(row.amount)}</td>
                      <td className="px-3 py-2">{String(row.attempted_account)}</td>
                      <td className="px-3 py-2 text-amber-300">{String(row.forced_account)}</td>
                      <td className="px-3 py-2">{String(row.source_ref || "-")}</td>
                    </tr>
                  ))}
                  {!intercepts.length ? (
                    <tr>
                      <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                        暂无拦截记录
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </motion.div>
          ) : null}

          {tab === "timesheet" ? (
            <motion.div variants={fadeIn} className="space-y-3">
              <div className="flex justify-end">
                <button
                  type="button"
                  onClick={handleCleanSelected}
                  className="px-3 py-1.5 text-sm rounded-lg bg-amber-700/70 text-white hover:bg-amber-600"
                >
                  一键重分类命中项 → 合同履约成本
                </button>
              </div>
              <div className="overflow-x-auto rounded-xl border border-white/5">
                <table className="min-w-full text-sm">
                  <thead className="bg-slate-900/60 text-slate-400 text-left">
                    <tr>
                      <th className="px-3 py-2">引用</th>
                      <th className="px-3 py-2">描述</th>
                      <th className="px-3 py-2">命中词</th>
                      <th className="px-3 py-2">建议</th>
                      <th className="px-3 py-2">状态</th>
                    </tr>
                  </thead>
                  <tbody>
                    {checks.map((row) => (
                      <tr key={String(row.id)} className="border-t border-white/5 text-slate-300">
                        <td className="px-3 py-2">{String(row.timesheet_ref)}</td>
                        <td className="px-3 py-2 max-w-xs truncate">{String(row.description || "")}</td>
                        <td className="px-3 py-2 text-amber-300">{String(row.hit_keywords || "")}</td>
                        <td className="px-3 py-2">{String(row.suggested_reclass || "")}</td>
                        <td className="px-3 py-2">{String(row.status)}</td>
                      </tr>
                    ))}
                    {!checks.length ? (
                      <tr>
                        <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                          暂无命中记录，可通过 API 批量扫描工时
                        </td>
                      </tr>
                    ) : null}
                  </tbody>
                </table>
              </div>
            </motion.div>
          ) : null}

          {tab === "expense" ? (
            <motion.div variants={fadeIn} className="overflow-x-auto rounded-xl border border-white/5">
              <table className="min-w-full text-sm">
                <thead className="bg-slate-900/60 text-slate-400 text-left">
                  <tr>
                    <th className="px-3 py-2">单号</th>
                    <th className="px-3 py-2">性质</th>
                    <th className="px-3 py-2">金额</th>
                    <th className="px-3 py-2">分录建议</th>
                    <th className="px-3 py-2">状态</th>
                  </tr>
                </thead>
                <tbody>
                  {expenses.map((row) => (
                    <tr key={String(row.id)} className="border-t border-white/5 text-slate-300">
                      <td className="px-3 py-2">{String(row.expense_ref)}</td>
                      <td className="px-3 py-2">{String(row.expense_nature)}</td>
                      <td className="px-3 py-2">{String(row.amount)}</td>
                      <td className="px-3 py-2 max-w-md truncate">{String(row.journal_suggestion || "")}</td>
                      <td className="px-3 py-2">{String(row.status)}</td>
                    </tr>
                  ))}
                  {!expenses.length ? (
                    <tr>
                      <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                        暂无重分类记录
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </motion.div>
          ) : null}

          {tab === "attendance" ? (
            <motion.div variants={fadeIn}>
              <AttendanceCrossCheckPanel onError={setError} />
            </motion.div>
          ) : null}
        </motion.div>
      )}
    </div>
  );
}
