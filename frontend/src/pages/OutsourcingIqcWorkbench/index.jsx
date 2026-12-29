import { useState } from "react";
import { PageHeader } from "../../components/layout";
import {
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../../components/ui/tabs";
import { usePermission } from "../../hooks/usePermission";
import IqcTab from "./IqcTab";
import PerformanceTab from "./PerformanceTab";
import ProgressTab from "./ProgressTab";

const NO_READ_PERMISSION =
  "Current account lacks outsourcing:read and cannot open this workbench.";

export default function OutsourcingIqcWorkbench() {
  const { hasPermission, isLoading } = usePermission();
  const [activeTab, setActiveTab] = useState("progress");
  const canRead = hasPermission("outsourcing:read");
  const canCreate = hasPermission("outsourcing:create");
  const canApprove = hasPermission("outsourcing:approve");

  if (isLoading) {
    return <div className="p-6 text-slate-400">Checking permissions…</div>;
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
        title="Outsourcing Machining & IQC Performance"
        description="Stage progress alerts, IQC disposition loop, and vendor OTD/FPY scoreboard"
      />
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList>
          <TabsTrigger value="progress">Machining progress</TabsTrigger>
          <TabsTrigger value="iqc">IQC disposition</TabsTrigger>
          <TabsTrigger value="perf">Vendor scoreboard</TabsTrigger>
        </TabsList>
        <TabsContent value="progress">
          <ProgressTab canCreate={canCreate} />
        </TabsContent>
        <TabsContent value="iqc">
          <IqcTab canCreate={canCreate} canApprove={canApprove} />
        </TabsContent>
        <TabsContent value="perf">
          <PerformanceTab canCreate={canCreate} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
