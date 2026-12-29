import { Route } from "react-router-dom";
import { AppProtectedRoute } from "../../components/common/AppProtectedRoute";
import { WorkbenchProtectedRoute } from "../../components/common/WorkbenchProtectedRoute";
import { lazyLoad } from "../lazyLoad";

const PmWorkbench = lazyLoad(
  () => import("../../pages/RoleWorkbenches/PmWorkbench"),
);
const EngineerWorkbench = lazyLoad(
  () => import("../../pages/RoleWorkbenches/EngineerWorkbench"),
);
const ExecutiveOverview = lazyLoad(
  () => import("../../pages/RoleWorkbenches/ExecutiveOverview"),
);

export function RoleWorkbenchRoutes() {
  return (
    <>
      <Route
        path="/workbench/pm"
        element={
          <AppProtectedRoute>
            <WorkbenchProtectedRoute workbenchKey="pm">
              <PmWorkbench />
            </WorkbenchProtectedRoute>
          </AppProtectedRoute>
        }
      />
      <Route
        path="/workbench/engineer"
        element={
          <AppProtectedRoute>
            <WorkbenchProtectedRoute workbenchKey="engineer">
              <EngineerWorkbench />
            </WorkbenchProtectedRoute>
          </AppProtectedRoute>
        }
      />
      <Route
        path="/workbench/executive"
        element={
          <AppProtectedRoute>
            <WorkbenchProtectedRoute workbenchKey="executive">
              <ExecutiveOverview />
            </WorkbenchProtectedRoute>
          </AppProtectedRoute>
        }
      />
    </>
  );
}
