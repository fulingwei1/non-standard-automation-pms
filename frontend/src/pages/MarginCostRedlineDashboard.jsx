import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle,
  Download,
  RefreshCw,
  ShieldAlert,
  TrendingDown,
} from "lucide-react";
import { PageHeader } from "../components/layout/PageHeader";
import {
  ApiIntegrationError,
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  LoadingSpinner,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "../components/ui";
import { usePermission } from "../hooks/usePermission";
import { cn } from "../lib/utils";
import { marginCostRedlineApi } from "../services/api/marginCostRedline";

const RISK_META = {
  GREEN: { label: "绿灯", className: "bg-emerald-600 text-white", icon: CheckCircle },
  YELLOW: { label: "黄灯", className: "bg-amber-500 text-white", icon: AlertTriangle },
  RED: { label: "红灯", className: "bg-rose-600 text-white", icon: ShieldAlert },
};

function formatMoney(value, visible) {
  if (!visible || value == null) return "—";
  return `¥${Number(value).toLocaleString("zh-CN", { maximumFractionDigits: 0 })}`;
}

function formatPct(value, visible) {
  if (!visible || value == null) return "—";
  return `${Number(value).toFixed(1)}%`;
}

function KpiCard({ label, value, hint, tone }) {
  const tones = {
    green: "border-emerald-200 bg-emerald-50/60",
    yellow: "border-amber-200 bg-amber-50/60",
    red: "border-rose-200 bg-rose-50/60",
    blue: "border-slate-200 bg-white",
  };
  return (
    <Card className={cn("border", tones[tone] || tones.blue)}>
      <CardContent className="p-4">
        <div className="text-sm text-muted-foreground">{label}</div>
        <div className="mt-2 text-2xl font-semibold tracking-tight">{value}</div>
        {hint ? <div className="mt-1 text-xs text-muted-foreground">{hint}</div> : null}
      </CardContent>
    </Card>
  );
}

function BreakdownBars({ title, data }) {
  const items = [
    ["物料", data?.material],
    ["人工", data?.labor],
    ["外协", data?.outsourcing],
    ["差旅", data?.travel],
    ["变更/返工", data?.change_rework],
    ["其他", data?.other],
  ];
  const total = Number(data?.total || 0) || 1;
  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h4 className="font-medium">{title}</h4>
        <span className="text-sm text-muted-foreground">
          合计 ¥{Number(data?.total || 0).toLocaleString()}
        </span>
      </div>
      {items.map(([label, amount]) => {
        const value = Number(amount || 0);
        const pct = Math.min(100, (value / total) * 100);
        return (
          <div key={label} className="space-y-1">
            <div className="flex justify-between text-sm">
              <span>{label}</span>
              <span>¥{value.toLocaleString()}</span>
            </div>
            <div className="h-2 rounded bg-slate-100">
              <div className="h-2 rounded bg-slate-700/80" style={{ width: `${pct}%` }} />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export default function MarginCostRedlineDashboard() {
  const { hasAnyPermission } = usePermission();
  const canViewAmounts = hasAnyPermission([
    "cost:read",
    "cost:accounting:read",
    "finance:report:read",
  ]);

  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [riskFilter, setRiskFilter] = useState("ALL");
  const [selectedId, setSelectedId] = useState(null);
  const [drilldown, setDrilldown] = useState(null);
  const [drillLoading, setDrillLoading] = useState(false);
  const [dispositionNote, setDispositionNote] = useState("");
  const [savingDisposition, setSavingDisposition] = useState(false);

  const fetchDashboard = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const params = {};
      if (riskFilter && riskFilter !== "ALL") params.risk_level = riskFilter;
      const resp = await marginCostRedlineApi.getDashboard(params);
      setData(resp.data?.data || resp.data);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, [riskFilter]);

  useEffect(() => {
    fetchDashboard();
  }, [fetchDashboard]);

  const openDrilldown = async (projectId) => {
    if (!canViewAmounts) return;
    setSelectedId(projectId);
    setDrillLoading(true);
    setDrilldown(null);
    try {
      const resp = await marginCostRedlineApi.getProjectDrilldown(projectId);
      setDrilldown(resp.data?.data || resp.data);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "下钻失败");
    } finally {
      setDrillLoading(false);
    }
  };

  const handleExport = async () => {
    if (!canViewAmounts) return;
    try {
      const params = {};
      if (riskFilter && riskFilter !== "ALL") params.risk_level = riskFilter;
      const resp = await marginCostRedlineApi.exportWeeklyCsv(params);
      const url = window.URL.createObjectURL(new Blob([resp.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = `毛利成本红线预警周报_${new Date().toISOString().slice(0, 10)}.csv`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "导出失败");
    }
  };

  const handleDisposition = async (status) => {
    if (!selectedId || !canViewAmounts) return;
    setSavingDisposition(true);
    try {
      await marginCostRedlineApi.updateDisposition(selectedId, {
        status,
        management_note: dispositionNote || undefined,
      });
      setDispositionNote("");
      await openDrilldown(selectedId);
      await fetchDashboard();
    } catch (err) {
      setError(err.response?.data?.detail || err.message || "处置更新失败");
    } finally {
      setSavingDisposition(false);
    }
  };

  if (loading) return <LoadingSpinner text="正在加载毛利成本红线看板..." />;
  if (error && !data) {
    return <ApiIntegrationError message={String(error)} onRetry={fetchDashboard} />;
  }

  const summary = data?.summary || {};
  const projects = data?.projects || [];
  const amountsVisible = summary.amounts_visible !== false && canViewAmounts;

  return (
    <div className="space-y-6">
      <PageHeader
        title="项目毛利动态预警与成本红线看板"
        description="在建项目合同毛利 · EAC 预测 · 三级成本红线 · 止损处置"
        action={
          <div className="flex gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={handleExport}
              disabled={!amountsVisible}
            >
              <Download className="mr-1 h-4 w-4" />
              导出周报 CSV
            </Button>
            <Button variant="outline" size="sm" onClick={fetchDashboard}>
              <RefreshCw className="h-4 w-4" />
            </Button>
          </div>
        }
      />

      {!amountsVisible ? (
        <Card className="border-amber-200 bg-amber-50">
          <CardContent className="p-4 text-sm text-amber-900">
            当前角色无成本/财务报告权限，敏感金额已隐藏，仅展示风险灯与基础项目信息。
          </CardContent>
        </Card>
      ) : null}

      {error ? (
        <Card className="border-rose-200 bg-rose-50">
          <CardContent className="p-3 text-sm text-rose-700">{String(error)}</CardContent>
        </Card>
      ) : null}

      <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
        <KpiCard label="绿灯项目" value={summary.green_count || 0} tone="green" />
        <KpiCard label="黄灯项目" value={summary.yellow_count || 0} tone="yellow" />
        <KpiCard label="红灯项目" value={summary.red_count || 0} tone="red" />
        <KpiCard
          label="高风险合同总额"
          value={formatMoney(summary.high_risk_contract_amount, amountsVisible)}
          hint={`平均预计毛利率 ${formatPct(summary.avg_forecast_margin_rate, amountsVisible)}`}
          tone="blue"
        />
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm text-muted-foreground">风险等级</span>
        <Select value={riskFilter} onValueChange={setRiskFilter}>
          <SelectTrigger className="w-40">
            <SelectValue placeholder="全部" />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="ALL">全部</SelectItem>
            <SelectItem value="RED">红灯</SelectItem>
            <SelectItem value="YELLOW">黄灯</SelectItem>
            <SelectItem value="GREEN">绿灯</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="lg:col-span-3">
          <CardContent className="p-0">
            <div className="border-b px-4 py-3 font-medium">项目毛利红线排行</div>
            {projects.length === 0 ? (
              <div className="p-6">
                <EmptyState title="暂无在建项目数据" />
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 text-left text-muted-foreground">
                    <tr>
                      <th className="px-4 py-2">项目</th>
                      <th className="px-4 py-2">进度</th>
                      <th className="px-4 py-2">预计毛利</th>
                      <th className="px-4 py-2">EAC</th>
                      <th className="px-4 py-2">风险</th>
                    </tr>
                  </thead>
                  <tbody>
                    {projects.map((row) => {
                      const meta = RISK_META[row.risk_level] || RISK_META.GREEN;
                      return (
                        <tr
                          key={row.project_id}
                          className={cn(
                            "cursor-pointer border-t hover:bg-slate-50",
                            selectedId === row.project_id && "bg-slate-50"
                          )}
                          onClick={() => openDrilldown(row.project_id)}
                        >
                          <td className="px-4 py-3">
                            <div className="font-medium">{row.project_name}</div>
                            <div className="text-xs text-muted-foreground">
                              {row.project_code} · {row.pm_name || "未指定PM"}
                            </div>
                          </td>
                          <td className="px-4 py-3">{formatPct(row.progress_pct, true)}</td>
                          <td className="px-4 py-3">
                            {formatPct(row.forecast_margin_rate, amountsVisible)}
                          </td>
                          <td className="px-4 py-3">
                            {formatMoney(row.eac_cost, amountsVisible)}
                          </td>
                          <td className="px-4 py-3">
                            <Badge className={meta.className}>{meta.label}</Badge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-2">
          <CardContent className="space-y-4 p-4">
            <div className="font-medium">单项目成本结构下钻</div>
            {!selectedId ? (
              <EmptyState title="点击左侧项目查看预算 / 实际 / 预测" />
            ) : null}
            {drillLoading ? <LoadingSpinner text="加载下钻数据..." /> : null}
            {drilldown && !drillLoading ? (
              <>
                <div className="rounded-lg border p-3 text-sm">
                  <div className="font-medium">{drilldown.project?.project_name}</div>
                  <div className="mt-2 text-muted-foreground">
                    {(drilldown.project?.root_causes || []).join("；") || "暂无风险说明"}
                  </div>
                  <div className="mt-2">
                    建议：{(drilldown.project?.suggested_actions || []).join("；")}
                  </div>
                </div>
                <BreakdownBars title="预算" data={drilldown.budget_breakdown} />
                <BreakdownBars title="实际" data={drilldown.actual_breakdown} />
                <BreakdownBars title="预测完工" data={drilldown.forecast_breakdown} />
                <div className="space-y-2 border-t pt-3">
                  <div className="text-sm font-medium">管理层批示 / 处置</div>
                  <textarea
                    className="min-h-20 w-full rounded-md border px-3 py-2 text-sm"
                    placeholder="填写批示意见"
                    value={dispositionNote}
                    onChange={(e) => setDispositionNote(e.target.value)}
                  />
                  <div className="flex flex-wrap gap-2">
                    {["ACKNOWLEDGED", "MITIGATING", "CLOSED"].map((status) => (
                      <Button
                        key={status}
                        size="sm"
                        variant="outline"
                        disabled={savingDisposition}
                        onClick={() => handleDisposition(status)}
                      >
                        {status === "ACKNOWLEDGED"
                          ? "已阅"
                          : status === "MITIGATING"
                            ? "纠偏中"
                            : "已关闭"}
                      </Button>
                    ))}
                  </div>
                  {drilldown.project?.disposition_status ? (
                    <div className="text-xs text-muted-foreground">
                      当前处置：{drilldown.project.disposition_status}
                    </div>
                  ) : null}
                </div>
              </>
            ) : null}
            {selectedId && !canViewAmounts ? (
              <div className="flex items-start gap-2 text-sm text-amber-800">
                <TrendingDown className="mt-0.5 h-4 w-4" />
                无成本权限，无法查看金额拆解。
              </div>
            ) : null}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
