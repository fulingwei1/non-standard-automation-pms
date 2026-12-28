import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import SupplierPerformanceBoard from "../index";
import { supplierPerformanceApi } from "../../../services/api/supplierPerformance";

vi.mock("../../../services/api/supplierPerformance", () => ({
  supplierPerformanceApi: {
    getLeaderboard: vi.fn(),
    getQualificationAlerts: vi.fn(),
    getIpoConcentration: vi.fn(),
    getIpoRelatedParties: vi.fn(),
    getIpoPriceAnomalies: vi.fn(),
    evaluate: vi.fn(),
    exportIpoCsv: vi.fn(),
  },
}));

describe("SupplierPerformanceBoard", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    supplierPerformanceApi.getLeaderboard.mockResolvedValue({
      formatted: {
        red_list: [],
        black_list: [],
        all: [],
        summary: { total: 0, grade_a: 0, grade_b: 0, grade_c: 0, grade_d: 0 },
      },
    });
    supplierPerformanceApi.getQualificationAlerts.mockResolvedValue({
      formatted: { items: [], count: 0, warn_days: 30 },
    });
    supplierPerformanceApi.getIpoConcentration.mockResolvedValue({
      formatted: { top_vendors: [], alerts: [] },
    });
    supplierPerformanceApi.getIpoRelatedParties.mockResolvedValue({
      formatted: { items: [] },
    });
    supplierPerformanceApi.getIpoPriceAnomalies.mockResolvedValue({
      formatted: { items: [], count: 0 },
    });
  });

  it("renders the page title and four tabs", async () => {
    render(
      <MemoryRouter>
        <SupplierPerformanceBoard />
      </MemoryRouter>,
    );

    expect(screen.getByText("供应商绩效与IPO核查")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "绩效红黑榜" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "资质到期提醒" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "前五大集中度" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "关联方核查" })).toBeInTheDocument();

    await waitFor(() => {
      expect(supplierPerformanceApi.getLeaderboard).toHaveBeenCalled();
    });
  });
});
