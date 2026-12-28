import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import RdTaxLedgerPage from "../RdTaxLedgerPage";

vi.mock("../../services/api", () => ({
  rdTaxLedgerApi: {
    getDashboard: vi.fn().mockResolvedValue({
      data: {
        project_total: 2,
        project_in_progress: 1,
        project_closed: 1,
        mix_warning_count: 1,
        full_time_count: 1,
        ip_total: 3,
        ip_granted: 1,
        expense_year_total: 10000,
      },
    }),
    listProjects: vi.fn().mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            initiation_no: "RDTAX001",
            project_name: "核心控制算法",
            budget_amount: 50000,
            planned_start_date: "2026-01-01",
            planned_end_date: "2026-12-31",
            status: "IN_PROGRESS",
          },
        ],
      },
    }),
    listPersonnelHours: vi.fn().mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            employee_name: "Wang",
            year: 2026,
            month: 0,
            rd_hours: 800,
            total_hours: 1600,
            rd_ratio: 50,
            is_full_time: true,
            mix_warning: false,
          },
        ],
      },
    }),
    listIpAssets: vi.fn().mockResolvedValue({
      data: {
        items: [
          {
            id: 1,
            ip_type: "INVENTION",
            title: "视觉定位方法",
            grant_no: "ZL2026",
            legal_status: "GRANTED",
            core_tech_revenue: 200000,
          },
        ],
      },
    }),
    previewLedger: vi.fn().mockResolvedValue({
      data: {
        fiscal_year: 2026,
        other_cap_ratio: 10,
        grand_total_amount: 10000,
        grand_total_deductible: 10000,
        projects: [],
      },
    }),
    exportLedger: vi.fn(),
  },
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <div>{title}</div>,
}));

vi.mock("../../components/ui", () => ({
  Button: ({ children, ...props }) => <button {...props}>{children}</button>,
  Card: ({ children }) => <div>{children}</div>,
  CardContent: ({ children }) => <div>{children}</div>,
  Input: (props) => <input {...props} />,
  Badge: ({ children }) => <span>{children}</span>,
}));

describe("RdTaxLedgerPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("渲染工作台标题与核心板块", async () => {
    render(<RdTaxLedgerPage />);
    expect(screen.getByText("研发税务辅助账")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("研发立项与结题看板")).toBeInTheDocument();
      expect(screen.getByText("研发人员工时占比与混同预警")).toBeInTheDocument();
      expect(screen.getByText("专利 / 软著映射台账")).toBeInTheDocument();
      expect(screen.getByText(/加计扣除辅助账预览/)).toBeInTheDocument();
      expect(screen.getByText("RDTAX001")).toBeInTheDocument();
      expect(screen.getByText("视觉定位方法")).toBeInTheDocument();
    });
  });
});
