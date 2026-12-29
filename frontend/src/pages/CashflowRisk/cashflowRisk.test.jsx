import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import CashflowRisk from "./index";
import { cashflowRiskApi } from "../../services/api/cashflowRisk";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/cashflowRisk", () => ({
  cashflowRiskApi: {
    getConfig: vi.fn(),
    updateConfig: vi.fn(),
    calculateOccupation: vi.fn(),
    compareSchemes: vi.fn(),
    listSnapshots: vi.fn(),
    shipCheck: vi.fn(),
    requestSpecialShip: vi.fn(),
    reviewSpecialShip: vi.fn(),
    listSpecialShips: vi.fn(),
    agingOverdue: vi.fn(),
    createCollection: vi.fn(),
    listCollections: vi.fn(),
    warrantyUpcoming: vi.fn(),
    forecast: vi.fn(),
    dashboard: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

vi.mock("../../components/ui", () => ({
  Button: ({ children, onClick, ...rest }) => (
    <button type="button" onClick={onClick} {...rest}>
      {children}
    </button>
  ),
}));

describe("CashflowRisk workspace", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: (code) => code === "cashflow_risk:read",
      isLoading: false,
    });
    cashflowRiskApi.listSnapshots.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
    cashflowRiskApi.calculateOccupation.mockResolvedValue({
      data: {
        data: {
          result: {
            peak_occupation: 420000,
            interest_cost: 8600,
            gross_margin_before: 25,
            net_margin_after: 24.14,
            risk_level: "YELLOW",
          },
        },
      },
    });
    cashflowRiskApi.compareSchemes.mockResolvedValue({
      data: {
        data: {
          best_scheme: "3-3-3-1",
          worst_scheme: "0-5-4-1",
          net_margin_spread: 1.2,
          items: [
            {
              scheme_name: "3-3-3-1",
              peak_occupation: 420000,
              interest_cost: 8600,
              gross_margin_before: 25,
              net_margin_after: 24.14,
              risk_level: "YELLOW",
            },
            {
              scheme_name: "0-5-4-1",
              peak_occupation: 750000,
              interest_cost: 15200,
              gross_margin_before: 25,
              net_margin_after: 23.48,
              risk_level: "RED",
            },
          ],
        },
      },
    });
    cashflowRiskApi.forecast.mockResolvedValue({
      data: {
        data: {
          as_of: "2026-12-29",
          horizons: {
            d30: { label: "未来30天", amount: 120000, count: 2, items: [] },
            d60: { label: "未来60天", amount: 260000, count: 4, items: [] },
            d90: { label: "未来90天", amount: 410000, count: 6, items: [] },
          },
          overdue: { total_count: 1, total_amount: 30000 },
          high_occupation_projects: [],
        },
      },
    });
    cashflowRiskApi.agingOverdue.mockResolvedValue({
      data: {
        data: {
          total_count: 1,
          total_amount: 30000,
          aging_buckets: {
            D1_30: { label: "1–30天", count: 1, amount: 30000, items: [] },
          },
          items: [
            {
              payment_plan_id: 11,
              project_id: 8,
              payment_name: "验收款",
              planned_date: "2026-12-01",
              overdue_days: 28,
              outstanding: 30000,
            },
          ],
        },
      },
    });
    cashflowRiskApi.listCollections.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
    cashflowRiskApi.warrantyUpcoming.mockResolvedValue({
      data: {
        data: {
          remind_days: 30,
          total_count: 1,
          total_amount: 10000,
          items: [
            {
              payment_plan_id: 21,
              project_id: 8,
              payment_name: "质保金",
              due_date: "2027-01-10",
              days_to_due: 12,
              outstanding: 10000,
              status: "UPCOMING",
            },
          ],
        },
      },
    });
  });

  it("renders workspace title and simulator form", async () => {
    render(<CashflowRisk />);
    expect(screen.getByText("现金流风险看板")).toBeInTheDocument();
    expect(screen.getByText("开始测算")).toBeInTheDocument();
    await waitFor(() => {
      expect(cashflowRiskApi.listSnapshots).toHaveBeenCalled();
    });
  });

  it("calculates occupation and shows risk level", async () => {
    render(<CashflowRisk />);
    fireEvent.click(screen.getByRole("button", { name: "开始测算" }));
    await waitFor(() => {
      expect(screen.getByText("YELLOW")).toBeInTheDocument();
    });
    expect(cashflowRiskApi.calculateOccupation).toHaveBeenCalled();
  });

  it("switches to forecast tab and shows horizon cards", async () => {
    render(<CashflowRisk />);
    fireEvent.click(screen.getByRole("button", { name: "回款预测" }));
    await waitFor(() => {
      expect(screen.getByText("未来30天")).toBeInTheDocument();
    });
    expect(screen.getByText("未来90天")).toBeInTheDocument();
    expect(cashflowRiskApi.forecast).toHaveBeenCalled();
  });

  it("opens collection follow-up drawer from aging tab", async () => {
    render(<CashflowRisk />);
    fireEvent.click(screen.getByRole("button", { name: "逾期账龄" }));
    await waitFor(() => {
      expect(screen.getByText("验收款")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole("button", { name: "催收跟进" }));
    expect(screen.getByRole("heading", { name: "催收跟进" })).toBeInTheDocument();
    expect(screen.getByText("承诺回款日")).toBeInTheDocument();
    expect(screen.getByText("下次跟进日")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "登记跟进" })).toBeInTheDocument();
  });

  it("switches to warranty tab and shows upcoming deposit", async () => {
    render(<CashflowRisk />);
    fireEvent.click(screen.getByRole("button", { name: "质保金到期" }));
    await waitFor(() => {
      expect(screen.getByText("即将到期")).toBeInTheDocument();
    });
    expect(cashflowRiskApi.warrantyUpcoming).toHaveBeenCalled();
  });

  it("blocks access without cashflow risk permission", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<CashflowRisk />);
    expect(screen.getByText(/无回款风控查看权限/)).toBeInTheDocument();
  });
});
