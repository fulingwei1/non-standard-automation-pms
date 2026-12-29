/**
 * Acceptance Loss Prevention Center
 * 验收止损闭环：烧钱预警 / 超期催签 / 窝工追费 / FAT门禁
 */
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Clock3, Flame, ShieldCheck } from "lucide-react";
import { PageHeader } from "../components/layout";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { cn } from "../lib/utils";
import { acceptanceLossApi } from "../services/api/acceptanceLoss";

const TABS = [
  { id: "burn", label: "烧钱预警", icon: Flame },
  { id: "overdue", label: "超期催签", icon: Clock3 },
  { id: "standby", label: "窝工追费", icon: AlertTriangle },
  { id: "gate", label: "FAT门禁", icon: ShieldCheck },
];

function unwrap(res) {
  return res?.data?.data ?? res?.data ?? res;
}

export default function AcceptanceLossPrevention() {
  const [tab, setTab] = useState("burn");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [burnRows, setBurnRows] = useState([]);
  const [overdueRows, setOverdueRows] = useState([]);
  const [standbyRows, setStandbyRows] = useState([]);
  const [projectId, setProjectId] = useState("");
  const [gateResult, setGateResult] = useState(null);
  const [overage, setOverage] = useState(null);
  const [config, setConfig] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [burn, overdue, standbys, cfg] = await Promise.all([
        acceptanceLossApi.burnDashboard(),
        acceptanceLossApi.overdueLedger({ risk_only: true }),
        acceptanceLossApi.listStandbys({ page_size: 50 }),
        acceptanceLossApi.getConfig(),
      ]);
      setBurnRows(unwrap(burn) || []);
      setOverdueRows(unwrap(overdue) || []);
      const standbyPayload = unwrap(standbys);
      setStandbyRows(standbyPayload?.items || standbyPayload || []);
      setConfig(unwrap(cfg));
    } catch (e) {
      setError(e?.response?.data?.detail || e.message || "加载失败");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleBurn = async (alertId, status) => {
    await acceptanceLossApi.handleBurnAlert(alertId, {
      status,
      intervention_note: "桌面端处理",
      stop_loss_action: status === "RESOLVED" ? "已止损闭环" : "已介入跟进",
    });
    await load();
  };

  const checkGate = async () => {
    if (!projectId) return;
    const res = await acceptanceLossApi.checkFatGate(Number(projectId));
    setGateResult(unwrap(res));
  };

  const loadOverage = async () => {
    if (!projectId) return;
    const res = await acceptanceLossApi.overagePreview(Number(projectId));
    setOverage(unwrap(res));
  };

  const generateVo = async () => {
    if (!projectId) return;
    await acceptanceLossApi.generateOverageVo({
      project_id: Number(projectId),
      daily_rate: overage?.daily_rate || undefined,
    });
    await loadOverage();
  };

  const createReminder = async (pid) => {
    await acceptanceLossApi.createReminder({
      project_id: pid,
      reminder_type: "OVERDUE_ACCEPTANCE",
      action_note: "桌面端登记催签",
    });
    await load();
  };

  const toggleGate = async (enabled) => {
    await acceptanceLossApi.updateConfig({ fat_hard_gate_enabled: enabled });
    await load();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="验收止损闭环"
        description="窝工留痕、调试烧钱预警、FAT硬门禁与超期催签台账"
        actions={
          <Button variant="outline" onClick={load} disabled={loading}>
            刷新
          </Button>
        }
      />

      {error ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {error}
        </div>
      ) : null}

      <div className="flex flex-wrap gap-2">
        {TABS.map((item) => {
          const Icon = item.icon;
          return (
            <Button
              key={item.id}
              variant={tab === item.id ? "default" : "outline"}
              onClick={() => setTab(item.id)}
              className="gap-2"
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </Button>
          );
        })}
      </div>

      {tab === "burn" ? (
        <Card>
          <CardHeader>
            <CardTitle>调试预算烧钱预警</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {burnRows.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂无预警或现场费用数据</p>
            ) : (
              burnRows.map((row) => (
                <div
                  key={`${row.project_id}-${row.alert_id || "x"}`}
                  className="flex flex-col gap-2 rounded-md border p-3 md:flex-row md:items-center md:justify-between"
                >
                  <div>
                    <div className="font-medium">
                      {row.project_code} {row.project_name}
                    </div>
                    <div className="text-sm text-muted-foreground">
                      消耗率 {row.burn_rate_pct}% · 预算 ¥{row.budget_amount} · 实际 ¥
                      {row.actual_amount} · 窝工占比 {row.customer_standby_ratio_pct}% ·
                      未清问题 {row.open_issue_count}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span
                      className={cn(
                        "rounded px-2 py-1 text-xs",
                        row.alert_level === "RED"
                          ? "bg-red-100 text-red-700"
                          : row.alert_level === "YELLOW"
                            ? "bg-amber-100 text-amber-700"
                            : "bg-slate-100 text-slate-600"
                      )}
                    >
                      {row.alert_level || "OK"}
                    </span>
                    {row.alert_id ? (
                      <>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => handleBurn(row.alert_id, "ACKNOWLEDGED")}
                        >
                          介入
                        </Button>
                        <Button
                          size="sm"
                          onClick={() => handleBurn(row.alert_id, "RESOLVED")}
                        >
                          止损闭环
                        </Button>
                      </>
                    ) : null}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      ) : null}

      {tab === "overdue" ? (
        <Card>
          <CardHeader>
            <CardTitle>超期未验收 / 视同验收台账</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {overdueRows.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂无高风险项目</p>
            ) : (
              overdueRows.map((row) => (
                <div
                  key={row.project_id}
                  className="flex flex-col gap-2 rounded-md border p-3 md:flex-row md:items-center md:justify-between"
                >
                  <div>
                    <div className="font-medium">
                      {row.project_code} {row.project_name}
                    </div>
                    <div className="text-sm text-muted-foreground">
                      已运行 {row.days_running} 天 · {row.status_label} · 风险{" "}
                      {row.risk_level} · 催签 {row.reminder_count} 次
                    </div>
                  </div>
                  <Button size="sm" onClick={() => createReminder(row.project_id)}>
                    登记催签摘要
                  </Button>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      ) : null}

      {tab === "standby" ? (
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>客户原因窝工单</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {standbyRows.length === 0 ? (
                <p className="text-sm text-muted-foreground">暂无窝工记录</p>
              ) : (
                standbyRows.map((row) => (
                  <div key={row.id} className="rounded-md border p-3 text-sm">
                    <div className="font-medium">
                      {row.standby_no} · {row.reason_code} · {row.status}
                    </div>
                    <div className="text-muted-foreground">
                      项目 #{row.project_id} · {row.standby_hours}h /{" "}
                      {row.standby_man_days} 人天 · 差旅 ¥{row.travel_expense_amount}
                      {row.period_expense_routed ? " · 已切入期间费用" : ""}
                      {row.excluded_from_internal_overrun ? " · 已剥离内部超支" : ""}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>超期驻场追费 VO</CardTitle>
            </CardHeader>
            <CardContent className="flex flex-col gap-3 md:flex-row md:items-end">
              <div className="flex-1">
                <label className="mb-1 block text-sm">项目 ID</label>
                <Input
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                  placeholder="输入项目ID"
                />
              </div>
              <Button variant="outline" onClick={loadOverage}>
                预览超额
              </Button>
              <Button onClick={generateVo} disabled={!overage?.can_generate_vo}>
                一键生成 VO
              </Button>
            </CardContent>
            {overage ? (
              <CardContent className="pt-0 text-sm text-muted-foreground">
                免费额度 {overage.free_commissioning_man_days ?? "未配置"} · 累计{" "}
                {overage.total_man_days} 人天 · 超额 {overage.overage_man_days} · 已主张{" "}
                {overage.claimed_overage_man_days ?? 0} · 未主张{" "}
                {overage.unclaimed_overage_man_days ?? overage.overage_man_days} · 建议金额 ¥
                {overage.suggested_vo_amount}
              </CardContent>
            ) : null}
          </Card>
        </div>
      ) : null}

      {tab === "gate" ? (
        <Card>
          <CardHeader>
            <CardTitle>FAT 发货硬门禁</CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-sm">
                当前租户门禁：
                {config?.fat_hard_gate_enabled ? "已启用" : "未启用（兼容放行）"}
              </span>
              <Button
                size="sm"
                variant="outline"
                onClick={() => toggleGate(!config?.fat_hard_gate_enabled)}
              >
                {config?.fat_hard_gate_enabled ? "关闭门禁" : "启用门禁"}
              </Button>
            </div>
            <div className="flex flex-col gap-3 md:flex-row md:items-end">
              <div className="flex-1">
                <label className="mb-1 block text-sm">项目 ID</label>
                <Input
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                  placeholder="输入项目ID检查门禁"
                />
              </div>
              <Button onClick={checkGate}>检查门禁</Button>
            </div>
            {gateResult ? (
              <pre className="overflow-auto rounded-md bg-slate-50 p-3 text-xs">
                {JSON.stringify(gateResult, null, 2)}
              </pre>
            ) : null}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
