import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import RevenueCompliancePage from "./index";
import { MODE_LABELS, formatMoney } from "./utils";

vi.mock("../../hooks/usePermission", () => ({
  usePermission: () => ({
    hasPermission: (code) => code === "finance:revenue_compliance:read",
    isLoading: false,
  }),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

vi.mock("../../services/api/revenueCompliance", () => ({
  revenueComplianceApi: {
    dashboard: vi.fn().mockResolvedValue({
      data: {
        confirmed_revenue_gross: "1000.00",
        six_doc_completeness_ratio: 0.5,
        pre_contract_unlinked_count: 1,
        cutoff_red_flag_count: 2,
        timeline_anomaly_count: 1,
      },
    }),
    listRules: vi.fn().mockResolvedValue({ data: { items: [] } }),
    listRecords: vi.fn().mockResolvedValue({ data: { items: [] } }),
    listStocking: vi.fn().mockResolvedValue({ data: { items: [] } }),
    scanStocking: vi.fn().mockResolvedValue({ data: { items: [] } }),
    walkthrough: vi.fn().mockResolvedValue({ data: { items: [] } }),
  },
}));

describe("RevenueCompliance utils", () => {
  it("formats money and mode labels", () => {
    expect(formatMoney("1234.5")).toContain("1");
    expect(MODE_LABELS.FINAL_ACCEPTANCE).toContain("终验");
  });
});

describe("RevenueCompliancePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders KPI and tabs", async () => {
    render(<RevenueCompliancePage />);
    expect(await screen.findByText("IPO 收入确认合规")).toBeInTheDocument();
    expect(await screen.findByText("收入确认与规则配置")).toBeInTheDocument();
    expect(screen.getByText("先备货后签合同台账")).toBeInTheDocument();
    expect(screen.getByText("IPO 六单穿行底稿")).toBeInTheDocument();
  });
});
