import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import IpoInventoryCompliancePage from "./index";

vi.mock("../../hooks/usePermission", () => ({
  usePermission: () => ({
    hasPermission: (code) =>
      code === "finance:inventory_compliance:read" ||
      code === "finance:inventory_compliance:write",
    isLoading: false,
  }),
}));

vi.mock("../../services/api/ipoInventoryCompliance", () => ({
  ipoInventoryComplianceApi: {
    summary: vi.fn(async () => ({
      data: {
        snapshot_id: 1,
        snapshot_no: "IIC-001",
        shipped_balance: "1000.00",
        overdue_count: 2,
        stale_ratio: "0.1200",
        variance_count: 1,
        consumption_alert_count: 3,
        finding_count: 6,
      },
    })),
    listShippedGoods: vi.fn(async () => ({
      data: {
        items: [
          {
            id: 1,
            title: "发出商品未终验 SHP-1",
            project_code: "PJ001",
            aging_bucket_label: "6-12个月",
            aging_days: 200,
            amount: "1000.00",
            is_red_flag: true,
          },
        ],
        aging_summary: [
          {
            aging_bucket: "6_12M",
            label: "6-12个月",
            count: 1,
            red_count: 1,
            amount: "1000.00",
          },
        ],
        total: 1,
      },
    })),
    listStaleAging: vi.fn(async () => ({
      data: { items: [], total: 0 },
    })),
    listStocktakeVariances: vi.fn(async () => ({
      data: { items: [], total: 0 },
    })),
    listConsumptionAlerts: vi.fn(async () => ({
      data: {
        items: [
          {
            id: 9,
            category: "POST_CLOSE_ISSUE",
            title: "结项后领料 MR-1",
            project_code: "PJ-C",
            amount: "0.00",
            is_red_flag: true,
          },
        ],
        total: 1,
      },
    })),
    runSnapshot: vi.fn(),
    createStocktakeVariance: vi.fn(),
    updateStocktakeVariance: vi.fn(),
    exportWorkpaper: vi.fn(),
  },
}));

describe("IpoInventoryCompliancePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders KPI and tabs", async () => {
    render(<IpoInventoryCompliancePage />);
    await waitFor(() => {
      expect(screen.getByText("IPO 存货账实核查")).toBeInTheDocument();
    });
    expect(screen.getByText("发出商品余额")).toBeInTheDocument();
    expect(screen.getByText("项目异常耗用红灯")).toBeInTheDocument();
    expect(screen.getByText("发出商品超期未验收")).toBeInTheDocument();
    expect(screen.getByText("在途/呆滞与账实差异")).toBeInTheDocument();
    expect(screen.getByText("项目异常耗用核查")).toBeInTheDocument();
  });
});
