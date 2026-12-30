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
        total_count: 11,
        checked_count: 10,
        pending_count: 1,
        approved_exception_count: 0,
        coverage_rate: 90.91,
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
            verification_status: "ANOMALY",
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


  it("shows missing attendance as pending without a synthetic pass rate", async () => {
    rdCostIsolationApi.getAttendanceMonthlyKpi.mockResolvedValue({data: {
      total_count: 1, checked_count: 0, pass_count: 0, pass_rate: null,
      coverage_rate: 0, anomaly_count: 0, pending_count: 1, approved_exception_count: 0,
    }});
    rdCostIsolationApi.getAttendanceConsistencyReport.mockResolvedValue({data: {rows: [{
      user_id: 7, attendance_date: "2026-12-10", attendance_hours: null,
      rd_hours: 6, diff_hours: null, verification_status: "PENDING",
      verification_note: "缺少考勤记录，待核验", anomaly_reasons: [],
    }]}});
    render(<AttendanceCrossCheckPanel onError={vi.fn()} />);
    await waitFor(() => expect(screen.getByText("缺少考勤记录，待核验")).toBeInTheDocument());
    expect(screen.getByText("未取得")).toBeInTheDocument();
    expect(screen.getByText("普通通过 0/已取得考勤 0")).toBeInTheDocument();
    expect(screen.getByText("已取得考勤 0/研发人日 1")).toBeInTheDocument();
    expect(screen.queryByText("100.0%")).not.toBeInTheDocument();
  });

  it("shows no data rather than 100% for an empty month", async () => {
    rdCostIsolationApi.getAttendanceMonthlyKpi.mockResolvedValue({data: {
      total_count: 0, checked_count: 0, pass_count: 0, pass_rate: null,
      coverage_rate: null, anomaly_count: 0, pending_count: 0, approved_exception_count: 0,
    }});
    rdCostIsolationApi.getAttendanceConsistencyReport.mockResolvedValue({data: {rows: []}});
    render(<AttendanceCrossCheckPanel onError={vi.fn()} />);
    await waitFor(() => expect(screen.getByText("本月无研发工时数据")).toBeInTheDocument());
    expect(screen.getAllByText("无数据")).toHaveLength(2);
    expect(screen.queryByText("100.0%")).not.toBeInTheDocument();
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
