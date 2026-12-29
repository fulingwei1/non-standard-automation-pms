import { Route } from "react-router-dom";
import { lazyLoad } from "../lazyLoad";
import { ModuleProtectedRoute } from "../../lib/permission";

const ShippedGoodsAuditPage = lazyLoad(() => import("../../pages/ShippedGoodsAuditPage"));

const protect = (element, permission, moduleName) => (
  <ModuleProtectedRoute permission={permission} moduleName={moduleName}>
    {element}
  </ModuleProtectedRoute>
);

export function ShippedGoodsAuditRoutes() {
  return (
    <>
      <Route
        path="/shipped-goods-audit"
        element={protect(
          <ShippedGoodsAuditPage />,
          "shipped_goods_audit:read",
          "发出商品审计",
        )}
      />
    </>
  );
}
