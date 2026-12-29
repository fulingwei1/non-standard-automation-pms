import { useState } from "react";
import { PageHeader } from "../../components/layout";
import { usePermission } from "../../hooks/usePermission";
import { AgingPanel } from "./AgingPanel";
import { CollectionsPanel } from "./CollectionsPanel";
import { OverridesPanel } from "./OverridesPanel";
import { ProfilesPanel } from "./ProfilesPanel";

const TABS = [
  { id: "profiles", label: "授信额度" },
  { id: "overrides", label: "超限特批" },
  { id: "aging", label: "账龄与坏账" },
  { id: "collections", label: "逾期催收" },
];

export default function CreditAgingProvision() {
  const { hasPermission, isLoading } = usePermission();
  const [tab, setTab] = useState("profiles");

  if (isLoading) return <p className="p-6 text-sm text-slate-600">正在核对权限…</p>;
  if (!hasPermission("finance:read") && !hasPermission("finance:receivable:read")) {
    return (
      <p className="p-6 text-sm text-slate-600">
        当前账号无财务查看权限，无法打开客户信用与应收账龄工作台。
      </p>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="客户信用与应收账龄"
        description="授信额度红黄灯、超限特批、IPO账龄分层与坏账准备测算、逾期催收台账"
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
      {tab === "profiles" && <ProfilesPanel />}
      {tab === "overrides" && <OverridesPanel />}
      {tab === "aging" && <AgingPanel />}
      {tab === "collections" && <CollectionsPanel />}
    </div>
  );
}
