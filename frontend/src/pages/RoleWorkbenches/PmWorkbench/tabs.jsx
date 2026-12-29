import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ClipboardCheck,
  Package,
  Target,
  TrendingDown,
} from "lucide-react";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "../../../components/ui";
import {
  EmptyHint,
  formatPct,
  HealthBadge,
  MetricCard,
  ShortcutLink,
  TrafficBadge,
} from "../shared";

export const PM_TABS = [
  { value: "progress", label: "进度", icon: Target },
  { value: "kit", label: "物料齐套", icon: Package },
  { value: "risks", label: "风险", icon: AlertTriangle },
  { value: "margin", label: "毛利", icon: TrendingDown },
  { value: "acceptance", label: "验收", icon: ClipboardCheck },
];

export function ProgressTab({ summary }) {
  const progress = summary?.progress || {};
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-4">
        <MetricCard label="整体进度" value={formatPct(progress.progress_pct)} />
        <MetricCard label="当前阶段" value={progress.stage || "—"} />
        <MetricCard
          label="健康度"
          value={<HealthBadge health={progress.health} />}
        />
        <MetricCard
          label="计划交付"
          value={progress.planned_end_date || "—"}
          hint={progress.is_delayed ? "已延期" : "按计划"}
          tone={progress.is_delayed ? "red" : "green"}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <ShortcutLink to={`/projects/${summary?.project?.id}/progress-board`}>
          进度看板
        </ShortcutLink>
        <ShortcutLink to={`/projects/${summary?.project?.id}/workspace`}>
          项目工作区
        </ShortcutLink>
        <ShortcutLink to="/project/management-center?tab=tracking">
          跟踪中心
        </ShortcutLink>
      </div>
    </div>
  );
}

export function KitTab({ summary }) {
  const kit = summary?.kit || {};
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-4">
        <MetricCard
          label="齐套红绿灯"
          value={<TrafficBadge light={kit.traffic_light} />}
          tone={
            String(kit.traffic_light).toUpperCase() === "RED"
              ? "red"
              : String(kit.traffic_light).toUpperCase() === "YELLOW"
                ? "yellow"
                : "green"
          }
        />
        <MetricCard label="齐套率" value={formatPct(kit.kitting_rate)} />
        <MetricCard label="物料状态" value={kit.material_status || "—"} />
        <MetricCard
          label="缺料项"
          value={kit.shortage_items_count ?? 0}
          tone={kit.shortage_items_count > 0 ? "red" : "green"}
        />
      </div>
      {(kit.bottlenecks || []).length > 0 ? (
        <Card hover={false}>
          <CardHeader>
            <CardTitle className="text-base">长交期瓶颈</CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {kit.bottlenecks.slice(0, 8).map((item) => (
              <div
                key={item.id || `${item.material_code}-${item.project_id}`}
                className="flex items-center justify-between rounded-lg border border-white/5 px-3 py-2 text-sm"
              >
                <div>
                  <div className="font-medium text-slate-200">
                    {item.material_code || item.material_name || "物料"}
                  </div>
                  <div className="text-xs text-slate-500">
                    {item.material_name}
                    {item.delay_days != null ? ` · 延误 ${item.delay_days} 天` : ""}
                  </div>
                </div>
                <TrafficBadge light={item.traffic_light} />
              </div>
            ))}
          </CardContent>
        </Card>
      ) : (
        <EmptyHint>当前项目暂无长交期瓶颈项</EmptyHint>
      )}
      <div className="flex flex-wrap gap-2">
        <ShortcutLink to={`/projects/${summary?.project?.id}/long-lead-kit`}>
          长交期齐套看板
        </ShortcutLink>
        <ShortcutLink to="/long-lead-kit">全局齐套红绿灯</ShortcutLink>
      </div>
    </div>
  );
}

