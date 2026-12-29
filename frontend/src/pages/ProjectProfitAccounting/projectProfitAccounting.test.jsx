import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import ProjectProfitAccountingPage from "./index";
import { projectProfitAccountingApi } from "../../services/api/projectProfitAccounting";

vi.mock("../../services/api/projectProfitAccounting", () => ({
  projectProfitAccountingApi: {
    companySummary: vi.fn(),
    getProjectProfit: vi.fn(),
    getAllocationScheme: vi.fn(),
    putAllocationScheme: vi.fn(),
    allocationComparison: vi.fn(),
    allocationComparisonExportUrl: () =>
      "/project-profit-accounting/allocation-comparison/export",
    ipoExportUrl: (id) => `/project-profit-accounting/projects/${id}/ipo-export`,
  },
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("ProjectProfitAccountingPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    projectProfitAccountingApi.getAllocationScheme.mockResolvedValue({
      data: {
        default_scheme: "STANDARD_SCIENTIFIC",
        default_scheme_label: "标准科学版",
      },
    });
    projectProfitAccountingApi.companySummary.mockResolvedValue({
      data: {
        items: [
          {
            project_id: 1,
            project_code: "PJ250101001",
            project_name: "Demo Line",
            gross_margin_rate: 28.5,
            net_margin_rate: 18.2,
          },
        ],
        totals: {
          revenue_ex_tax: 1000000,
          cogs_amount: 715000,
          gross_profit: 285000,
          gross_margin_rate: 28.5,
          net_profit: 182000,
          net_margin_rate: 18.2,
        },
      },
    });
    projectProfitAccountingApi.getProjectProfit.mockResolvedValue({
      data: {
        project_id: 1,
        revenue_basis: "CONTRACT_NET",
        tax_rate: 13,
        allocation_scheme: "STANDARD_SCIENTIFIC",
        allocation_scheme_label: "标准科学版",
        final_acceptance_cutoff_date: "2026-06-01",
        waterfall: [
          { label: "不含税确认收入", sign: "+", amount: 1000000 },
          { label: "主营业务成本(COGS)", sign: "-", amount: 715000 },
          { label: "项目毛利润", sign: "=", amount: 285000 },
          { label: "项目净利润", sign: "=", amount: 182000 },
        ],
        warranty_provision: { balance: 15000 },
        warranty_ledger: [
          {
            id: 1,
            entry_type: "ACCRUAL",
            entry_date: "2026-06-01",
            amount: 20000,
            balance_after: 20000,
          },
        ],
      },
    });
    projectProfitAccountingApi.allocationComparison.mockResolvedValue({
      data: {
        conservation: { conserved: true },
        totals: {
          STANDARD_SCIENTIFIC: { net_profit: 280000, net_margin_rate: 28 },
          SIMPLE_REVENUE: { net_profit: 270000, net_margin_rate: 27 },
          delta: { delta_net_profit: -10000 },
        },
        items: [
          {
            project_id: 1,
            project_code: "PJ250101001",
            project_name: "Demo Line",
            STANDARD_SCIENTIFIC: { net_profit: 280000, net_margin_rate: 28 },
            SIMPLE_REVENUE: { net_profit: 270000, net_margin_rate: 27 },
            delta: {
              delta_sales: 0,
              delta_admin: 8000,
              delta_finance: -6000,
              delta_net_profit: -2000,
            },
            drivers: {
              revenue_share: 0.6,
              hours_share: 0.2,
              capital_share: 0.8,
              explanation: ["管理费用：标准版按工时占比，极简版按收入占比"],
            },
          },
        ],
      },
    });
  });

  it("renders company totals and project waterfall", async () => {
    render(<ProjectProfitAccountingPage />);

    expect(screen.getByText("Project Profit Accounting")).toBeInTheDocument();
    expect(screen.getByText("标准科学版")).toBeInTheDocument();
    expect(screen.getByText("极简一致版")).toBeInTheDocument();
    expect(screen.getByText("双口径对比视图")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("PJ250101001")).toBeInTheDocument();
      expect(screen.getAllByText("28.50%").length).toBeGreaterThan(0);
    });

    await waitFor(() => {
      expect(screen.getByText("不含税确认收入")).toBeInTheDocument();
      expect(screen.getByText("ACCRUAL")).toBeInTheDocument();
    });
  });

  it("switches to dual comparison view", async () => {
    render(<ProjectProfitAccountingPage />);
    fireEvent.click(screen.getByText("双口径对比视图"));

    await waitFor(() => {
      expect(projectProfitAccountingApi.allocationComparison).toHaveBeenCalled();
      expect(screen.getByText("Δ Admin")).toBeInTheDocument();
      expect(screen.getByText("Drivers")).toBeInTheDocument();
    });
  });
});
