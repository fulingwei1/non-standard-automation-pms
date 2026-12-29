import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import AssemblyShippingPage from "./index";
import { assemblyShippingApi } from "../../services/api/assemblyShipping";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/assemblyShipping", () => ({
  assemblyShippingApi: {
    listTasks: vi.fn(),
    assemblySummary: vi.fn(),
    listShipments: vi.fn(),
    shipmentKpi: vi.fn(),
    createTask: vi.fn(),
    advanceTask: vi.fn(),
    reportBlocker: vi.fn(),
    resolveBlocker: vi.fn(),
    createShipment: vi.fn(),
    gatePreview: vi.fn(),
    getShipment: vi.fn(),
    passGate: vi.fn(),
    markPacked: vi.fn(),
    ship: vi.fn(),
    arrive: vi.fn(),
    sign: vi.fn(),
    financeOverride: vi.fn(),
    addPackingItem: vi.fn(),
    exportPacking: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout/TabbedCenterPage", () => ({
  default: ({ title, tabs }) => (
    <div>
      <h1>{title}</h1>
      {tabs.map((tab) => (
        <div key={tab.value}>
          <h2>{tab.label}</h2>
          {tab.render()}
        </div>
      ))}
    </div>
  ),
}));

describe("AssemblyShippingPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: () => true,
      hasAnyPermission: () => true,
      isLoading: false,
    });
    assemblyShippingApi.listTasks.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            task_no: "ASM-260101-001",
            project_id: 9,
            stage: "KIT_READY",
            status: "ACTIVE",
            progress_pct: 10,
            blockers: [],
          },
        ],
        total: 1,
      },
    });
    assemblyShippingApi.assemblySummary.mockResolvedValue({
      data: {
        in_progress_machines: 1,
        blocked_count: 0,
        completion_rate: 0,
        earliest_predicted_fat_ready: "2026-02-01",
      },
    });
    assemblyShippingApi.listShipments.mockResolvedValue({
      data: { items: [], total: 0 },
    });
    assemblyShippingApi.shipmentKpi.mockResolvedValue({
      data: {
        pending_ship: 0,
        in_transit: 0,
        signed: 0,
        field_ready: 0,
      },
    });
  });

  it("renders assembly board with task and KPI", async () => {
    render(
      <MemoryRouter>
        <AssemblyShippingPage />
      </MemoryRouter>
    );

    expect(screen.getByText("Assembly & Shipping Loop")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("ASM-260101-001")).toBeInTheDocument();
    });
    expect(screen.getByText("Workshop assembly")).toBeInTheDocument();
    expect(screen.getByText("Packing & shipment")).toBeInTheDocument();
  });
});
