import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import PayrollCost from "./index";
import { api } from "../../services/api/client";
import { usePermission } from "../../hooks/usePermission";
vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn(), post: vi.fn() },
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));
const job = {
  version: 1,
  source_ref: "HR核定表",
  snapshot: "a".repeat(64),
  is_latest: true,
  mine: true,
  staff_count: 1,
  source: "FILE",
  status: "DRAFT",
  people: [
    {
      employee_no: "P001",
      start: "2026-11-01",
      end: "2026-11-30",
      pay: 120001,
      allocated: 120001,
      difference: 0,
      normal: 100000,
      employer: 0,
      overtime: 20001,
      weekend: 0,
      holiday: 0,
      hours: 1000,
      mode: "FULL",
      evidence: "工时记录",
    },
  ],
  totals: [
    {
      name: "交付线",
      code: "P:1",
      amount: 100000,
      normal: 100000,
      employer: 0,
      extra: 0,
      hours: 800,
    },
    {
      name: "研发线",
      code: "R:1",
      amount: 20001,
      normal: 0,
      employer: 0,
      extra: 20001,
      hours: 200,
    },
  ],
  lines: [
    {
      id: 11,
      employee_no: "P001",
      date: "2026-11-05",
      kind: "OVERTIME",
      destination: "R:1",
      hours: 200,
      base: 0,
      extra: 20001,
      employer: 0,
      amount: 20001,
      evidence: "传感器验证",
      direct_ref: "OT-002",
    },
  ],
  issues: [],
  entries: [],
};
function setData(
  current,
  permissions = { prepare: true, review: false },
  protectedStart = true,
) {
  api.get.mockImplementation((path) =>
    Promise.resolve({
      data: path.endsWith("/reviewers")
        ? { items: [{ id: 7, name: "财务" }] }
        : path.endsWith("/readiness")
          ? { staff: 1, timesheets: 1, approved: 1, rd: 1 }
          : {
              company: "演示",
              revision: 1,
              current,
              permissions,
              versions: [],
              events: [],
              status: current?.status || "OPEN",
              protected: protectedStart,
              allow_file: true,
            },
    }),
  );
}
describe("人工成本月结", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: () => true,
      hasAnyPermission: () => true,
      isLoading: false,
    });
  });
  it("项目权限不触发工资请求", () => {
    usePermission.mockReturnValue({
      hasPermission: () => false,
      hasAnyPermission: () => true,
      isLoading: false,
    });
    render(<PayrollCost />);
    expect(screen.getByText(/不能查看薪资明细/)).toBeInTheDocument();
    expect(api.get).not.toHaveBeenCalled();
  });
  it("未设持久化密钥不允许导入", async () => {
    setData(null, { prepare: true }, false);
    render(<PayrollCost />);
    await screen.findByText(/不能保存薪资/);
    fireEvent.click(screen.getByRole("checkbox"));
    expect(screen.getByText("生成核对版本")).toBeDisabled();
  });
  it("支持按工号和研发去向核对加班原单，差异阻止送审", async () => {
    setData({ ...job, issues: ["缺少考勤记录"] });
    render(<PayrollCost />);
    await screen.findByText("缺少考勤记录");
    expect(
      screen.queryByRole("button", { name: "提交财务复核" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "研发线" }));
    expect(screen.getByText(/1 条 · 2 小时/)).toBeInTheDocument();
    expect(screen.getByText(/OT-002/)).toBeInTheDocument();
  });
  it("复核人仍需确认版本并写意见", async () => {
    setData(
      { ...job, mine: false, assigned: true, status: "REVIEW" },
      { prepare: false, review: true },
    );
    render(<PayrollCost />);
    const approve = await screen.findByRole("button", {
      name: "复核通过并关账",
    });
    expect(approve).toBeDisabled();
    expect(screen.queryByText("撤回申请")).toBeNull();
    fireEvent.change(screen.getByRole("textbox"), {
      target: { value: "核对通过" },
    });
    fireEvent.click(screen.getByRole("checkbox"));
    expect(approve).not.toBeDisabled();
    fireEvent.click(approve);
    await waitFor(() =>
      expect(api.post).toHaveBeenCalledWith(
        expect.stringContaining("/actions"),
        expect.objectContaining({
          action: "approve",
          revision: 1,
          note: "核对通过",
        }),
        expect.any(Object),
      ),
    );
  });
  it("历史版本不可送审或申请冲销", async () => {
    setData({ ...job, status: "CLOSED", is_latest: false });
    render(<PayrollCost />);
    await screen.findByText("逐人核对");
    expect(screen.queryByText("申请冲销")).toBeNull();
  });
});
