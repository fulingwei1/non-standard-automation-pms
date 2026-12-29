import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import OutsourcingClosedLoopWorkbench from "../index";
import { usePermission } from "../../../hooks/usePermission";
import { outsourcingClosedLoopApi } from "../../../services/api/procurement";

vi.mock("../../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../../services/api", () => ({
  outsourcingApi: {
    orders: { list: vi.fn().mockResolvedValue({ data: { items: [] } }) },
    vendors: { list: vi.fn().mockResolvedValue({ data: { items: [] } }) },
  },
  projectApi: {
    list: vi.fn().mockResolvedValue({ data: { items: [] } }),
  },
}));

vi.mock("../../../services/api/procurement", () => ({
  outsourcingClosedLoopApi: {
    issues: {
      list: vi.fn(),
      wipLedger: vi.fn(),
      create: vi.fn(),
      confirm: vi.fn(),
    },
    qcInbounds: {
      list: vi.fn(),
      create: vi.fn(),
      confirm: vi.fn(),
    },
    reconciliations: {
      list: vi.fn(),
      generate: vi.fn(),
      confirm: vi.fn(),
      exportCsv: vi.fn(),
    },
  },
}));

const listResponse = (items) => ({
  data: { items, total: items.length, page: 1, page_size: 100 },
});

function grantAll() {
  usePermission.mockReturnValue({
    hasPermission: () => true,
    isLoading: false,
  });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <OutsourcingClosedLoopWorkbench />
    </MemoryRouter>,
  );
}

describe("外协闭环管理工作台", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    grantAll();
    outsourcingClosedLoopApi.issues.list.mockResolvedValue(
      listResponse([
        {
          id: 1,
          issue_no: "FL-001",
          order_no: "WX-001",
          project_id: 9,
          project_name: "测试项目",
          vendor_id: 3,
          vendor_name: "外协商A",
          process_type: "MACHINING",
          status: "DRAFT",
        },
      ]),
    );
    outsourcingClosedLoopApi.issues.wipLedger.mockResolvedValue(
      listResponse([
        {
          issue_item_id: 11,
          issue_id: 1,
          issue_no: "FL-001",
          project_id: 9,
          project_code: "PJ250708001",
          project_name: "测试项目",
          vendor_id: 3,
          vendor_name: "外协商A",
          drawing_no: "DWG-1",
          part_no: "PN-1",
          quantity: 10,
          returned_qty: 4,
          consumed_qty: 0,
          balance_qty: 6,
        },
      ]),
    );
    outsourcingClosedLoopApi.qcInbounds.list.mockResolvedValue(
      listResponse([
        {
          id: 21,
          inbound_no: "QC-001",
          qualified_qty: 8,
          defective_qty: 1,
          rework_qty: 1,
          scrap_qty: 0,
          scrap_deduction: 20,
          expected_return_date: "2026-12-20",
          overdue_days: 3,
          status: "DRAFT",
        },
      ]),
    );
    outsourcingClosedLoopApi.reconciliations.list.mockResolvedValue(
      listResponse([
        {
          id: 31,
          statement_no: "DZ-001",
          vendor_id: 3,
          vendor_name: "外协商A",
          project_id: 9,
          project_name: "测试项目",
          period_start: "2026-12-01",
          period_end: "2026-12-31",
          status: "DRAFT",
        },
      ]),
    );
    outsourcingClosedLoopApi.reconciliations.exportCsv.mockResolvedValue({
      data: new Blob(["a,b"], { type: "text/csv" }),
    });
  });

  it("无 outsourcing:read 时提示无权限且不请求列表", () => {
    usePermission.mockReturnValue({
      hasPermission: (code) => code !== "outsourcing:read",
      isLoading: false,
    });
    renderPage();
    expect(screen.getByRole("alert")).toHaveTextContent("outsourcing:read");
    expect(outsourcingClosedLoopApi.issues.list).not.toHaveBeenCalled();
  });

  it("渲染四个业务 Tab", async () => {
    renderPage();
    expect(screen.getByRole("tab", { name: "外协单/发料" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "在制发料" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "质检入库" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "对账单" })).toBeInTheDocument();
    await screen.findByText("FL-001");
  });

  it("对账单 Tab 展示 CSV 导出按钮", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: "对账单" }));
    await screen.findByText("DZ-001");
    expect(screen.getByRole("button", { name: "CSV 导出" })).toBeInTheDocument();
  });

  it("在制台账展示项目归属字段", async () => {
    renderPage();
    fireEvent.click(screen.getByRole("tab", { name: "在制发料" }));
    await waitFor(() => {
      expect(screen.getByText(/PJ250708001|测试项目|#9/)).toBeInTheDocument();
    });
    expect(screen.getByText("FL-001")).toBeInTheDocument();
  });
});
