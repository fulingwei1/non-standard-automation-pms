import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useSearchParams } from "react-router-dom";
import MobileCompleteReport from "../MobileCompleteReport";

const { getWorkOrder, completeReport } = vi.hoisted(() => ({
  getWorkOrder: vi.fn(),
  completeReport: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  productionApi: {
    workOrders: { get: getWorkOrder },
    workReports: { complete: completeReport },
  },
}));

describe("MobileCompleteReport", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useSearchParams.mockReturnValue([
      new URLSearchParams("workOrderId=9"),
      vi.fn(),
    ]);
    getWorkOrder.mockResolvedValue({
      data: {
        id: 9,
        work_order_no: "WO-9",
        task_name: "调试",
        plan_qty: 4,
        completed_qty: 0,
        qualified_qty: 0,
        actual_start_time: "2026-12-28T08:00:00Z",
      },
    });
    completeReport.mockResolvedValue({ data: { id: 21 } });
  });

  it("submits complete report with integer work_order_id", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter>
        <Routes>
          <Route path="*" element={<MobileCompleteReport />} />
        </Routes>
      </MemoryRouter>,
    );

    await screen.findByText("WO-9");
    await user.click(screen.getByRole("button", { name: /全部完成/ }));
    await user.click(screen.getByRole("button", { name: /确认完工/ }));

    await waitFor(() => {
      expect(completeReport).toHaveBeenCalledWith(
        expect.objectContaining({
          work_order_id: 9,
          completed_qty: 4,
          qualified_qty: 4,
        }),
      );
    });
  });
});
