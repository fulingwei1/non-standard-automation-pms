import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import WarrantySparePartsWorkbench from "./index";
import { warrantySparePartsApi } from "../../services/api/warrantySpareParts";
import { outstandingBalance } from "./utils";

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
            status: "CONFIRMED",
            payment_status: "PARTIAL",
            total_sale_amount: 4100,
            paid_amount: 1600,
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
    warrantySparePartsApi.recordPayment.mockResolvedValue({
      data: { id: 9, payment_status: "PAID", paid_amount: 4100 },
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

  it("pays only the outstanding quote balance", async () => {
    render(<WarrantySparePartsWorkbench />);
    await screen.findByText("Warranty & Spare Parts Profit Desk");
    fireEvent.click(await screen.findByRole("tab", { name: "Paid Quotes" }));
    fireEvent.click(await screen.findByRole("button", { name: "Pay" }));
    await waitFor(() => {
      expect(warrantySparePartsApi.recordPayment).toHaveBeenCalledWith(9, {
        amount: 2500,
      });
    });
  });
});

describe("outstandingBalance", () => {
  it("returns remaining sale amount after partial payment", () => {
    expect(
      outstandingBalance({ total_sale_amount: 4100, paid_amount: 1600 })
    ).toBe(2500);
    expect(
      outstandingBalance({ total_sale_amount: 4100, paid_amount: 4100 })
    ).toBe(0);
  });
});
