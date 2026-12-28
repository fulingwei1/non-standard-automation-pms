import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { settlementSummary, settlementCsv } from "./margin";
import ProjectSettlement from "../ProjectSettlement.jsx";
import { settlementApi } from "../../services/api/projects";
vi.mock("../../services/api/projects", () => ({
  settlementApi: { list: vi.fn() },
}));
const ledger = [
  {
    id: 1,
    settlementNo: "SET-1",
    projectName: "装配线",
    contractAmount: 1130,
    amountWithoutTax: 1000,
    receivedAmount: 130,
    receivableAmount: 1000,
    totalCost: 800,
    grossProfit: 200,
    grossMargin: 20,
    status: "DRAFT",
  },
  {
    id: 2,
    settlementNo: "SET-2",
    projectName: "检测线",
    contractAmount: 3390,
    amountWithoutTax: 3000,
    receivedAmount: 100,
    receivableAmount: 3290,
    totalCost: 2700,
    grossProfit: 300,
    grossMargin: 10,
    status: "DRAFT",
  },
  {
    id: 3,
    settlementNo: "SET-3",
    projectName: "待复核项目",
    contractAmount: 0,
    totalCost: 150,
    grossProfit: null,
    grossMargin: null,
    marginNote: "未税合同额待核对",
    status: "PENDING",
  },
].map((r) => ({
  materialCost: r.totalCost,
  laborCost: 0,
  expenseCost: 0,
  otherCost: 0,
  outsourcingCost: 0,
  receivedAmount: 0,
  receivableAmount: 0,
  ...r,
}));
describe("结算毛利", () => {
  it("新旧项目混合时按可核实的未税金额加权", () => {
    expect(settlementSummary(ledger)).toMatchObject({
      total: 3,
      pending: 1,
      checked: 2,
      totalContractAmount: 4520,
      totalProfit: 500,
      averageMargin: 12.5,
      totalCost: 3650,
      totalReceived: 230,
    });
    expect(settlementSummary(ledger.slice(2))).toMatchObject({
      totalProfit: null,
      averageMargin: null,
    });
  });
  it("缺失金额导出为空，文字不能形成公式，负毛利仍是数值", () => {
    const csv = settlementCsv([
      { ...ledger[2], projectName: ' =SUM(1,2)"', grossProfit: -50 },
    ]);
    expect(csv).toContain('"\u0027 =SUM(1,2)"""');
    expect(csv).toContain('"-50","","未税合同额待核对"');
  });
  it("金额未核实的结算单不显示虚假利润，点击可查看原因", async () => {
    settlementApi.list.mockResolvedValueOnce({ data: ledger });
    render(<ProjectSettlement />);
    fireEvent.click(await screen.findByText("待复核项目"));
    expect(screen.getByText(/加权毛利率 12.50%/)).toBeInTheDocument();
    expect(
      within(await screen.findByRole("dialog")).getByText(/未税合同额待核对/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/NaN|Infinity/)).toBeNull();
  });
});
