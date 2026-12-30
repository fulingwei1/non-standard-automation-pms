import { Route, Navigate } from "react-router-dom";
import { lazyLoad } from "../lazyLoad";
import { ModuleProtectedRoute } from "../../lib/permission";

const NotificationCenter = lazyLoad(() => import("../../pages/NotificationCenter"));
const StageTemplateManagement = lazyLoad(() => import("../../pages/StageTemplateManagement"));
const StageTemplateEditor = lazyLoad(() => import("../../pages/StageTemplateEditor"));
const Timesheet = lazyLoad(() => import("../../pages/Timesheet"));
const TimesheetDashboard = lazyLoad(() => import("../../pages/TimesheetDashboard"));
const TimesheetBatchOperations = lazyLoad(() => import("../../pages/TimesheetBatchOperations"));
const Settings = lazyLoad(() => import("../../pages/Settings"));
const UserManagement = lazyLoad(() => import("../../pages/UserManagement"));
const RoleManagement = lazyLoad(() => import("../../pages/RoleManagement"));
const PermissionManagement = lazyLoad(() => import("../../pages/PermissionManagement"));
const SchedulerMonitoringDashboard = lazyLoad(() => import("../../pages/SchedulerMonitoringDashboard"));
const SchedulerConfigManagement = lazyLoad(() => import("../../pages/SchedulerConfigManagement"));
const AuditLogs = lazyLoad(() => import("../../pages/AuditLogs"));
const SodAccessReviewPage = lazyLoad(() => import("../../pages/SodAccessReviewPage"));
const ExternalAuditAccessPage = lazyLoad(() => import("../../pages/ExternalAuditAccessPage"));
const DataImportExport = lazyLoad(() => import("../../pages/DataImportExport"));
const HourlyRateManagement = lazyLoad(() => import("../../pages/HourlyRateManagement"));
const HRManagement = lazyLoad(() => import("../../pages/HRManagement"));
const PresalesIntegration = lazyLoad(() => import("../../pages/PresalesIntegration"));
const ProjectRoles = lazyLoad(() => import("../../pages/ProjectRoles"));
const CustomerManagement = lazyLoad(() => import("../../pages/CustomerManagement"));
const Customer360 = lazyLoad(() => import("../../pages/Customer360"));
const SupplierManagementData = lazyLoad(() => import("../../pages/SupplierManagementData"));
const DepartmentManagement = lazyLoad(() => import("../../pages/DepartmentManagement"));
const OrganizationManagement = lazyLoad(() => import("../../pages/OrganizationManagement"));
const PositionManagement = lazyLoad(() => import("../../pages/PositionManagement"));
const PermissionDebug = lazyLoad(() => import("../../pages/PermissionDebug"));
const AlertCenter = lazyLoad(() => import("../../pages/AlertCenter"));
const AlertDetail = lazyLoad(() => import("../../pages/AlertDetail"));
const AlertRuleConfig = lazyLoad(() => import("../../pages/alert-rule-config"));
const AlertStatistics = lazyLoad(() => import("../../pages/AlertStatistics"));
const AlertSubscription = lazyLoad(() => import("../../pages/AlertSubscription"));
const AlertSubscriptionSettings = lazyLoad(() => import("../../pages/AlertSubscriptionSettings"));
const Acceptance = lazyLoad(() => import("../../pages/Acceptance"));
const ApprovalCenter = lazyLoad(() => import("../../pages/ApprovalCenter"));
const ApprovalDetailPage = lazyLoad(() => import("../../pages/ApprovalDetailPage"));
const IssueManagement = lazyLoad(() => import("../../pages/IssueManagement"));
const IssueTemplateManagement = lazyLoad(() => import("../../pages/IssueTemplateManagement"));
const IssueStatisticsSnapshot = lazyLoad(() => import("../../pages/IssueStatisticsSnapshot"));
const ExceptionManagement = lazyLoad(() => import("../../pages/ExceptionManagement"));
const ShortageAlert = lazyLoad(() => import("../../pages/ShortageAlert"));
const ECNManagement = lazyLoad(() => import("../../pages/ECNManagement"));
const ECNDetail = lazyLoad(() => import("../../pages/ECNDetail"));
const ECNTypeManagement = lazyLoad(() => import("../../pages/ECNTypeManagement"));
const ECNOverdueAlerts = lazyLoad(() => import("../../pages/ECNOverdueAlerts"));
const ECNStatistics = lazyLoad(() => import("../../pages/ECNStatistics"));
const ECNResponsibilityDashboard = lazyLoad(() => import("../../pages/ECNResponsibilityDashboard"));
const ECNCenter = lazyLoad(() => import("../../pages/ECNCenter"));
const TechnicalSpecManagement = lazyLoad(() => import("../../pages/TechnicalSpecManagement"));
const TechnicalReviewList = lazyLoad(() => import("../../pages/TechnicalReviewList"));
const TechnicalReviewDetail = lazyLoad(() => import("../../pages/TechnicalReviewDetail"));
const DesignReviewBomBaseline = lazyLoad(() => import("../../pages/DesignReviewBomBaseline"));
const SpecMatchCheck = lazyLoad(() => import("../../pages/SpecMatchCheck"));
const CustomerServiceDashboard = lazyLoad(() => import("../../pages/CustomerServiceDashboard"));
const ServiceTicketManagement = lazyLoad(() => import("../../pages/ServiceTicketManagement"));
const ServiceRecord = lazyLoad(() => import("../../pages/ServiceRecord"));
const CustomerCommunication = lazyLoad(() => import("../../pages/CustomerCommunication"));
const CustomerSatisfaction = lazyLoad(() => import("../../pages/CustomerSatisfaction"));
const ServiceAnalytics = lazyLoad(() => import("../../pages/ServiceAnalytics"));
const ServiceKnowledgeBase = lazyLoad(() => import("../../pages/ServiceKnowledgeBase"));
const ServiceCenter = lazyLoad(() => import("../../pages/ServiceCenter"));
const WarrantySparePartsWorkbench = lazyLoad(
  () => import("../../pages/WarrantySpareParts")
);
const DeliveryAcceptanceCenter = lazyLoad(() => import("../../pages/DeliveryAcceptanceCenter"));
const RdProjectList = lazyLoad(() => import("../../pages/RdProjectList"));
const RdProjectDetail = lazyLoad(() => import("../../pages/RdProjectDetail"));
const RdProjectWorklogs = lazyLoad(() => import("../../pages/RdProjectWorklogs"));
const RdProjectDocuments = lazyLoad(() => import("../../pages/RdProjectDocuments"));
const RdCostEntry = lazyLoad(() => import("../../pages/RdCostEntry"));
const RdCostIsolationPage = lazyLoad(() => import("../../pages/RdCostIsolationPage"));
const RdCostSummary = lazyLoad(() => import("../../pages/RdCostSummary"));
const RdCostReports = lazyLoad(() => import("../../pages/RdCostReports"));
const RdPrototypeLedger = lazyLoad(() => import("../../pages/RdPrototypeLedger"));
const RdScrapDisposalLedger = lazyLoad(() => import("../../pages/RdScrapDisposalLedger"));
const TagManagement = lazyLoad(() => import("../../pages/TagManagement"));
const EmployeeProfileList = lazyLoad(() => import("../../pages/EmployeeProfileList"));
const EmployeeProfileDetail = lazyLoad(() => import("../../pages/EmployeeProfileDetail"));
const ProjectStaffingNeed = lazyLoad(() => import("../../pages/ProjectStaffingNeed"));
const AIStaffMatching = lazyLoad(() => import("../../pages/AIStaffMatching"));
const MobileWorkerTaskList = lazyLoad(() => import("../../pages/mobile/MobileWorkerTaskList"));
const MobileScanStart = lazyLoad(() => import("../../pages/mobile/MobileScanStart"));
const MobileProgressReport = lazyLoad(() => import("../../pages/mobile/MobileProgressReport"));
const MobileCompleteReport = lazyLoad(() => import("../../pages/mobile/MobileCompleteReport"));
const MobileExceptionReport = lazyLoad(() => import("../../pages/mobile/MobileExceptionReport"));
const MobileMaterialRequisition = lazyLoad(() => import("../../pages/mobile/MobileMaterialRequisition"));
const MobileScanShortage = lazyLoad(() => import("../../pages/mobile/MobileScanShortage"));
const MobileShortageReport = lazyLoad(() => import("../../pages/mobile/MobileShortageReport"));
const MobileMyShortageReports = lazyLoad(() => import("../../pages/mobile/MobileMyShortageReports"));
const MobileFieldAcceptance = lazyLoad(() => import("../../pages/mobile/MobileFieldAcceptance"));
const MobileCommissioning = lazyLoad(() => import("../../pages/mobile/MobileCommissioning"));
const ReportGeneration = lazyLoad(() => import("../../pages/ReportGeneration"));
const ReportTemplates = lazyLoad(() => import("../../pages/ReportTemplates"));
const ReportArchives = lazyLoad(() => import("../../pages/ReportArchives"));
const TemplateConfigList = lazyLoad(() => import("../../pages/TemplateConfigList"));
const TemplateConfigEditor = lazyLoad(() => import("../../pages/TemplateConfigEditor"));
const TemplateCenter = lazyLoad(() => import("../../pages/TemplateCenter"));
const AccountPermissionCenter = lazyLoad(() => import("../../pages/AccountPermissionCenter"));
const OrganizationCenter = lazyLoad(() => import("../../pages/OrganizationCenter"));

