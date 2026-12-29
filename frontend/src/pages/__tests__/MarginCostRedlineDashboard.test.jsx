import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import MarginCostRedlineDashboard from "../MarginCostRedlineDashboard";

const getDashboard = vi.fn();
const getProjectDrilldown = vi.fn();
const exportWeeklyCsv = vi.fn();
const updateDisposition = vi.fn();

vi.mock("../../services/api/marginCostRedline", () => ({
  marginCostRedlineApi: {
    getDashboard: (...args) => getDashboard(...args),
    getProjectDrilldown: (...args) => getProjectDrilldown(...args),
    exportWeeklyCsv: (...args) => exportWeeklyCsv(...args),
    updateDisposition: (...args) => updateDisposition(...args),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: () => ({
    hasAnyPermission: () => true,
  }),
}));

describe("MarginCostRedlineDashboard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getDashboard.mockResolvedValue({
      data: {
        data: {
          summary: {
            green_count: 2,
            yellow_count: 1,
            red_count: 1,
            high_risk_contract_amount: 500000,
            avg_forecast_margin_rate: 12.5,
            amounts_visible: true,
          },
          projects: [
            {
              project_id: 7,
              project_code: "PJ260101001",
              project_name: "红线样例项目",
              progress_pct: 35,
              pm_name: "张三",
              forecast_margin_rate: 8.2,
              eac_cost: 180000,
              risk_level: "RED",
              root_causes: ["预计完工毛利率偏低"],
              suggested_actions: ["冻结非必要采购"],
            },
          ],
          threshold: {},
        },
      },
    });
    getProjectDrilldown.mockResolvedValue({
      data: {
        data: {
          project: {
            project_id: 7,
            project_name: "红线样例项目",
            root_causes: ["物料超预算"],
            suggested_actions: ["冻结非必要采购"],
            disposition_status: "OPEN",
          },
          budget_breakdown: { material: 100, labor: 50, total: 150 },
          actual_breakdown: { material: 140, labor: 80, total: 220 },
          forecast_breakdown: { material: 160, labor: 90, total: 250 },
        },
      },
    });
  });

  it("renders KPI cards and ranking table", async () => {
    render(<MarginCostRedlineDashboard />);
    expect(await screen.findByText("项目毛利动态预警与成本红线看板")).toBeInTheDocument();
    expect(screen.getByText("红灯项目")).toBeInTheDocument();
    expect(await screen.findByText("红线样例项目")).toBeInTheDocument();
    expect(getDashboard).toHaveBeenCalled();
  });

  it("opens drilldown when ranking row clicked", async () => {
    const user = userEvent.setup();
    render(<MarginCostRedlineDashboard />);
    await screen.findByText("红线样例项目");
    await user.click(screen.getByText("红线样例项目"));
    await waitFor(() => expect(getProjectDrilldown).toHaveBeenCalledWith(7));
    expect(await screen.findByText(/物料超预算/)).toBeInTheDocument();
  });
});
