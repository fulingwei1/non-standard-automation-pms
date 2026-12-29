/**
 * Workshop assembly / in-house commissioning + packing shipment closed loop board.
 */
import { useMemo } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import TabbedCenterPage from "../../components/layout/TabbedCenterPage";
import { usePermission } from "../../hooks/usePermission";
import AssemblyTab from "./AssemblyTab";
import ShipmentTab from "./ShipmentTab";

export default function AssemblyShippingPage() {
  const { projectId: routeProjectId } = useParams();
  const [searchParams] = useSearchParams();
  const projectId = routeProjectId || searchParams.get("projectId") || "";
  const { hasPermission } = usePermission();
  const canWriteAssembly = hasPermission("production:assembly:write");
  const canWriteShipment = hasPermission("production:shipment:write");
  const canOverride = hasPermission("production:shipment:approve_override");

  const tabs = useMemo(
    () => [
      {
        value: "assembly",
        label: "Workshop assembly",
        permission: "production:assembly:read",
        render: () => (
          <AssemblyTab projectId={projectId} canWrite={canWriteAssembly} />
        ),
      },
      {
        value: "shipment",
        label: "Packing & shipment",
        permission: "production:shipment:read",
        render: () => (
          <ShipmentTab
            projectId={projectId}
            canWrite={canWriteShipment}
            canOverride={canOverride}
          />
        ),
      },
    ],
    [projectId, canWriteAssembly, canWriteShipment, canOverride]
  );

  return (
    <TabbedCenterPage
      title="Assembly & Shipping Loop"
      description="Track kit→FAT assembly progress, dual-gate shipment release, packing list and customer sign-off."
      tabs={tabs}
      defaultTab="assembly"
    />
  );
}
