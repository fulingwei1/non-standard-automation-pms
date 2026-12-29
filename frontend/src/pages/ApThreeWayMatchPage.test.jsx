import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import ApThreeWayMatchPage from "./ApThreeWayMatchPage";
import { apThreeWayMatchApi } from "../services/api/apThreeWayMatch";

vi.mock("../services/api/apThreeWayMatch", () => ({
  apThreeWayMatchApi: {
    getDashboard: vi.fn(),
    listMatches: vi.fn(),
    listExceptions: vi.fn(),
    listPayables: vi.fn(),
    getAging: vi.fn(),
    decideException: vi.fn(),
    postPayable: vi.fn(),
    exportAudit: vi.fn(),
  },
}));

describe("ApThreeWayMatchPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apThreeWayMatchApi.getDashboard.mockResolvedValue({
      data: {
        pending_match_invoices: 2,
        blocked_exceptions: 1,
        month_payable_total: 10000,
        overdue_payable_total: 500,
      },
    });
    apThreeWayMatchApi.listMatches.mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            match_no: "ATM001",
            status: "MISMATCH_BLOCKED",
            invoice_amount: 1200,
            qty_variance: 1,
            amount_variance_pct: 2,
          },
        ],
      },
    });
    apThreeWayMatchApi.listExceptions.mockResolvedValue({
      data: {
        items: [
          {
            id: 7,
            exception_type: "MISMATCH_OVERRIDE",
            reason: "运费差异",
            status: "PENDING",
          },
        ],
      },
    });
    apThreeWayMatchApi.listPayables.mockResolvedValue({
      data: {
        items: [
          {
            id: 3,
            ledger_no: "APL001",
            original_amount: 1000,
            open_amount: 400,
            due_date: "2026-12-31",
            aging_bucket: "0-30",
            is_exception: false,
            status: "PARTIAL",
          },
        ],
      },
    });
    apThreeWayMatchApi.getAging.mockResolvedValue({
      data: {
        buckets: [{ bucket: "0-30", count: 1, amount: 400 }],
      },
    });
  });

  it("renders summary cards and match table", async () => {
    render(<ApThreeWayMatchPage />);
    await waitFor(() => {
      expect(screen.getByText("采购三单匹配")).toBeInTheDocument();
    });
    expect(screen.getByText("待匹配发票")).toBeInTheDocument();
    expect(screen.getByText("ATM001")).toBeInTheDocument();
    expect(screen.getByText("差异阻断")).toBeInTheDocument();
    expect(screen.getAllByText("2").length).toBeGreaterThan(0);
  });

  it("approves exception from queue", async () => {
    apThreeWayMatchApi.decideException.mockResolvedValue({ data: { id: 7 } });
    render(<ApThreeWayMatchPage />);
    await waitFor(() => screen.getByText("ATM001"));
    fireEvent.click(screen.getByRole("tab", { name: "差异特批队列" }));
    await waitFor(() => screen.getByText("运费差异"));
    fireEvent.click(screen.getByRole("button", { name: "通过" }));
    await waitFor(() => {
      expect(apThreeWayMatchApi.decideException).toHaveBeenCalledWith(7, {
        approve: true,
        approval_note: "财务特批放行",
      });
    });
  });
});
