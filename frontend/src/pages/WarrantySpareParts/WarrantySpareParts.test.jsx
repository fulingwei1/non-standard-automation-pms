import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import WarrantySparePartsWorkbench from "./index";
import { warrantySparePartsApi } from "../../services/api/warrantySpareParts";

vi.mock("../../services/api/warrantySpareParts", () => ({
  warrantySparePartsApi: {
    dashboard: vi.fn(),
    listWarranties: vi.fn(),
    listQuotes: vi.fn(),
    listReminders: vi.fn(),
    syncProjectWarranties: vi.fn(),
    createQuote: vi.fn(),
    sendQuote: vi.fn(),
    confirmQuote: vi.fn(),
    fulfillQuote: vi.fn(),
    recordPayment: vi.fn(),
    createWearPart: vi.fn(),
    generateReminders: vi.fn(),
    followReminder: vi.fn(),
  },
}));

describe("WarrantySparePartsWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    warrantySparePartsApi.dashboard.mockResolvedValue({
      data: {
        warranty: { in_warranty: 3, expiring_soon: 1, out_of_warranty: 2 },
        finance: {
          free_warranty_expense: 1200,
          after_sales_expense: 400,
          paid_after_sales_revenue: 5000,
          paid_after_sales_cost: 2000,
          net_gross_profit: 3000,
          accounting_note: "period expense only",
        },
        top_faults: [{ problem_type: "MECHANICAL", count: 5 }],
      },
    });
    warrantySparePartsApi.listWarranties.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            machine_id: 11,
            project_id: 22,
            warranty_start: "2026-01-01",
            warranty_end: "2026-12-31",
            status: "EXPIRING_SOON",
            days_to_expiry: 20,
          },
        ],
      },
    });
    warrantySparePartsApi.listQuotes.mockResolvedValue({
      data: {
        items: [
          {
            id: 9,
            quote_no: "ASQ202606010001",
            status: "DRAFT",
            payment_status: "UNPAID",
            total_sale_amount: 4100,
            total_cost_amount: 2340,
            gross_margin_pct: 42.93,
            lines: [],
          },
        ],
      },
    });
    warrantySparePartsApi.listReminders.mockResolvedValue({
      data: { items: [] },
    });
  });

  it("renders KPI cards and warranty desk title", async () => {
    render(<WarrantySparePartsWorkbench />);
    expect(
      await screen.findByText("Warranty & Spare Parts Profit Desk")
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("3")).toBeInTheDocument();
    });
    expect(screen.getByText("1")).toBeInTheDocument();
  });
});
