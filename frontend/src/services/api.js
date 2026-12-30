import api from "./api/client.js";

export default api;
export { api };

export * from "./api/acceptance.js";
export * from "./api/admin.js";
export * from "./api/alerts.js";
export * from "./api/auth.js";
export * from "./api/businessSupport.js";
export * from "./api/customerCommunication.js";
export * from "./api/crm.js";
export * from "./api/budget.js";
export * from "./api/enterpriseBudget.js";
export * from "./api/ecn.js";
export * from "./api/engineering.js";
export * from "./api/rdPrototype.js";
export * from "./api/funnel.js";
export * from "./api/finance.js";
export * from "./api/hr.js";
export * from "./api/issues.js";
export * from "./api/org.js";
export * from "./api/pmo.js";
export * from "./api/presales.js";
export * from "./api/presaleWorkbench.js";
export * from "./api/procurement.js";
export * from "./api/longLeadKit.js";
export * from "./api/production.js";
export * from "./api/mobileWorkshop.js";
export * from "./api/progress.js";
export * from "./api/projectRoles.js";
export * from "./api/projects.js";
export * from "./api/sales.js";
export * from "./api/service.js";
export * from "./api/stageTemplates.js";
export * from "./api/stageViews.js";
export * from "./api/taskCenter.js";
export * from "./api/workload.js";
export * from "./api/strategy.js";
export * from "./api/shortage.js";
export * from "./api/warehouse.js";
export * from "./api/supplierPriceTrend.js";
export * from "./api/supplierOnboarding.js";
export * from "./api/procurementPriceFairness.js";
export * from "./api/ganttDependency.js";
export * from "./api/performanceContract.js";
export * from "./api/ecnBom.js";
export * from "./api/fieldCommissioning.js";
export * from "./api/multiCurrency.js";
export * from "./api/aiSales";
export * from "./api/intelligentQuote";
export * from "./api/quoteCalibration";
export * from "./api/engineerScheduling.js";
export * from "./api/scheduleOptimization.js";
export * from "./api/templateConfig.js";
export * from "./api/scheduleGeneration.js";
export * from "./api/teamGeneration.js";
export * from "./api/marginPrediction.js";
export * from "./api/resourceOverview.js";
export * from "./api/resourcePlan.js";
export * from "./api/analytics.js";
export {
  submitApproval,
  approveApproval,
  rejectApproval,
  delegateApproval,
  withdrawApproval,
  getApprovalHistory,
  getApprovalDetail,
  getMyApprovalTasks,
  submitEcnApproval,
  submitQuoteApproval,
  submitContractApproval,
  submitInvoiceApproval,
  APPROVAL_STATUS,
  calculateProgress,
  unifiedApprovalApi,
  default as approvalApi,
} from "./api/approval.js";
export { assemblyKitApi as legacyAssemblyKitApi } from "./api/assemblyKit.js";
export * from "./api/quality.js";
export * from "./api/quoteCompare.js";
export * from "./api/laborCost.js";
export * from "./api/lessons.js";
export * from "./api/nodeTasks.js";
export * from "./api/costCollection.js";
export * from "./api/costVariance.js";
export * from "./api/engineer.js";

export * from "./api/acceptanceTemplate.js";
export * from "./api/adminApproval.js";
export * from "./api/alertSubscription.js";
export * from "./api/approvalCenter.js";
export * from "./api/arrival.js";
export * from "./api/assembly.js";
export * from "./api/assessment.js";
export * from "./api/bidding.js";
export * from "./api/communication.js";
export * from "./api/contractApproval.js";
export * from "./api/costTemplate.js";
export * from "./api/cpq.js";
export * from "./api/customerService.js";
export * from "./api/dependency.js";
export * from "./api/engineerKnowledge.js";
export * from "./api/goodsReceipt.js";
export * from "./api/inventory.js";
export * from "./api/knowledge.js";
export * from "./api/knowledgeBase.js";
export * from "./api/leadAssessment.js";
export * from "./api/materialReadiness.js";
export * from "./api/paymentApproval.js";
export * from "./api/position.js";
export * from "./api/productionException.js";
export * from "./api/projectSettlement.js";
export * from "./api/purchaseOrder.js";
export * from "./api/purchaseRequest.js";
export * from "./api/quotation.js";
export * from "./api/report.js";
export * from "./api/salesProject.js";
export * from "./api/schedulerConfig.js";
export * from "./api/serviceAnalytics.js";
export * from "./api/settings.js";
export * from "./api/shortageReport.js";
export * from "./api/solution.js";
export * from "./api/staff.js";
export * from "./api/staffing.js";
export * from "./api/substitution.js";
export * from "./api/task.js";
export * from "./api/technicalParameter.js";
export * from "./api/workOrder.js";
export * from "./api/worker.js";
export * from "./api/workshop.js";
export * from "./api/requirementExtraction.js";
export * from "./api/relationshipMaturity.js";
export * from "./api/otd.js";
export * from "./api/rdTaxLedger.js";
export * from "./api/rdCostIsolation";
export * from "./api/distributorTradeControl";
export * from "./api/fixedAssetLifecycle.js";
export * from "./api/marginCostRedline.js";
export * from "./api/roleWorkbench.js";
export * from "./api/ipoAuditPack.js";
export * from "./api/designReviewBomBaseline.js";
export * from "./api/supplierPerformance.js";
export * from "./api/inventoryAgingImpairment.js";
export * from "./api/creditAgingProvision.js";
export * from "./api/fatSatChecklist.js";
export * from "./api/equipmentCalibrationDepreciation.js";
export * from "./api/salesExpenseCompliance.js";
export * from "./api/contractSealGuard.js";
export * from "./api/periodClosing.js";
export * from "./api/shippedGoodsAudit.js";
export * from "./api/projectProfitAccounting.js";
export * from "./api/relatedPartyControl.js";
export * from "./api/performanceLoop.js";
export * from "./api/feishuIntegration.js";
export * from "./api/financeVoucherExport.js";
export * from "./api/voucherEvidence.js";
export * from "./api/erpConnector.js";
export * from "./api/revenueCompliance.js";
export * from "./api/ipoInventoryCompliance.js";
export * from "./api/ipoWorkpaperHub.js";
