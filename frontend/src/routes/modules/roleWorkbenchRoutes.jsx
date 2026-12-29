import { Route } from "react-router-dom";
import { AppProtectedRoute } from "../../components/common/AppProtectedRoute";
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
            <PmWorkbench />
          </AppProtectedRoute>
        }
      />
      <Route
        path="/workbench/engineer"
        element={
          <AppProtectedRoute>
            <EngineerWorkbench />
          </AppProtectedRoute>
        }
      />
      <Route
        path="/workbench/executive"
        element={
          <AppProtectedRoute>
            <ExecutiveOverview />
          </AppProtectedRoute>
        }
      />
    </>
  );
}
