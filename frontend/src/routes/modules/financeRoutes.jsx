import { Route, Navigate } from "react-router-dom";
import { lazyLoad } from "../lazyLoad";
import { ModuleProtectedRoute } from "../../lib/permission";

const PayrollCost = lazyLoad(() => import("../../pages/PayrollCost"));
const CostAccounting = lazyLoad(() => import("../../pages/CostAccounting"));
const PaymentApproval = lazyLoad(() => import("../../pages/PaymentApproval"));
const ProjectSettlement = lazyLoad(() => import("../../pages/ProjectSettlement"));
const FinancialReports = lazyLoad(() => import("../../pages/FinancialReports"));
const CostCollection = lazyLoad(() => import("../../pages/CostCollection"));
const QuoteActualCompare = lazyLoad(() => import("../../pages/QuoteActualCompare"));
const CostVarianceAnalysis = lazyLoad(() => import("../../pages/CostVarianceAnalysis"));
const LaborCostDetail = lazyLoad(() => import("../../pages/LaborCostDetail"));
const MultiCurrency = lazyLoad(() => import("../../pages/MultiCurrency"));
const AnalyticsDashboard = lazyLoad(() => import("../../pages/AnalyticsDashboard"));
const FinanceCostCenter = lazyLoad(() => import("../../pages/FinanceCostCenter"));
const ApThreeWayMatchPage = lazyLoad(() => import("../../pages/ApThreeWayMatchPage"));
const MarginCostRedlineDashboard = lazyLoad(
  () => import("../../pages/MarginCostRedlineDashboard")
);
const IpoAuditEvidenceCenter = lazyLoad(
  () => import("../../pages/IpoAuditEvidenceCenter")
);
const InventoryAgingImpairment = lazyLoad(
  () => import("../../pages/InventoryAgingImpairment")
);
const CreditAgingProvision = lazyLoad(
  () => import("../../pages/CreditAgingProvision")
);
const CashflowRisk = lazyLoad(() => import("../../pages/CashflowRisk"));
const EnterpriseBudgetCenter = lazyLoad(
  () => import("../../pages/EnterpriseBudgetCenter")
);
const TimesheetCostRdBridge = lazyLoad(
  () => import("../../pages/TimesheetCostRdBridge")
);
const EquipmentCalibrationDepreciation = lazyLoad(
  () => import("../../pages/EquipmentCalibrationDepreciation")
);
const PeriodClosing = lazyLoad(() => import("../../pages/PeriodClosing"));
const ProjectProfitAccounting = lazyLoad(
  () => import("../../pages/ProjectProfitAccounting")
);
const MarginWaterfall = lazyLoad(
  () => import("../../pages/MarginWaterfall")
);
const DistributorTradeControlPage = lazyLoad(
  () => import("../../pages/DistributorTradeControlPage")
);
const ItgcGroupConsolidationPage = lazyLoad(
  () => import("../../pages/ItgcGroupConsolidationPage")
);
const FixedAssetLifecyclePage = lazyLoad(
  () => import("../../pages/FixedAssetLifecyclePage")
);
const RelatedPartyControl = lazyLoad(
  () => import("../../pages/RelatedPartyControl")
);
const IpoInventoryCompliance = lazyLoad(
  () => import("../../pages/IpoInventoryCompliance")
);
const FeishuIntegration = lazyLoad(
  () => import("../../pages/FeishuIntegration")
);
const FinanceVoucherExport = lazyLoad(
  () => import("../../pages/FinanceVoucherExport")
);
const AiEvidenceWorkbench = lazyLoad(
  () => import("../../pages/AiEvidenceWorkbench")
);
const VoucherEvidencePage = lazyLoad(
  () => import("../../pages/VoucherEvidence")
);
const ErpConnectorWorkbench = lazyLoad(
  () => import("../../pages/ErpConnectorWorkbench")
);
const IpoWorkpaperHub = lazyLoad(
  () => import("../../pages/IpoWorkpaperHub")
);
const RevenueCompliancePage = lazyLoad(
  () => import("../../pages/RevenueCompliance")
);

const protect = (element, permission, moduleName) => (
  <ModuleProtectedRoute
    {...(Array.isArray(permission)
      ? { permissions: permission }
      : { permission })}
    moduleName={moduleName}
  >
    {element}
  </ModuleProtectedRoute>
);

