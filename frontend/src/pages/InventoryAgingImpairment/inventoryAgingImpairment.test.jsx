import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import InventoryAgingImpairment from "./index";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn() },
}));

vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));

vi.mock("../../services/api/inventoryAgingImpairment", () => ({
  inventoryAgingImpairmentApi: {
    summary: vi.fn(),
    listWorksheets: vi.fn(),
    listStaleItems: vi.fn(),
    createWorksheet: vi.fn(),
    getWorksheet: vi.fn(),
    confirmWorksheet: vi.fn(),
    updateStaleItem: vi.fn(),
    reuseDashboard: vi.fn(),
    matchSlowMoving: vi.fn(),
    exportCsvUrl: (id) => `/inventory-aging-impairment/worksheets/${id}/export.csv`,
  },
}));

import { inventoryAgingImpairmentApi as invApi } from "../../services/api/inventoryAgingImpairment";

const summary = {
  as_of_date: "2026-12-28",
  buckets: [
    {
      aging_bucket: "0_90",
      label: "0–90天",
      count: 1,
      book_cost: "1000.00",
      provision: "0.00",
      net_amount: "1000.00",
    },
    {
      aging_bucket: "OVER_2Y",
      label: "2年以上",
      count: 1,
      book_cost: "500.00",
      provision: "500.00",
      net_amount: "0.00",
    },
  ],
  line_count: 2,
  stale_count: 1,
  total_book_cost: "1500.00",
  total_provision: "500.00",
  total_net: "1000.00",
};

function mockOk() {
  invApi.summary.mockResolvedValue({ data: summary });
  invApi.listWorksheets.mockResolvedValue({
    data: {
      items: [
        {
          id: 9,
          version: 1,
          status: "DRAFT",
          total_book_cost: "1500.00",
          total_provision: "500.00",
          total_net: "1000.00",
        },
      ],
      total: 1,
    },
  });
  invApi.listStaleItems.mockResolvedValue({
    data: {
      items: [
        {
          id: 3,
          material_code: "M-OLD",
          material_name: "呆滞轴承",
          aging_days: 800,
          aging_bucket_label: "2年以上",
          stale_reason_label: "超量采购",
          disposal_advice_label: "退供",
          book_cost: "500.00",
          status: "OPEN",
        },
      ],
      total: 1,
    },
  });
  invApi.reuseDashboard.mockResolvedValue({
    data: {
      reuse_count: 1,
      skip_count: 1,
      reuse_rate_pct: "50.00",
      total_saved_amount: "200.00",
      skip_reason_distribution: [
        { reason_code: "CUSTOMER_BRAND", label: "客户指定品牌", count: 1 },
      ],
    },
  });
}

describe("存货库龄与跌价准备页面", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: () => true,
      isLoading: false,
    });
    mockOk();
  });

  it("无库存查看权限时不请求接口", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      isLoading: false,
    });
    render(<InventoryAgingImpairment />);
    expect(
      screen.getByText(/缺少库存查看权限/),
    ).toBeInTheDocument();
    expect(invApi.summary).not.toHaveBeenCalled();
  });

  it("渲染库龄汇总卡片与呆滞料清单", async () => {
    render(<InventoryAgingImpairment />);
    await waitFor(() => {
      expect(screen.getByText("存货库龄与跌价准备")).toBeInTheDocument();
      expect(screen.getByText("2年以上")).toBeInTheDocument();
      expect(screen.getByText(/呆滞轴承/)).toBeInTheDocument();
    });
    expect(invApi.summary).toHaveBeenCalled();
  });

  it("可生成测算底稿", async () => {
    invApi.createWorksheet.mockResolvedValue({
      data: {
        id: 10,
        version: 2,
        status: "DRAFT",
        lines: [],
      },
    });
    render(<InventoryAgingImpairment />);
    await waitFor(() => screen.getByText("生成测算底稿"));
    fireEvent.click(screen.getByText("生成测算底稿"));
    await waitFor(() => {
      expect(invApi.createWorksheet).toHaveBeenCalled();
      expect(screen.getByText(/已生成底稿/)).toBeInTheDocument();
    });
  });

  it("可导出 CSV", async () => {
    api.get.mockResolvedValue({ data: new Blob(["a,b"]) });
    render(<InventoryAgingImpairment />);
    await waitFor(() => screen.getByText("导出CSV"));
    fireEvent.click(screen.getByText("导出CSV"));
    await waitFor(() => {
      expect(api.get).toHaveBeenCalledWith(
        "/inventory-aging-impairment/worksheets/9/export.csv",
        { responseType: "blob" },
      );
    });
  });
});
