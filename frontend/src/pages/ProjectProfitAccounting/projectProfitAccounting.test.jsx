import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import ProjectProfitAccountingPage from "./index";
import { projectProfitAccountingApi } from "../../services/api/projectProfitAccounting";

vi.mock("../../services/api/projectProfitAccounting", () => ({
  projectProfitAccountingApi: {
    companySummary: vi.fn(),
    getProjectProfit: vi.fn(),
    ipoExportUrl: (id) => `/project-profit-accounting/projects/${id}/ipo-export`,
  },
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("ProjectProfitAccountingPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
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
  });

  it("renders company totals and project waterfall", async () => {
    render(<ProjectProfitAccountingPage />);

    expect(screen.getByText("Project Profit Accounting")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("PJ250101001")).toBeInTheDocument();
      expect(screen.getAllByText("28.50%").length).toBeGreaterThan(0);
      expect(screen.getAllByText("18.20%").length).toBeGreaterThan(0);
    });

    await waitFor(() => {
      expect(screen.getByText("不含税确认收入")).toBeInTheDocument();
      expect(screen.getByText("ACCRUAL")).toBeInTheDocument();
    });

    expect(projectProfitAccountingApi.companySummary).toHaveBeenCalled();
    expect(projectProfitAccountingApi.getProjectProfit).toHaveBeenCalledWith(1);
  });
});