export function FinanceRoutes() {
  return (
    <>
      <Route
        path="/finance/cost-center"
        element={protect(<FinanceCostCenter />, "cost:accounting:read", "成本中心")}
      />
      <Route
        path="/finance/payroll-cost"
        element={protect(<PayrollCost />, "hr:read_sensitive", "人工月结")}
      />
      <Route
        path="/finance/ap-three-way-match"
        element={protect(<ApThreeWayMatchPage />, "ap_three_way_match:read", "采购三单匹配")}
      />
      <Route
        path="/finance/margin-cost-redline"
        element={protect(
          <MarginCostRedlineDashboard />,
          ["cost:read", "cost:accounting:read", "finance:report:read"],
          "毛利成本红线看板"
        )}
      />
      <Route
        path="/ipo-audit-evidence"
        element={protect(<IpoAuditEvidenceCenter />, "ipo_audit:read", "IPO审计证据中心")}
      />
      <Route
        path="/finance/ai-evidence"
        element={protect(
          <AiEvidenceWorkbench />,
          "finance:ai_evidence:read",
          "AI文档识别及证据关联"
        )}
      />
      <Route
        path="/finance/inventory-aging-impairment"
        element={protect(
          <InventoryAgingImpairment />,
          "inventory:view",
          "存货库龄与跌价准备"
        )}
      />
      <Route
        path="/finance/inventory-compliance"
        element={protect(
          <IpoInventoryCompliance />,
          "finance:inventory_compliance:read",
          "IPO存货账实核查"
        )}
      />
      <Route
        path="/finance/credit-aging-provision"
        element={protect(
          <CreditAgingProvision />,
          "finance:read",
          "客户信用与应收账龄"
        )}
      />
      <Route
        path="/finance/cashflow-risk"
        element={protect(
          <CashflowRisk />,
          "cashflow_risk:read",
          "现金流风险看板"
        )}
      />
      <Route
        path="/finance/ipo-workpaper-hub"
        element={protect(
          <IpoWorkpaperHub />,
          "finance:ipo_workpaper:read",
          "发行人IPO合规总控台"
        )}
      />
      <Route
        path="/finance/enterprise-budget"
        element={protect(
          <EnterpriseBudgetCenter />,
          "enterprise_budget:read",
          "全面预算中心"
        )}
      />
      <Route
        path="/finance/timesheet-cost-rd-bridge"
        element={protect(
          <TimesheetCostRdBridge />,
          "cost:manage",
          "工时成本与研发归集联动"
        )}
      />
      <Route
        path="/finance/equipment-calibration-depreciation"
        element={protect(
          <EquipmentCalibrationDepreciation />,
          "equipment_calibration:read",
          "设备校准与研发折旧分摊"
        )}
      />
      <Route
        path="/period-closing"
        element={protect(<PeriodClosing />, "period_closing:read", "月度财务关账")}
      />
      <Route
        path="/finance/project-profit-accounting"
        element={protect(
          <ProjectProfitAccounting />,
          "finance:report:read",
          "项目利润统一口径"
        )}
      />
      <Route
        path="/finance/margin-waterfall"
        element={protect(
          <MarginWaterfall />,
          "finance:margin_waterfall:read",
          "毛利瀑布穿透与终验复盘"
        )}
      />
      <Route
        path="/finance/distributor-trade-control"
        element={protect(
          <DistributorTradeControlPage />,
          "distributor_trade:read",
          "经销商/贸易IPO内控"
        )}
      />
      <Route
        path="/finance/itgc-group-consolidation"
        element={protect(
          <ItgcGroupConsolidationPage />,
          "finance:report:read",
          "ITGC与集团合并"
        )}
      />
      <Route
        path="/finance/fixed-asset-lifecycle"
        element={protect(
          <FixedAssetLifecyclePage />,
          "fixed_asset_lifecycle:read",
          "固定资产全生命周期"
        )}
      />
      <Route
        path="/finance/related-party-control"
        element={protect(
          <RelatedPartyControl />,
          "related_party:read",
          "关联方管控"
        )}
      />
      <Route
        path="/integrations/feishu"
        element={protect(<FeishuIntegration />, "feishu:config", "飞书消息通知")}
      />
      <Route
        path="/finance/voucher-export"
        element={protect(
          <FinanceVoucherExport />,
          "finance_voucher:read",
          "财务凭证导出"
        )}
      />
      <Route
        path="/finance/voucher-evidence"
        element={protect(
          <VoucherEvidencePage />,
          "finance:voucher_evidence:read",
          "凭证外部证据勾稽"
        )}
      />
      <Route
        path="/finance/erp-connector"
        element={protect(
          <ErpConnectorWorkbench />,
          "finance:erp_connector:read",
          "ERP数据接口与清洗"
        )}
      />
      <Route
        path="/finance/erp-connector/feishu-rdm"
        element={protect(
          <ErpConnectorWorkbench key="feishu-rdm" initialTab="rdm" />,
          "finance:erp_connector:read",
          "飞书研发工作台数据接入"
        )}
      />
      <Route
        path="/finance/revenue-compliance"
        element={protect(
          <RevenueCompliancePage />,
          "finance:revenue_compliance:read",
          "IPO收入确认合规"
        )}
      />
      <Route path="/costs" element={protect(<CostAccounting />, "cost:accounting:read", "成本核算")} />
      <Route path="/payment-approval" element={protect(<PaymentApproval />, "payment:approve", "付款审批")} />
      <Route path="/settlement" element={protect(<ProjectSettlement />, "settlement:read", "项目结算")} />
      <Route path="/financial-reports" element={protect(<FinancialReports />, "finance:report:read", "财务报表")} />
      {/* 毛利率预测已整合到报价管理页面的毛利分析 Tab */}
      <Route path="/margin-prediction" element={<Navigate to="/cost-quotes/quotes" replace />} />
      <Route path="/cost-collection" element={protect(<CostCollection />, "cost:accounting:read", "成本归集")} />
      <Route path="/quote-compare" element={protect(<QuoteActualCompare />, "cost:accounting:read", "报价成本对账")} />
      <Route path="/cost-variance" element={protect(<CostVarianceAnalysis />, "cost:accounting:read", "成本差异分析")} />
      <Route path="/labor-cost" element={protect(<LaborCostDetail />, "cost:accounting:read", "人工成本")} />
      <Route path="/multi-currency" element={protect(<MultiCurrency />, "finance:read", "多币种管理")} />
      <Route path="/executive-dashboard" element={<Navigate to="/strategy/strategy-dashboard" replace />} />
      <Route
        path="/finance/analytics-dashboard"
        element={protect(<AnalyticsDashboard />, "finance:report:read", "财务分析")}
      />
    </>
  );
}
