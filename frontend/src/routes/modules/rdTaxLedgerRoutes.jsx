import { Route } from "react-router-dom";
import { lazyLoad } from "../lazyLoad";

const RdTaxLedgerPage = lazyLoad(() => import("../../pages/RdTaxLedgerPage"));

export function RdTaxLedgerRoutes() {
  return (
    <>
      <Route path="/rd-tax-ledger" element={<RdTaxLedgerPage />} />
    </>
  );
}