export function RisksTab({ summary }) {
  const risks = summary?.risks || {};
  const items =
    risks.items ||
    (risks.notes || []).map((note) => ({ title: note, reason: note }));
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-3">
        <MetricCard
          label="风险等级"
          value={<HealthBadge health={risks.health} />}
          tone={
            risks.health === "H3" ? "red" : risks.health === "H2" ? "yellow" : "green"
          }
        />
        <MetricCard
          label="是否延期"
          value={risks.is_delayed ? "是" : "否"}
          tone={risks.is_delayed ? "red" : "green"}
        />
        <MetricCard label="风险条目" value={items.length} />
      </div>
      {items.length ? (
        <Card hover={false}>
          <CardContent className="space-y-2 p-4">
            {items.map((item, idx) => (
              <div
                key={item.id || idx}
                className="rounded-lg border border-white/5 px-3 py-2 text-sm text-slate-300"
              >
                {item.title || item.reason || item.message || JSON.stringify(item)}
              </div>
            ))}
          </CardContent>
        </Card>
      ) : (
        <EmptyHint>暂无显式风险条目</EmptyHint>
      )}
      <div className="flex flex-wrap gap-2">
        <ShortcutLink to="/otd/dashboard">OTD 风险看板</ShortcutLink>
        <ShortcutLink to="/pmo/risk-wall">风险墙</ShortcutLink>
      </div>
    </div>
  );
}

export function MarginTab({ summary }) {
  const margin = summary?.margin || {};
  const project = margin.project || {};
  if (margin.available === false) {
    return (
      <div className="space-y-4">
        <EmptyHint>{margin.message || "当前账号无毛利/成本查看权限"}</EmptyHint>
        <ShortcutLink to="/finance/margin-cost-redline">毛利成本红线看板</ShortcutLink>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-4">
        <MetricCard
          label="风险灯"
          value={<TrafficBadge light={project.risk_level} />}
          tone={
            project.risk_level === "RED"
              ? "red"
              : project.risk_level === "YELLOW"
                ? "yellow"
                : "green"
          }
        />
        <MetricCard label="当前毛利率" value={formatPct(project.current_margin_rate)} />
        <MetricCard label="预测毛利率" value={formatPct(project.forecast_margin_rate)} />
        <MetricCard label="预算消耗" value={formatPct(project.budget_burn_pct)} />
      </div>
      <div className="flex flex-wrap gap-2">
        <ShortcutLink to="/finance/margin-cost-redline">毛利红线看板</ShortcutLink>
        <ShortcutLink to="/project/management-center?tab=cost&costTab=margin">
          成本毛利中心
        </ShortcutLink>
      </div>
    </div>
  );
}

export function AcceptanceTab({ summary }) {
  const acceptance = summary?.acceptance || {};
  const orders = acceptance.orders || [];
  return (
    <div className="space-y-4">
      <div className="grid gap-4 md:grid-cols-4">
        <MetricCard label="验收单数" value={acceptance.total ?? orders.length} />
        <MetricCard
          label="终验状态"
          value={acceptance.final_status || "—"}
          tone={
            acceptance.final_blocked
              ? "red"
              : acceptance.final_status === "PASSED"
                ? "green"
                : "yellow"
          }
        />
        <MetricCard label="FAT" value={acceptance.fat_status || "—"} />
        <MetricCard label="SAT" value={acceptance.sat_status || "—"} />
      </div>
      {orders.length ? (
        <Card hover={false}>
          <CardContent className="space-y-2 p-4">
            {orders.slice(0, 10).map((order) => (
              <div
                key={order.id}
                className="flex items-center justify-between rounded-lg border border-white/5 px-3 py-2 text-sm"
              >
                <div>
                  <div className="font-medium text-slate-200">
                    {order.order_no || order.id} · {order.acceptance_type}
                  </div>
                  <div className="text-xs text-slate-500">{order.status}</div>
                </div>
                <Link
                  className="text-sky-400 hover:underline"
                  to={`/quality/acceptance/${order.id}`}
                >
                  查看
                </Link>
              </div>
            ))}
          </CardContent>
        </Card>
      ) : (
        <EmptyHint>暂无验收记录</EmptyHint>
      )}
      <div className="flex flex-wrap gap-2">
        <ShortcutLink to="/delivery/acceptance-center">交付验收中心</ShortcutLink>
        <ShortcutLink to="/quality/acceptance-compliance">验收合规存证</ShortcutLink>
      </div>
    </div>
  );
}
