import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import MarginWaterfallPage from "./index";
import { marginWaterfallApi } from "../../services/api/marginWaterfall";

vi.mock("../../services/api/marginWaterfall", () => ({
  marginWaterfallApi: {
    getRedlight: vi.fn(),
    getProjectWaterfall: vi.fn(),
    generatePostMortem: vi.fn(),
    updatePostMortem: vi.fn(),
    approvePostMortem: vi.fn(),
  },
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

describe("MarginWaterfallPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    marginWaterfallApi.getRedlight.mockResolvedValue({
      data: {
        kpi: {
          avg_signed_margin_rate: 35,
          avg_actual_margin_rate: 8,
          total_margin_erosion: 270000,
          redlight_count: 1,
        },
        leak_ranking: [
          {
            code: "SUPPLY_CHAIN_VARIANCE",
            label: "供应链价差与外协报废损耗",
            erosion_amount: 140000,
            share_pct: 50,
          },
        ],
        items: [
          {
            project_id: 1,
            project_code: "PJ250101001",
            project_name: "Demo Line",
            signed_baseline_margin_rate: 35,
            actual_final_margin_rate: 8,
            margin_erosion_amount: 270000,
          },
        ],
      },
    });
    marginWaterfallApi.getProjectWaterfall.mockResolvedValue({
      data: {
        project_id: 1,
        project_code: "PJ250101001",
        project_name: "Demo Line",
        signed_baseline_margin_rate: 35,
        actual_final_margin_rate: 8,
        margin_erosion_amount: 270000,
        after_sales_expense: {
          amount: 35000,
          note: "终验后物料/人工/差旅仅作期间费用列示，严禁计入 COGS 或扣减项目毛利",
        },
        bridges: [
          { code: "SIGNED_BASELINE", label: "签约基准毛利", sign: "=", amount: 350000 },
          { code: "PRESALE_ESTIMATE_GAP", label: "售前估价/漏项偏差", sign: "+/-", amount: -50000 },
          { code: "ACTUAL_FINAL_MARGIN", label: "实际终验毛利", sign: "=", amount: 80000 },
        ],
        dual_allocation_net_contribution: {
          standard_scientific: {
            net_profit: 50000,
            net_margin_rate: 5,
            total_sga: 20000,
          },
          simple_revenue: {
            net_profit: 45000,
            net_margin_rate: 4.5,
            total_sga: 25000,
          },
          delta: { net_profit: -5000, net_margin_rate: -0.5 },
          note: "终验后售后期间费用独立列示",
        },
      },
    });
    marginWaterfallApi.generatePostMortem.mockResolvedValue({
      data: {
        id: 9,
        report_no: "PM-TEST-001",
        status: "DRAFT",
        contracted_margin_amount: 350000,
        actual_margin_amount: 80000,
        margin_erosion_amount: 270000,
        after_sales_expense: 35000,
        top_overrun_items: [{ label: "物料", overrun_amount: 100000 }],
        top_delay_reasons: [{ reason: "长周期物料" }],
        lessons_learned: "",
        improvement_actions: "",
        feed_back_to_presale: false,
      },
    });
  });

  it("renders KPI, redlight list and after-sales banner", async () => {
    render(
      <MemoryRouter>
        <MarginWaterfallPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("毛利瀑布穿透与终验复盘")).toBeInTheDocument();
    });
    expect(screen.getByText("PJ250101001")).toBeInTheDocument();
    expect(screen.getByText("五大漏损归因排行")).toBeInTheDocument();
    await waitFor(() => {
      expect(
        screen.getByText(/终验后售后期间费用（AFTER_SALES_EXPENSE）/)
      ).toBeInTheDocument();
    });
  });

  it("opens post-mortem drawer", async () => {
    render(
      <MemoryRouter>
        <MarginWaterfallPage />
      </MemoryRouter>
    );
    await waitFor(() => screen.getByText("一键生成复盘报告"));
    fireEvent.click(screen.getByText("一键生成复盘报告"));
    await waitFor(() => {
      expect(screen.getByText("项目复盘报告")).toBeInTheDocument();
      expect(screen.getByText("PM-TEST-001 · DRAFT")).toBeInTheDocument();
    });
  });
});
