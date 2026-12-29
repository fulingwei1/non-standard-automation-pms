import { useMemo } from "react";
import TabbedCenterPage from "../components/layout/TabbedCenterPage";
import { usePermission } from "../hooks/usePermission";
import PayrollCost from "./PayrollCost";
import CostAccounting from "./CostAccounting";
import CostCollection from "./CostCollection";
import QuoteActualCompare from "./QuoteActualCompare";
import CostVarianceAnalysis from "./CostVarianceAnalysis";
import LaborCostDetail from "./LaborCostDetail";

export default function FinanceCostCenter() {
  const { hasPermission, hasAnyPermission } = usePermission();
  const canClose =
    hasPermission("hr:read_sensitive") &&
    hasAnyPermission(["cost:manage", "finance:report:read"]);
  const tabs = useMemo(
    () => [
      {
        value: "accounting",
        label: "成本核算",
        permission: "cost:accounting:read",
        render: () => <CostAccounting />,
      },
      {
        value: "collection",
        label: "成本归集",
        permission: "cost:accounting:read",
        render: () => <CostCollection />,
      },
      {
        value: "quotes",
        label: "三算对比",
        permission: "cost:accounting:read",
        render: () => <QuoteActualCompare />,
      },
      {
        value: "variance",
        label: "成本偏差",
        permission: "cost:accounting:read",
        render: () => <CostVarianceAnalysis />,
      },
      ...(canClose
        ? [
            {
              value: "payroll",
              label: "人工月结",
              permission: "hr:read_sensitive",
              render: () => <PayrollCost />,
            },
          ]
        : []),
      {
        value: "labor",
        label: "人工成本",
        permission: "cost:accounting:read",
        render: () => <LaborCostDetail />,
      },
    ],
    [canClose],
  );

  return (
    <TabbedCenterPage tabs={tabs} showHeader={false} defaultTab="accounting" />
  );
}
