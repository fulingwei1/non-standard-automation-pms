import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useSearchParams } from "react-router-dom";
import MobileProgressReport from "../MobileProgressReport";

const { getWorkOrder, progressReport } = vi.hoisted(() => ({
  getWorkOrder: vi.fn(),
  progressReport: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  productionApi: {
    workOrders: { get: getWorkOrder },
    workReports: { progress: progressReport },
  },
}));

describe("MobileProgressReport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useSearchParams.mockReturnValue([
      new URLSearchParams("workOrderId=3"),
      vi.fn(),
    ]);
    getWorkOrder.mockResolvedValue({
      data: {
        id: 3,
        work_order_no: "WO-3",
        task_name: "接线",
        plan_qty: 5,
        progress: 40,
        actual_start_time: "2026-12-28T08:00:00Z",
      },
    });
    progressReport.mockResolvedValue({ data: { id: 11 } });
  });

  it("loads work order and posts progress payload", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Routes>
          <Route path="*" element={<MobileProgressReport />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByText("WO-3");
    await user.click(screen.getByRole("button", { name: "50%" }));
    await user.click(screen.getByRole("button", { name: /提交进度/ }));

    await waitFor(() => {
      expect(progressReport).toHaveBeenCalledWith(
        expect.objectContaining({
          work_order_id: 3,
          progress_percent: 50,
        }),
      );
    });
  });
});
