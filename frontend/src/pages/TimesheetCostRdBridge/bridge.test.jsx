import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import TimesheetCostRdBridge from "./index";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));

const overview = {
  total_hours: 16,
  total_amount: 3200,
  project_amount: 2000,
  rd_amount: 1200,
  people: [
    {
      user_id: 1,
      user_name: "张工",
      hours: 16,
      project_hour_pct: 50,
      rd_hour_pct: 50,
      project_amount: 2000,
      rd_amount: 1200,
    },
  ],
  lines: [],
};

beforeEach(() => {
  usePermission.mockReturnValue({
    hasPermission: (p) => p === "cost:manage",
    isLoading: false,
  });
  api.get.mockImplementation((url) => {
    if (url.includes("/monthly")) return Promise.resolve({ data: overview });
    if (url.includes("/unposted"))
      return Promise.resolve({
        data: {
          items: [
            {
              timesheet_id: 9,
              user_name: "李工",
              work_date: "2026-12-01",
              hours: 4,
              destination: "RD",
            },
          ],
        },
      });
    if (url.includes("/alerts"))
      return Promise.resolve({
        data: {
          items: [
            {
              user_id: 2,
              user_name: "王工",
              work_date: "2026-12-02",
              total_hours: 13,
              level: "WARN",
            },
          ],
        },
      });
    return Promise.resolve({ data: {} });
  });
  api.post.mockResolvedValue({ data: { success: true } });
});

describe("TimesheetCostRdBridge", () => {
  it("renders overview and alerts", async () => {
    render(<TimesheetCostRdBridge />);
    expect(screen.getByText("工时成本与研发归集联动")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("张工")).toBeInTheDocument());
    expect(screen.getByText("李工")).toBeInTheDocument();
    expect(screen.getByText("王工")).toBeInTheDocument();
    expect(screen.getByText("预警")).toBeInTheDocument();
  });

  it("blocks without permission", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<TimesheetCostRdBridge />);
    expect(screen.getByText(/缺少成本管理权限/)).toBeInTheDocument();
  });

  it("triggers sync unposted", async () => {
    render(<TimesheetCostRdBridge />);
    await waitFor(() => expect(screen.getByText("未入账一键同步")).toBeInTheDocument());
    fireEvent.click(screen.getByText("未入账一键同步"));
    await waitFor(() => expect(api.post).toHaveBeenCalled());
  });
});
