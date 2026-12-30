import { useEffect, useState } from "react";
import { PageHeader } from "../../components/layout";
import { usePermission } from "../../hooks/usePermission";
import { revenueComplianceApi } from "../../services/api/revenueCompliance";
import { RulesPanel } from "./RulesPanel";
import { StockingPanel } from "./StockingPanel";
import { WalkthroughPanel } from "./WalkthroughPanel";
import { formatMoney } from "./utils";

const TABS = [
  { id: "rules", label: "收入确认与规则配置" },
  { id: "stocking", label: "先备货后签合同台账" },
  { id: "walkthrough", label: "IPO 六单穿行底稿" },
];

export default function RevenueCompliancePage() {
  const { hasPermission, isLoading } = usePermission();
  const [tab, setTab] = useState("rules");
  const [kpi, setKpi] = useState(null);

  const canRead = hasPermission("finance:revenue_compliance:read");
  const canWrite = hasPermission("finance:revenue_compliance:write");
  const canApprove = hasPermission("finance:revenue_compliance:approve");

  useEffect(() => {
    if (!canRead) return;
    revenueComplianceApi
      .dashboard()
      .then((res) => setKpi(res?.data || res))
      .catch(() => setKpi(null));
  }, [canRead]);

  if (isLoading) {
    return <p className="p-6 text-sm text-muted-foreground">正在核对权限…</p>;
  }
  if (!canRead) {
    return (
      <p className="p-6 text-sm text-muted-foreground">
        当前账号无 IPO 收入确认合规查看权限。
      </p>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="IPO 收入确认合规"
        description="CAS 14 多条件收入确认、先备货后签合同治理、六单穿行尽调底稿"
      />

      {kpi && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <KpiCard
            label="已确认收入（含税）"
            value={formatMoney(kpi.confirmed_revenue_gross)}
          />
          <KpiCard
            label="六单完整率"
            value={`${Math.round((kpi.six_doc_completeness_ratio || 0) * 100)}%`}
          />
          <KpiCard
            label="先备货未补签"
            value={String(kpi.pre_contract_unlinked_count ?? 0)}
            alert={(kpi.pre_contract_unlinked_count || 0) > 0}
          />
          <KpiCard
            label="截止性/倒签红灯"
            value={String(
              (kpi.cutoff_red_flag_count || 0) + (kpi.timeline_anomaly_count || 0)
            )}
            alert={
              (kpi.cutoff_red_flag_count || 0) + (kpi.timeline_anomaly_count || 0) >
              0
            }
          />
        </div>
      )}

      <div className="flex flex-wrap gap-2 border-b border-border pb-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={
              "rounded-md px-3 py-1.5 text-sm " +
              (tab === t.id
                ? "bg-primary text-primary-foreground"
                : "bg-surface-200 text-foreground hover:bg-surface-300")
            }
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "rules" && (
        <RulesPanel canWrite={canWrite} canApprove={canApprove} />
      )}
      {tab === "stocking" && (
        <StockingPanel canWrite={canWrite} canApprove={canApprove} />
      )}
      {tab === "walkthrough" && <WalkthroughPanel />}
    </div>
  );
}

function KpiCard({ label, value, alert }) {
  return (
    <div
      className={
        "rounded-md border px-4 py-3 " +
        (alert ? "status-danger" : "border-border bg-card")
      }
    >
      <div className="text-xs text-muted-foreground">{label}</div>
      <div
        className={
          "mt-1 text-xl font-semibold " + (alert ? "" : "text-foreground")
        }
      >
        {value}
      </div>
    </div>
  );
}
