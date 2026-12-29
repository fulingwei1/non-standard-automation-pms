import { Route } from "react-router-dom";
import { ProtectedRoute, QualityProtectedRoute } from "../../components/common/ProtectedRoute";
import { ModuleProtectedRoute } from "../../lib/permission";
import { lazyLoad } from "../lazyLoad";

const QualityWorkstation = lazyLoad(() => import("../../pages/quality/QualityWorkstation"));
const InspectionList = lazyLoad(() => import("../../pages/quality/InspectionList"));
const InspectionDetail = lazyLoad(() => import("../../pages/quality/InspectionDetail"));
const InspectionNew = lazyLoad(() => import("../../pages/quality/InspectionNew"));
const QualityIssues = lazyLoad(() => import("../../pages/quality/QualityIssues"));
const IssueDetail = lazyLoad(() => import("../../pages/quality/IssueDetail"));
const AcceptanceList = lazyLoad(() => import("../../pages/quality/AcceptanceList"));
const AcceptanceDetail = lazyLoad(() => import("../../pages/quality/AcceptanceDetail"));
const AcceptanceCompliancePage = lazyLoad(() => import("../../pages/AcceptanceCompliancePage"));
const QualityReports = lazyLoad(() => import("../../pages/quality/QualityReports"));
const NCManagement = lazyLoad(() => import("../../pages/quality/NCManagement"));
const ReportTemplates = lazyLoad(() => import("../../pages/ReportTemplates"));
const ReportGeneration = lazyLoad(() => import("../../pages/ReportGeneration"));
const ReportArchives = lazyLoad(() => import("../../pages/ReportArchives"));
const FatSatChecklist = lazyLoad(() => import("../../pages/FatSatChecklist"));
const AcceptanceLossPrevention = lazyLoad(
  () => import("../../pages/AcceptanceLossPrevention"),
);
const QualityMrbClaimBridge = lazyLoad(
  () => import("../../pages/QualityMrbClaimBridge"),
);

export function QualityRoutes() {
  return (
    <>
      {/* 质量工作台首页 */}
      <Route
        path="/workstation/quality"
        element={
          <QualityProtectedRoute>
            <QualityWorkstation />
          </QualityProtectedRoute>
        }
      />

      {/* 检验任务 */}
      <Route
        path="/quality/inspections"
        element={
          <QualityProtectedRoute>
            <InspectionList />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/inspections/new"
        element={
          <QualityProtectedRoute>
            <InspectionNew />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/inspections/:id"
        element={
          <QualityProtectedRoute>
            <InspectionDetail />
          </QualityProtectedRoute>
        }
      />

      {/* 质量问题 */}
      <Route
        path="/quality/issues"
        element={
          <QualityProtectedRoute>
            <QualityIssues />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/issues/new"
        element={
          <QualityProtectedRoute>
            <QualityIssues />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/issues/:id"
        element={
          <QualityProtectedRoute>
            <IssueDetail />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/issues/:id"
        element={
          <ProtectedRoute permissionName="问题详情">
            <IssueDetail />
          </ProtectedRoute>
        }
      />

      {/* 验收管理 */}
      <Route
        path="/quality/acceptance"
        element={
          <QualityProtectedRoute>
            <AcceptanceList />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/acceptance/new"
        element={
          <QualityProtectedRoute>
            <AcceptanceList />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/acceptance/:id"
        element={
          <QualityProtectedRoute>
            <AcceptanceDetail />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/acceptance-compliance"
        element={
          <QualityProtectedRoute>
            <AcceptanceCompliancePage />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/acceptance-loss"
        element={
          <ModuleProtectedRoute permission="acceptance_loss:read">
            <AcceptanceLossPrevention />
          </ModuleProtectedRoute>
        }
      />

      {/* 质量报表 */}
      <Route
        path="/quality/reports"
        element={
          <QualityProtectedRoute>
            <QualityReports />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/reports/templates"
        element={
          <QualityProtectedRoute>
            <ReportTemplates />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/reports/generate"
        element={
          <QualityProtectedRoute>
            <ReportGeneration />
          </QualityProtectedRoute>
        }
      />
      <Route
        path="/quality/reports/archives"
        element={
          <QualityProtectedRoute>
            <ReportArchives />
          </QualityProtectedRoute>
        }
      />

      {/* 不合格品管理 */}
      <Route
        path="/quality/nc"
        element={
          <QualityProtectedRoute>
            <NCManagement />
          </QualityProtectedRoute>
        }
      />

      {/* FAT/SAT 调试点检中心 */}
      <Route
        path="/quality/fat-sat-checklist"
        element={
          <ModuleProtectedRoute permission="fat_sat_checklist:read" moduleName="FAT/SAT调试点检">
            <FatSatChecklist />
          </ModuleProtectedRoute>
        }
      />

      {/* 质检隔离 / MRB / 索赔联动 */}
      <Route
        path="/quality/mrb-claim-bridge"
        element={
          <QualityProtectedRoute>
            <QualityMrbClaimBridge />
          </QualityProtectedRoute>
        }
      />
    </>
  );
}
