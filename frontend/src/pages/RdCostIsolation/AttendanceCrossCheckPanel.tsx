/**
 * 考勤-工时交叉核验面板（IPO 迎检）
 */
import { useCallback, useEffect, useState } from "react";
import { Download, Upload } from "lucide-react";
import {
  AttendanceConsistencyReport,
  AttendanceException,
  AttendanceMonthlyKpi,
  rdCostIsolationApi,
} from "../../services/api/rdCostIsolation";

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

function currentYearMonth() {
  const now = new Date();
  return { year: now.getFullYear(), month: now.getMonth() + 1 };
}

export default function AttendanceCrossCheckPanel({
  onError,
}: {
  onError: (msg: string) => void;
}) {
  const { year, month } = currentYearMonth();
  const [kpi, setKpi] = useState<AttendanceMonthlyKpi | null>(null);
  const [report, setReport] = useState<AttendanceConsistencyReport | null>(null);
  const [exceptions, setExceptions] = useState<AttendanceException[]>([]);
  const [csvText, setCsvText] = useState(
    "user_id,attendance_date,effective_work_hours,overtime_hours,status,employee_name\n"
  );
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const [kpiRes, reportRes, excRes] = await Promise.all([
        rdCostIsolationApi.getAttendanceMonthlyKpi(year, month),
        rdCostIsolationApi.getAttendanceConsistencyReport(year, month),
        rdCostIsolationApi.listAttendanceExceptions(),
      ]);
      setKpi((kpiRes.data || kpiRes) as AttendanceMonthlyKpi);
      setReport((reportRes.data || reportRes) as AttendanceConsistencyReport);
      setExceptions((excRes.data || excRes) as AttendanceException[]);
    } catch (err) {
      console.error(err);
      onError("加载考勤-工时核验数据失败");
    } finally {
      setLoading(false);
    }
  }, [year, month, onError]);

  useEffect(() => {
    load();
  }, [load]);

  const handleImportCsv = useCallback(async () => {
    try {
      const blob = new Blob([csvText], { type: "text/csv" });
      const file = new File([blob], "attendance.csv", { type: "text/csv" });
      await rdCostIsolationApi.importAttendanceCsv(file);
      await load();
    } catch (err) {
      console.error(err);
      onError("考勤 CSV 导入失败");
    }
  }, [csvText, load, onError]);

  const handleExport = useCallback(async () => {
    try {
      const res = await rdCostIsolationApi.exportAttendanceConsistencyCsv(year, month);
      const blob = new Blob([res.data], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `ipo_attendance_timesheet_${year}${String(month).padStart(2, "0")}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      console.error(err);
      onError("导出 IPO 核对表失败");
    }
  }, [year, month, onError]);

  const handleApprove = useCallback(
    async (id: number) => {
      try {
        await rdCostIsolationApi.approveAttendanceException(id, "核准例外放行");
        await load();
      } catch (err) {
        console.error(err);
        onError("例外审批失败（审批人不能是填报人）");
      }
    },
    [load, onError]
  );

  if (loading) {
    return <div className="text-slate-400 text-sm">加载考勤核验…</div>;
  }

  // Only count R&D employee-days in the report. Missing attendance is pending, not zero.
  const reviewRows = (report?.rows || []).filter((r) =>
    ["ANOMALY", "PENDING", "APPROVED_EXCEPTION"].includes(r.verification_status)
  );
  const rate = (value: number | null | undefined, empty: string) =>
    value == null ? empty : `${Number(value).toFixed(1)}%`;
  const noData = kpi?.total_count === 0;
  const hasKpi = kpi != null && typeof kpi.total_count === "number";
  const labels = {
    PASS: "已核验通过",
    ANOMALY: "异常",
    PENDING: "待核验",
    APPROVED_EXCEPTION: "已审批例外",
    NOT_APPLICABLE: "不适用",
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <MetricCard
          label="月度核验通过率"
          value={hasKpi ? rate(kpi.pass_rate, noData ? "无数据" : "待核验") : "待加载"}
          hint={hasKpi ? `普通通过 ${kpi.pass_count}/已取得考勤 ${kpi.checked_count}` : undefined}
          tone={kpi?.pass_rate == null ? "slate" : "emerald"}
        />
        <MetricCard
          label="考勤证据覆盖率"
          value={hasKpi ? rate(kpi.coverage_rate, "无数据") : "待加载"}
          hint={hasKpi ? `已取得考勤 ${kpi.checked_count}/研发人日 ${kpi.total_count}` : undefined}
        />
        <MetricCard label="待核验人日" value={kpi?.pending_count ?? "—"} tone="amber" />
        <MetricCard label="已审批例外人日" value={kpi?.approved_exception_count ?? "—"} />
        <MetricCard
          label="异常条数"
          value={kpi?.anomaly_count || 0}
          tone="rose"
        />
        <MetricCard
          label="待批例外"
          value={kpi?.pending_exception_count || 0}
          tone="amber"
        />
        <MetricCard
          label="例外审批率"
          value={`${Number(kpi?.exception_approval_rate || 0).toFixed(1)}%`}
        />
      </div>

      <div className="flex flex-wrap gap-2 justify-end">
        <button
          type="button"
          onClick={handleImportCsv}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-slate-800 text-slate-200 hover:bg-slate-700"
        >
          <Upload className="w-4 h-4" />
          导入 CSV 文本
        </button>
        <button
          type="button"
          onClick={handleExport}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm rounded-lg bg-emerald-700/80 text-white hover:bg-emerald-600"
        >
          <Download className="w-4 h-4" />
          导出 IPO 核对表
        </button>
      </div>

      <textarea
        value={csvText}
        onChange={(e) => setCsvText(e.target.value)}
        rows={4}
        className="w-full text-xs font-mono bg-slate-950/60 border border-white/10 rounded-lg p-2 text-slate-300"
        aria-label="attendance-csv"
      />

      <div className="overflow-x-auto rounded-xl border border-white/5">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-900/60 text-slate-400 text-left">
            <tr>
              <th className="px-3 py-2">人员</th>
              <th className="px-3 py-2">日期</th>
              <th className="px-3 py-2">考勤状态</th>
              <th className="px-3 py-2">在岗工时</th>
              <th className="px-3 py-2">研发工时</th>
              <th className="px-3 py-2">核验结果</th>
              <th className="px-3 py-2">差异原因</th>
            </tr>
          </thead>
          <tbody>
            {reviewRows.map((row) => (
              <tr
                key={`${row.user_id}-${row.attendance_date}`}
                className={`border-t border-white/5 ${row.verification_status === "ANOMALY" ? "text-rose-200 bg-rose-950/20" : "text-amber-200"}`}
              >
                <td className="px-3 py-2">
                  {row.employee_name || row.user_id}
                </td>
                <td className="px-3 py-2">{row.attendance_date}</td>
                <td className="px-3 py-2">{row.attendance_status || "-"}</td>
                <td className="px-3 py-2">{row.attendance_hours == null ? "未取得" : String(row.attendance_hours)}</td>
                <td className="px-3 py-2">{String(row.rd_hours)}</td>
                <td className="px-3 py-2">
                  {labels[row.verification_status]}
                </td>
                <td className="px-3 py-2">
                  {[row.verification_note, ...(row.anomaly_reasons || [])].filter(Boolean).join("；")}
                </td>
              </tr>
            ))}
            {!reviewRows.length ? (
              <tr>
                <td colSpan={7} className="px-3 py-6 text-center text-slate-500">
                  {noData ? "本月无研发工时数据" : "本月无异常、待核验或例外明细"}
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>

      <div className="overflow-x-auto rounded-xl border border-white/5">
        <table className="min-w-full text-sm">
          <thead className="bg-slate-900/60 text-slate-400 text-left">
            <tr>
              <th className="px-3 py-2">例外ID</th>
              <th className="px-3 py-2">用户</th>
              <th className="px-3 py-2">日期</th>
              <th className="px-3 py-2">原因</th>
              <th className="px-3 py-2">状态</th>
              <th className="px-3 py-2">操作</th>
            </tr>
          </thead>
          <tbody>
            {exceptions.map((row) => (
              <tr key={row.id} className="border-t border-white/5 text-slate-300">
                <td className="px-3 py-2">{row.id}</td>
                <td className="px-3 py-2">{row.user_id}</td>
                <td className="px-3 py-2">{row.attendance_date}</td>
                <td className="px-3 py-2 max-w-xs truncate">{row.reason}</td>
                <td className="px-3 py-2">{row.status}</td>
                <td className="px-3 py-2">
                  {row.status === "PENDING" ? (
                    <button
                      type="button"
                      onClick={() => handleApprove(row.id)}
                      className="text-xs px-2 py-1 rounded bg-amber-800/70 text-amber-100"
                    >
                      审批放行
                    </button>
                  ) : (
                    "-"
                  )}
                </td>
              </tr>
            ))}
            {!exceptions.length ? (
              <tr>
                <td colSpan={6} className="px-3 py-6 text-center text-slate-500">
                  暂无例外审批
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    </div>
  );
}
