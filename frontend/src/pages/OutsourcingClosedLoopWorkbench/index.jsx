import { useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../components/ui/tabs";
import { usePermission } from "../../hooks/usePermission";
import IssueTab from "./IssueTab";
import WipLedgerTab from "./WipLedgerTab";
import QcInboundTab from "./QcInboundTab";
import ReconciliationTab from "./ReconciliationTab";

const NO_READ_PERMISSION =
  "当前账号没有外协查看权限（outsourcing:read），无法进入外协闭环工作台。";

export default function OutsourcingClosedLoopWorkbench() {
  const { hasPermission, isLoading } = usePermission();
  const [activeTab, setActiveTab] = useState("issues");
  const canRead = hasPermission("outsourcing:read");
  const canCreate = hasPermission("outsourcing:create");
  const canApprove = hasPermission("outsourcing:approve");

  if (isLoading) {
    return <div className="p-6 text-slate-400">正在核对权限…</div>;
  }

  if (!canRead) {
    return (
      <div className="p-6" role="alert">
        {NO_READ_PERMISSION}
      </div>
    );
  }

  return (
    <div className="space-y-6 p-6">
      <PageHeader
        title="外协闭环管理工作台"
        description="发料、在制、质检入库与对账闭环"
      />
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="issues">外协单/发料</TabsTrigger>
          <TabsTrigger value="wip">在制发料</TabsTrigger>
          <TabsTrigger value="qc">质检入库</TabsTrigger>
          <TabsTrigger value="recon">对账单</TabsTrigger>
        </TabsList>
        <TabsContent value="issues">
          <IssueTab canCreate={canCreate} canApprove={canApprove} />
        </TabsContent>
        <TabsContent value="wip">
          <WipLedgerTab />
        </TabsContent>
        <TabsContent value="qc">
          <QcInboundTab canCreate={canCreate} canApprove={canApprove} />
        </TabsContent>
        <TabsContent value="recon">
          <ReconciliationTab canCreate={canCreate} canApprove={canApprove} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
