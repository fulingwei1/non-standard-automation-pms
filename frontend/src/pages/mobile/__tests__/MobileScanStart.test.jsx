import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import MobileScanStart from "../MobileScanStart";

const { resolveScan, getWorkOrder, startReport } = vi.hoisted(() => ({
  resolveScan: vi.fn(),
  getWorkOrder: vi.fn(),
  startReport: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  productionApi: {
    workOrders: {
      get: getWorkOrder,
      list: vi.fn(),
    },
    workReports: {
      start: startReport,
    },
  },
  mobileWorkshopApi: {
    resolveScan,
  },
}));

vi.mock("../mobileScanStartHelpers", async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    readOfflineStartQueue: () => [],
    flushOfflineStartWorkReports: vi.fn(async () => ({
      attempted: 0,
      synced: 0,
      remaining: 0,
    })),
    enqueueOfflineStartWorkReport: vi.fn(),
    isLikelyOfflineStartError: () => false,
  };
});

describe("MobileScanStart", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("resolves WO scan and starts work report", async () => {
    const user = userEvent.setup();
    resolveScan.mockResolvedValue({
      data: {
        scan_type: "WO",
        entity_id: 7,
        code: "WO-7",
      },
    });
    getWorkOrder.mockResolvedValue({
      data: {
        id: 7,
        work_order_no: "WO-7",
        task_name: "装配",
        status: "ASSIGNED",
        project_name: "P1",
        workshop_name: "W1",
        workstation_name: "S1",
        plan_qty: 10,
      },
    });
    startReport.mockResolvedValue({ data: { id: 1 } });

    render(
      <MemoryRouter initialEntries={["/mobile/scan-start"]}>
        <Routes>
          <Route path="/mobile/scan-start" element={<MobileScanStart />} />
          <Route path="/mobile/tasks" element={<div>tasks</div>} />
        </Routes>
      </MemoryRouter>,
    );

    const input = screen.getByPlaceholderText(/扫描或输入工单号/);
    await user.type(input, "WO:WO-7");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(resolveScan).toHaveBeenCalledWith("WO:WO-7");
    });

    await screen.findByText("WO-7");
    await user.click(screen.getByRole("button", { name: /确认开工/ }));

    await waitFor(() => {
      expect(startReport).toHaveBeenCalledWith(
        expect.objectContaining({ work_order_id: 7 }),
      );
    });
  });
});
