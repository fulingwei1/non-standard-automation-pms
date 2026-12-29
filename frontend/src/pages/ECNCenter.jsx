import { useMemo } from "react";
import TabbedCenterPage from "../components/layout/TabbedCenterPage";
import ECNManagement from "./ECNManagement";
import ECNTypeManagement from "./ECNTypeManagement";
import ECNStatistics from "./ECNStatistics";
import ECNResponsibilityDashboard from "./ECNResponsibilityDashboard";

export default function ECNCenter() {
  const tabs = useMemo(
    () => [
      {
        value: "management",
        label: "ECN管理",
        permission: "ecn:read",
        render: () => <ECNManagement embedded />,
      },
      {
        value: "types",
        label: "ECN类型",
        permission: "ecn:type:read",
        render: () => <ECNTypeManagement embedded />,
      },
      {
        value: "statistics",
        label: "ECN统计",
        permission: "ecn:statistics:read",
        render: () => <ECNStatistics embedded />,
      },
      {
        value: "responsibility",
        label: "责任复盘",
        permission: "ecn:dashboard:read",
        render: () => <ECNResponsibilityDashboard embedded />,
      },
    ],
    [],
  );

  return (
    <TabbedCenterPage
      title="ECN中心"
      description="统一管理变更单、类型配置、统计分析与责任复盘"
      tabs={tabs}
    />
  );
}
