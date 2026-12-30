import { useState } from "react";
import { PageHeader } from "../../components/layout";
import { usePermission } from "../../hooks/usePermission";
import { AgingPanel } from "./AgingPanel";
import { ForecastPanel } from "./ForecastPanel";
import { SimulatorPanel } from "./SimulatorPanel";
import { WarrantyPanel } from "./WarrantyPanel";

const TABS = [
  { id: "simulator", label: "付款方案测算" },
  { id: "forecast", label: "回款预测" },
  { id: "aging", label: "逾期账龄" },
  { id: "warranty", label: "质保金到期" },
];

export default function CashflowRisk() {
  const { hasPermission, isLoading } = usePermission();
  const [tab, setTab] = useState("simulator");

  if (isLoading) return <p className="p-6 text-sm text-slate-600">正在核对权限…</p>;
  if (!hasPermission("cashflow_risk:read")) {
    return (
      <p className="p-6 text-sm text-slate-600">
        当前账号无回款风控查看权限，无法打开现金流风险看板。
      </p>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="现金流风险看板"
        description="付款方案资金占用测算、30/60/90天回款预测、逾期账龄催收与质保金到期提醒"
      />
      <div className="flex flex-wrap gap-2 border-b border-slate-200 pb-2">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={
              "rounded-md px-3 py-1.5 text-sm " +
              (tab === t.id
                ? "bg-slate-900 text-white"
                : "bg-slate-100 text-slate-700 hover:bg-slate-200")
            }
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === "simulator" && <SimulatorPanel />}
      {tab === "forecast" && <ForecastPanel />}
      {tab === "aging" && <AgingPanel />}
      {tab === "warranty" && <WarrantyPanel />}
    </div>
  );
}
