import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import QuoteCalibrationPanel from "../QuoteCalibrationPanel";
import { quoteCalibrationApi } from "../../../services/api/quoteCalibration";

vi.mock("../../../services/api/quoteCalibration", () => ({
  quoteCalibrationApi: {
    searchSimilarProjects: vi.fn(),
    getSimilarForQuote: vi.fn(),
    calibrate: vi.fn(),
    reuseFromProject: vi.fn(),
    applyCalibration: vi.fn(),
    previewReuseTemplate: vi.fn(),
  },
}));

vi.mock("../../../lib/utils", () => ({
  cn: (...args) => args.filter(Boolean).join(" "),
  formatCurrency: (v) => `¥${Number(v || 0).toLocaleString()}`,
}));

describe("QuoteCalibrationPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads similar projects and allows one-click reuse", async () => {
    quoteCalibrationApi.searchSimilarProjects.mockResolvedValue({
      data: {
        items: [
          {
            project_id: 11,
            project_code: "PJ250101001",
            project_name: "历史FCT产线",
            similarity_score: 88,
            similarity_level: "HIGH",
            quoted_amount: 900000,
            actual_cost_total: 720000,
            contract_amount: 950000,
            actual_margin_pct: 24.2,
            overrun_reasons: ["现场调试差旅偏高"],
            equipment_type: "FCT",
            industry: "汽车电子",
          },
        ],
      },
    });
    quoteCalibrationApi.reuseFromProject.mockResolvedValue({
      data: {
        draft_items: [
          { item_name: "物料", qty: 1, unit_price: 500000, cost: 400000 },
        ],
      },
    });

    const onApplyItems = vi.fn();
    render(
      <QuoteCalibrationPanel
        opportunity={{ id: 3, equipment_type: "FCT" }}
        items={[]}
        totalPrice={800000}
        costTotal={500000}
        onApplyItems={onApplyItems}
      />,
    );

    await waitFor(() => {
      expect(screen.getByText("历史FCT产线")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("一键复用模板"));
    await waitFor(() => {
      expect(quoteCalibrationApi.reuseFromProject).toHaveBeenCalled();
      expect(onApplyItems).toHaveBeenCalled();
    });
  });

  it("renders calibration missing items and margin bands", async () => {
    quoteCalibrationApi.searchSimilarProjects.mockResolvedValue({ data: { items: [] } });
    quoteCalibrationApi.calibrate.mockResolvedValue({
      data: {
        mode: "local",
        risk_score: 40,
        risk_level: "MEDIUM",
        summary: "漏项 1 项",
        missing_items: [
          {
            code: "SITE_DEBUG_TRAVEL",
            label: "现场调试差旅",
            suggested_amount: 20000,
            reason: "历史项目常见",
          },
        ],
        underpriced_warnings: [],
        margin_bands: {
          conservative_pct: 20,
          neutral_pct: 28,
          optimistic_pct: 35,
          approval_floor_pct: 30,
          below_approval_floor: false,
          approval_hint: "毛利安全线：DEFAULT 级项目最低审批红线 28%",
        },
        similar_projects: [],
      },
    });

    render(
      <QuoteCalibrationPanel
        opportunity={{ id: 9, equipment_type: "ICT" }}
        items={[{ item_name: "机台", qty: 1, unit_price: 100000, cost: 70000 }]}
        totalPrice={100000}
        costTotal={70000}
      />,
    );

    // 先切到校准页，再点「开始校准」，避免与相似页按钮文案耦合
    fireEvent.click(screen.getByText("报价校准"));
    fireEvent.click(await screen.findByText("开始校准"));

    await waitFor(() => {
      expect(quoteCalibrationApi.calibrate).toHaveBeenCalled();
      expect(screen.getByText("漏项检查")).toBeInTheDocument();
      expect(screen.getByText("现场调试差旅")).toBeInTheDocument();
      expect(screen.getByText("毛利安全线")).toBeInTheDocument();
    });
  });
});
