import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import MobileScanShortage from "../MobileScanShortage";

const { resolveScan, navigate } = vi.hoisted(() => ({
  resolveScan: vi.fn(),
  navigate: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  mobileWorkshopApi: {
    resolveScan,
  },
}));

describe("MobileScanShortage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useNavigate.mockReturnValue(navigate);
  });

  it("does not show unknown placeholder and navigates on WO resolve", async () => {
    const user = userEvent.setup();
    resolveScan.mockResolvedValue({
      data: {
        scan_type: "WO",
        entity_id: 12,
        code: "WO-12",
        entity: { id: 12, work_order_no: "WO-12", task_name: "装配" },
      },
    });

    render(
      <MemoryRouter>
        <Routes>
          <Route path="*" element={<MobileScanShortage />} />
        </Routes>
      </MemoryRouter>,
    );

    const input = screen.getByPlaceholderText(/扫描或输入工单号/);
    expect(input).toHaveValue("");
    expect(input).not.toHaveValue("unknown");

    await user.type(input, "WO:WO-12");
    await user.keyboard("{Enter}");

    await waitFor(() => {
      expect(resolveScan).toHaveBeenCalledWith("WO:WO-12");
    });
    await waitFor(() => {
      expect(navigate).toHaveBeenCalledWith(
        "/mobile/shortage-report?workOrderId=12",
      );
    });
  });
});
