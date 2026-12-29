import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import PeriodClosingPage from "./index";
import { periodClosingApi } from "../../services/api/periodClosing";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/periodClosing", () => ({
  periodClosingApi: {
    getPeriod: vi.fn(),
    createPeriod: vi.fn(),
    getChecklist: vi.fn(),
    previewVouchers: vi.fn(),
    listAuditLogs: vi.fn(),
    runChecklist: vi.fn(),
    close: vi.fn(),
    reopen: vi.fn(),
    generateVouchers: vi.fn(),
    exportVouchers: vi.fn(),
    exportAuditWorkbook: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

describe("PeriodClosingPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: (code) =>
        [
          "period_closing:read",
          "period_closing:close",
          "period_closing:reopen",
        ].includes(code),
      isLoading: false,
    });
    periodClosingApi.getPeriod.mockResolvedValue({
      data: {
        id: 1,
        period: "2026-12",
        status: "OPEN",
        start_date: "2026-12-01",
        end_date: "2026-12-31",
        revision: 0,
      },
    });
    periodClosingApi.getChecklist.mockResolvedValue({
      data: {
        period: "2026-12",
        period_id: 1,
        blocker_count: 0,
        warning_count: 0,
        can_close: true,
        items: [
          {
            id: 1,
            category: "TIMESHEET",
            title: "未审批工时",
            severity: "INFO",
            status: "PASSED",
            count: 0,
            detail: "ok",
          },
        ],
      },
    });
    periodClosingApi.previewVouchers.mockResolvedValue({
      data: {
        period: "2026-12",
        period_id: 1,
        balanced: true,
        total_debit: 0,
        total_credit: 0,
        vouchers: [],
      },
    });
    periodClosingApi.listAuditLogs.mockResolvedValue({ data: { items: [], total: 0 } });
  });

  it("renders workspace and runs checklist", async () => {
    periodClosingApi.runChecklist.mockResolvedValue({
      data: {
        period: "2026-12",
        period_id: 1,
        blocker_count: 0,
        warning_count: 0,
        can_close: true,
        items: [],
      },
    });
    render(<PeriodClosingPage />);
    expect(await screen.findByText("月度财务关账")).toBeInTheDocument();
    fireEvent.click(screen.getByText("运行截止性自检"));
    await waitFor(() => {
      expect(periodClosingApi.runChecklist).toHaveBeenCalled();
    });
  });
});