const ACCOUNT_PERMISSION_PERMISSIONS = ["USER_VIEW", "ROLE_VIEW"];
const ORG_CENTER_PERMISSIONS = ["system:org:manage", "system:position:manage"];

const protect = (element, permission, moduleName) => (
  <ModuleProtectedRoute permission={permission} moduleName={moduleName}>
    {element}
  </ModuleProtectedRoute>
);

const protectAny = (element, permissions, moduleName) => (
  <ModuleProtectedRoute permissions={permissions} moduleName={moduleName}>
    {element}
  </ModuleProtectedRoute>
);

export function SystemRoutes() {
  return (
    <>
      {/* Alerts */}
      <Route path="/alerts" element={<AlertCenter />} />
      <Route path="/alerts/:id" element={<AlertDetail />} />
      <Route path="/alert-rules" element={<AlertRuleConfig />} />
      <Route path="/alert-statistics" element={<AlertStatistics />} />
      <Route path="/alert-subscription" element={<AlertSubscription />} />
      <Route
        path="/alerts/subscriptions"
        element={<AlertSubscriptionSettings />}
      />
      <Route
        path="/settings/alert-subscriptions"
        element={<AlertSubscriptionSettings />}
      />

      {/* ECN Management */}
      <Route path="/change-management/ecn-center" element={<ECNCenter />} />
      <Route path="/change-management/ecn" element={<ECNManagement />} />
      <Route path="/change-management/ecn/:id" element={<ECNDetail />} />
      <Route path="/change-management/ecn-types" element={<ECNTypeManagement />} />
      <Route path="/change-management/ecn/overdue-alerts" element={<ECNOverdueAlerts />} />
      <Route path="/change-management/ecn/statistics" element={<ECNStatistics />} />
      <Route path="/change-management/ecn/responsibility-dashboard" element={<ECNResponsibilityDashboard />} />
      <Route path="/ecn" element={<ECNManagement />} />
      <Route path="/ecn/:id" element={<ECNDetail />} />
      <Route path="/ecn-types" element={<ECNTypeManagement />} />
      <Route path="/ecn/overdue-alerts" element={<ECNOverdueAlerts />} />
      <Route path="/ecn/statistics" element={<ECNStatistics />} />
      <Route path="/ecn/responsibility-dashboard" element={<ECNResponsibilityDashboard />} />
      <Route path="/exceptions" element={<ExceptionManagement />} />
      <Route path="/shortage-alerts" element={<ShortageAlert />} />

      {/* Quality & Acceptance */}
      <Route path="/acceptance" element={<Acceptance />} />
      <Route path="/approvals" element={<ApprovalCenter />} />
      <Route path="/approvals/:id" element={<ApprovalDetailPage />} />
      <Route path="/issues" element={<IssueManagement />} />
      <Route path="/issue-templates" element={<IssueTemplateManagement />} />
      <Route
        path="/issue-statistics-snapshot"
        element={<IssueStatisticsSnapshot />}
      />

      {/* Technical Spec Management */}
      <Route path="/technical-spec" element={<TechnicalSpecManagement />} />
      <Route path="/technical-reviews" element={<TechnicalReviewList />} />
      <Route
        path="/technical-reviews/new"
        element={<TechnicalReviewDetail />}
      />
      <Route
        path="/technical-reviews/:reviewId"
        element={<TechnicalReviewDetail />}
      />
      <Route
        path="/technical-reviews/:reviewId/edit"
        element={<TechnicalReviewDetail />}
      />
      <Route
        path="/design-review-bom-baseline"
        element={
          <ModuleProtectedRoute permission="bom:read" moduleName="设计评审门禁与BOM基线">
            <DesignReviewBomBaseline />
          </ModuleProtectedRoute>
        }
      />
      <Route path="/spec-match-check" element={<SpecMatchCheck />} />

      {/* Customer Service */}
      <Route path="/service/center" element={<ServiceCenter />} />
      <Route
        path="/service/warranty-spare-parts"
        element={protect(
          <WarrantySparePartsWorkbench />,
          "warranty_spare:read",
          "质保边界与售后备件盈利"
        )}
      />
      <Route path="/delivery/acceptance-center" element={<DeliveryAcceptanceCenter />} />
      <Route
        path="/customer-service-dashboard"
        element={<CustomerServiceDashboard />}
      />
      <Route path="/service-tickets" element={<ServiceTicketManagement />} />
      <Route path="/service-records" element={<ServiceRecord />} />
      <Route
        path="/customer-communications"
        element={<CustomerCommunication />}
      />
      <Route path="/customer-satisfaction" element={<CustomerSatisfaction />} />
      <Route path="/service-analytics" element={<ServiceAnalytics />} />
      <Route
        path="/service-knowledge-base"
        element={<ServiceKnowledgeBase />}
      />

      {/* R&D Project Management */}
      <Route path="/rd-projects" element={<RdProjectList />} />
      <Route path="/rd-projects/:id" element={<RdProjectDetail />} />
      <Route path="/rd-projects/:id/worklogs" element={<RdProjectWorklogs />} />
      <Route
        path="/rd-projects/:id/documents"
        element={<RdProjectDocuments />}
      />
      <Route path="/rd-projects/:id/cost-entry" element={<RdCostEntry />} />
      <Route path="/rd-projects/:id/cost-summary" element={<RdCostSummary />} />
      <Route path="/rd-projects/:id/reports" element={<RdCostReports />} />
      <Route path="/rd-cost-entry" element={<RdCostEntry />} />
      <Route path="/rd-cost-summary" element={<RdCostSummary />} />
      <Route path="/rd-cost-reports" element={<RdCostReports />} />
      <Route
        path="/rd-prototype-ledger"
        element={protect(<RdPrototypeLedger />, "rd_prototype:read", "研发样机台账")}
      />
      <Route
        path="/rd-scrap-disposal-ledger"
        element={protect(<RdScrapDisposalLedger />, "rd_prototype:read", "研发报废处置")}
      />
      <Route path="/rd-cost" element={<Navigate to="/rd-cost-summary" replace />} />
      <Route path="/rd-cost-isolation" element={<RdCostIsolationPage />} />

      {/* AI Staff Matching */}
      <Route path="/staff-matching/tags" element={<TagManagement />} />
      <Route
        path="/staff-matching/profiles"
        element={<EmployeeProfileList />}
      />
      <Route
        path="/staff-matching/profiles/:id"
        element={<EmployeeProfileDetail />}
      />
      <Route
        path="/staff-matching/staffing-needs"
        element={<ProjectStaffingNeed />}
      />
      <Route path="/staff-matching/matching" element={<AIStaffMatching />} />

      {/* Personal Center */}
      <Route path="/work-center" element={<Navigate to="/dashboard" replace />} />
      <Route path="/notifications" element={<NotificationCenter />} />
      <Route path="/timesheet" element={<Timesheet />} />
      <Route path="/timesheet/dashboard" element={<TimesheetDashboard />} />
      <Route path="/timesheet/batch" element={<TimesheetBatchOperations />} />
      <Route path="/settings" element={<Settings />} />

      {/* System Management */}
      <Route
        path="/system/template-center"
        element={protect(<TemplateCenter />, "system:template:manage", "模板中心")}
      />
      <Route
        path="/system/account-permission-center"
        element={protectAny(
          <AccountPermissionCenter />,
          ACCOUNT_PERMISSION_PERMISSIONS,
          "账号权限中心",
        )}
      />
      <Route
        path="/system/organization-center"
        element={protectAny(<OrganizationCenter />, ORG_CENTER_PERMISSIONS, "组织架构中心")}
      />
      <Route path="/stage-templates" element={protect(<StageTemplateManagement />, "system:template:manage", "阶段模板")} />
      <Route
        path="/stage-templates/:templateId/edit"
        element={protect(<StageTemplateEditor />, "system:template:manage", "阶段模板")}
      />
      <Route path="/report-generation" element={protect(<ReportGeneration />, "system:template:manage", "报表生成")} />
      <Route path="/report-templates" element={protect(<ReportTemplates />, "system:template:manage", "报表模板")} />
      <Route path="/report-archives" element={protect(<ReportArchives />, "system:template:manage", "报表归档")} />
      <Route path="/template-configs" element={protect(<TemplateConfigList />, "system:template:manage", "模板配置")} />
      <Route path="/template-configs/new" element={protect(<TemplateConfigEditor />, "system:template:manage", "模板配置")} />
      <Route
        path="/template-configs/edit/:id"
        element={protect(<TemplateConfigEditor />, "system:template:manage", "模板配置")}
      />
      <Route path="/user-management" element={protect(<UserManagement />, "USER_VIEW", "用户管理")} />
      <Route path="/role-management" element={protect(<RoleManagement />, "ROLE_VIEW", "角色管理")} />
      <Route path="/permission-management" element={protectAny(<PermissionManagement />, ACCOUNT_PERMISSION_PERMISSIONS, "权限管理")} />
      <Route
        path="/scheduler-monitoring"
        element={protect(<SchedulerMonitoringDashboard />, "system:scheduler:read", "定时任务")}
      />
      <Route path="/scheduler-config" element={protect(<SchedulerConfigManagement />, "system:scheduler:read", "定时任务配置")} />
      <Route path="/audit-logs" element={protect(<AuditLogs />, "AUDIT_VIEW", "审计日志")} />
      <Route
        path="/system/sod-access-review"
        element={protect(<SodAccessReviewPage />, "sod:read", "SOD权限复核")}
      />
      <Route
        path="/system/external-audit-access"
        element={protect(
          <ExternalAuditAccessPage />,
          "system:external_audit:read",
          "外部审计访问授权",
        )}
      />
      <Route path="/data-import-export" element={protect(<DataImportExport />, "system:data:manage", "数据导入导出")} />
      <Route path="/hourly-rates" element={protect(<HourlyRateManagement />, "hr:update", "工时费率")} />
      <Route path="/hr-management" element={protect(<HRManagement />, "hr:read", "人事管理")} />
      <Route path="/presales-integration" element={<PresalesIntegration />} />
      <Route path="/projects/:id/roles" element={protect(<ProjectRoles />, "project_role:read", "项目角色")} />

      {/* Master Data Management */}
      <Route path="/customer-management" element={protect(<CustomerManagement />, "customer:read", "客户主数据")} />
      <Route path="/customers/:id/360" element={<Customer360 />} />
      <Route path="/sales/customers/:id/360" element={<Customer360 />} />
      <Route
        path="/supplier-management-data"
        element={protect(<SupplierManagementData />, "supplier:read", "供应商主数据")}
      />
      <Route
        path="/department-management"
        element={protectAny(<DepartmentManagement />, ORG_CENTER_PERMISSIONS, "部门管理")}
      />
      <Route
        path="/organization-management"
        element={protectAny(<OrganizationManagement />, ORG_CENTER_PERMISSIONS, "组织管理")}
      />
      <Route
        path="/position-management"
        element={protectAny(<PositionManagement />, ORG_CENTER_PERMISSIONS, "岗位管理")}
      />

      {/* Mobile Pages */}
      <Route path="/mobile/tasks" element={<MobileWorkerTaskList />} />
      <Route path="/mobile/scan-start" element={<MobileScanStart />} />
      <Route
        path="/mobile/progress-report"
        element={<MobileProgressReport />}
      />
      <Route
        path="/mobile/complete-report"
        element={<MobileCompleteReport />}
      />
      <Route
        path="/mobile/exception-report"
        element={<MobileExceptionReport />}
      />
      <Route
        path="/mobile/material-requisition"
        element={<MobileMaterialRequisition />}
      />
      <Route path="/mobile/scan-shortage" element={<MobileScanShortage />} />
      <Route
        path="/mobile/shortage-report"
        element={<MobileShortageReport />}
      />
      <Route
        path="/mobile/my-shortage-reports"
        element={<MobileMyShortageReports />}
      />
      <Route
        path="/mobile/field-acceptance"
        element={<MobileFieldAcceptance />}
      />
      <Route
        path="/mobile/commissioning"
        element={
          <ModuleProtectedRoute
            permission="field_commissioning:read"
            moduleName="现场调试工作台"
          >
            <MobileCommissioning />
          </ModuleProtectedRoute>
        }
      />

      {/* Debug Routes */}
      <Route
        path="/debug/permissions"
        element={protectAny(<PermissionDebug />, ACCOUNT_PERMISSION_PERMISSIONS, "权限调试")}
      />

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </>
  );
}
