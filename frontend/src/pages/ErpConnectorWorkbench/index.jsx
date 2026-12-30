import { useCallback, useState } from "react";
import { PageHeader } from "../../components/layout";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "../../components/ui";
import { usePermission } from "../../hooks/usePermission";
import { erpConnectorApi } from "../../services/api/erpConnector";
import BatchesTab from "./BatchesTab";
import ConnectorTab from "./ConnectorTab";
import { DEFAULT_META } from "./helpers";
import MappingsTab from "./MappingsTab";
import RdmTab from "./RdmTab";
import { Notice, SummaryCards } from "./shared";
import { useRemote } from "./useRemote";

function Workbench({ canWrite, canSync, canPublish, initialTab }) {
  const [tab, setTab] = useState(initialTab);
  const [focusBatchId, setFocusBatchId] = useState(null);
  const fetchSummary = useCallback(() => erpConnectorApi.getDashboard(), []);
  const fetchMeta = useCallback(() => erpConnectorApi.getMeta(), []);
  const summary = useRemote(fetchSummary, {});
  const meta = { ...DEFAULT_META, ...useRemote(fetchMeta, {}).data };

  const changeTab = (next) => {
    setFocusBatchId(null);
    setTab(next);
  };
  const viewBatch = (id) => {
    setFocusBatchId(id);
    setTab("batches");
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="ERP 数据接口与清洗"
        description="金蝶云星空 / 用友 U9·NC / 飞书研发工作台只读适配器与脏数据拦截流水线"
      />
      <Notice>{summary.error}</Notice>
      <SummaryCards summary={summary.data} />
      <Tabs value={tab} onValueChange={changeTab}>
        <TabsList className="max-w-full justify-start overflow-x-auto">
          <TabsTrigger value="connectors">连接器与导入</TabsTrigger>
          <TabsTrigger value="rdm">飞书研发工作台</TabsTrigger>
          <TabsTrigger value="batches">同步清洗批次</TabsTrigger>
          <TabsTrigger value="mappings">科目与主数据映射</TabsTrigger>
        </TabsList>
        <TabsContent value="connectors">
          <ConnectorTab
            meta={meta}
            canWrite={canWrite}
            canSync={canSync}
            onChanged={summary.reload}
            onViewBatch={viewBatch}
          />
        </TabsContent>
        <TabsContent value="rdm">
          <RdmTab
            meta={meta}
            canWrite={canWrite}
            canSync={canSync}
            onChanged={summary.reload}
            onViewBatch={viewBatch}
          />
        </TabsContent>
        <TabsContent value="batches">
          <BatchesTab
            meta={meta}
            canSync={canSync}
            canPublish={canPublish}
            initialBatchId={focusBatchId}
            onChanged={summary.reload}
          />
        </TabsContent>
        <TabsContent value="mappings">
          <MappingsTab meta={meta} canWrite={canWrite} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

export default function ErpConnectorWorkbench({ initialTab = "connectors" }) {
  const { hasPermission, isLoading } = usePermission();
  if (isLoading) return <div className="p-6 text-muted-foreground">正在加载权限…</div>;
  if (!hasPermission("finance:erp_connector:read")) {
    return <div className="p-6 text-muted-foreground">没有访问 ERP 数据接口与清洗的权限</div>;
  }
  return (
    <Workbench
      initialTab={initialTab}
      canWrite={hasPermission("finance:erp_connector:write")}
      canSync={hasPermission("finance:erp_connector:sync")}
      canPublish={hasPermission("finance:voucher_evidence:write")}
    />
  );
}
