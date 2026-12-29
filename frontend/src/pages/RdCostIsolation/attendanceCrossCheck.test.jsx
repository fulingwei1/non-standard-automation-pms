import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import AttendanceCrossCheckPanel from "./AttendanceCrossCheckPanel";
import { rdCostIsolationApi } from "../../services/api/rdCostIsolation";

vi.mock("../../services/api/rdCostIsolation", () => ({
  rdCostIsolationApi: {
    getAttendanceMonthlyKpi: vi.fn(),
    getAttendanceConsistencyReport: vi.fn(),
    listAttendanceExceptions: vi.fn(),
    importAttendanceCsv: vi.fn(),
    exportAttendanceConsistencyCsv: vi.fn(),
    approveAttendanceException: vi.fn(),
  },
}));

describe("AttendanceCrossCheckPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    rdCostIsolationApi.getAttendanceMonthlyKpi.mockResolvedValue({
      data: {
        year: 2026,
        month: 12,
        checked_count: 10,
        pass_count: 8,
        pass_rate: 80,
        anomaly_count: 2,
        pending_exception_count: 1,
        exception_approval_rate: 50,
      },
    });
    rdCostIsolationApi.getAttendanceConsistencyReport.mockResolvedValue({
      data: {
        year: 2026,
        month: 12,
        anomaly_count: 1,
        rows: [
          {
            user_id: 1,
            employee_name: "Alice",
            attendance_date: "2026-12-01",
            attendance_status: "LEAVE",
            attendance_hours: 0,
            rd_hours: 4,
            diff_hours: 4,
            anomaly_reasons: ["全天请假/缺卡仍填报研发工时"],
            has_approved_exception: false,
          },
        ],
      },
    });
    rdCostIsolationApi.listAttendanceExceptions.mockResolvedValue({
      data: [
        {
          id: 9,
          user_id: 1,
          attendance_date: "2026-12-01",
          reason: "驻场忘打卡",
          status: "PENDING",
          exception_type: "ON_SITE",
        },
      ],
    });
  });

  it("renders KPI and anomaly table", async () => {
    render(<AttendanceCrossCheckPanel onError={vi.fn()} />);
    await waitFor(() => {
      expect(screen.getByText("月度核验通过率")).toBeInTheDocument();
    });
    expect(screen.getByText("80.0%")).toBeInTheDocument();
    expect(screen.getByText("Alice")).toBeInTheDocument();
    expect(screen.getByText(/全天请假/)).toBeInTheDocument();
    expect(screen.getByText("审批放行")).toBeInTheDocument();
  });

  it("exports IPO csv", async () => {
    rdCostIsolationApi.exportAttendanceConsistencyCsv.mockResolvedValue({
      data: "user_id\n1\n",
    });
    const createObjectURL = vi.fn(() => "blob:mock");
    const revokeObjectURL = vi.fn();
    global.URL.createObjectURL = createObjectURL;
    global.URL.revokeObjectURL = revokeObjectURL;

    render(<AttendanceCrossCheckPanel onError={vi.fn()} />);
    await waitFor(() => screen.getByText("导出 IPO 核对表"));
    fireEvent.click(screen.getByText("导出 IPO 核对表"));
    await waitFor(() => {
      expect(rdCostIsolationApi.exportAttendanceConsistencyCsv).toHaveBeenCalled();
    });
  });
});
