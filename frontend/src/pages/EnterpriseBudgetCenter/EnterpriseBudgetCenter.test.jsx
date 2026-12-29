import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import EnterpriseBudgetCenter from "./index";
import { enterpriseBudgetApi } from "../../services/api/enterpriseBudget";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/enterpriseBudget", () => ({
  enterpriseBudgetApi: {
    getBoard: vi.fn(),
    listPlans: vi.fn(),
    listAdjustments: vi.fn(),
    getForecast: vi.fn(),
    createPlan: vi.fn(),
    submitPlan: vi.fn(),
    approvePlan: vi.fn(),
    createVersion: vi.fn(),
    approveAdjustment: vi.fn(),
    exportExecutionCsv: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("EnterpriseBudgetCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: () => true,
    });
    enterpriseBudgetApi.getBoard.mockResolvedValue({
      data: {
        items: [
          {
            plan_id: 1,
            department_name: "公司级",
            version_label: "V1",
            budget_amount: "5000.00",
            reserved_amount: "100.00",
            actual_amount: "200.00",
            available_amount: "4700.00",
            execution_rate: "6.00",
            signal: "GREEN",
          },
        ],
      },
    });
    enterpriseBudgetApi.listPlans.mockResolvedValue({ data: { items: [] } });
    enterpriseBudgetApi.listAdjustments.mockResolvedValue({ data: { items: [] } });
    enterpriseBudgetApi.getForecast.mockResolvedValue({
      data: { items: [], summary: { variance: "0.00" } },
    });
  });

  it("renders workbench title and board rows", async () => {
    render(<EnterpriseBudgetCenter />);
    expect(screen.getByText("全面预算中心")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("公司级")).toBeInTheDocument();
    });
    expect(screen.getByText("GREEN")).toBeInTheDocument();
  });

  it("creates annual draft plan from workbench", async () => {
    enterpriseBudgetApi.createPlan.mockResolvedValue({ data: { id: 9 } });
    render(<EnterpriseBudgetCenter />);
    await waitFor(() => expect(enterpriseBudgetApi.getBoard).toHaveBeenCalled());

    fireEvent.click(screen.getByText("年度编制"));
    fireEvent.click(screen.getByText("创建草稿 V1"));

    await waitFor(() => {
      expect(enterpriseBudgetApi.createPlan).toHaveBeenCalled();
    });
    const payload = enterpriseBudgetApi.createPlan.mock.calls[0][0];
    expect(payload.scope_level).toBe("COMPANY");
    expect(payload.lines).toHaveLength(5);
  });
});
