import { Route } from "react-router-dom";
import { lazyLoad } from "../lazyLoad";
import { ModuleProtectedRoute } from "../../lib/permission";

const ContractSealGuardPage = lazyLoad(
  () => import("../../pages/ContractSealGuard"),
);

export function ContractSealGuardRoutes() {
  return (
    <Route
      path="/contract-seal-guard"
      element={
        <ModuleProtectedRoute
          permission="contract:read"
          moduleName="合同用印守卫"
        >
          <ContractSealGuardPage />
        </ModuleProtectedRoute>
      }
    />
  );
}
