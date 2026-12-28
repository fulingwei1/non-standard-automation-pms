import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useState } from "react";
import { LineModelEditor, ModelResult, initialModel } from "./LineModel";
import { Line } from "./CostFields";
import { makeRow, lossFields, lossOK } from "./costRows";
import PresaleProjectLibrary from "./index";
import { projectLibrary } from "../../services/projectLibrary";
vi.mock("../../services/projectLibrary", () => ({
  projectLibrary: {
    capabilities: vi.fn(),
    projects: vi.fn(),
    details: vi.fn(),
  },
}));

function Demo({ history = false }) {
  const [value, change] = useState(null);
  return (
    <>
      <LineModelEditor value={value} change={change} history={history} />
      <output>{JSON.stringify(value)}</output>
    </>
  );
}
const button = (name) => fireEvent.click(screen.getByRole("button", { name }));
const field = (name, value) =>
  fireEvent.change(screen.getByLabelText(name), { target: { value } });
const read = () => JSON.parse(document.querySelector("output").textContent);
describe("非标线体测算", () => {
  it("单列正常损耗，净用量不变，切换类别不会带入旧费率", () => {
    function LossEditor() {
      const [row, set] = useState(makeRow());
      return (
        <>
          <Line row={row} edit={(data) => set({ ...row, ...data })} index={0} />
          <output>
            {JSON.stringify({
              qty: row.quantity,
              valid: lossOK(row),
              ...lossFields(row),
            })}
          </output>
        </>
      );
    }
    render(<LossEditor />);
    field("成本类别", "材料");
    field("数量", "10000");
    field("正常损耗率 %", "1.501");
    expect(read().valid).toBe(false);
    field("正常损耗率 %", "1.5");
    expect(read().valid).toBe(false);
    field("损耗依据", "线束试切单 A1");
    expect(read()).toEqual({
      qty: "10000",
      valid: true,
      loss_rate: "0.0150",
      loss_reason: "线束试切单 A1",
    });
    field("成本类别", "人工");
    expect(read()).toEqual({ qty: "10000", valid: true });
    expect(screen.queryByLabelText("正常损耗率 %")).toBeNull();
  });
  it("校准未授权时只用工程估计，增量可清空", () => {
    render(<Demo />);
    button("启用线体模型");
    expect(read()).toMatchObject({ scope_checked: false, use_history: false });
    expect(screen.queryByText(/参考本公司已复核/)).not.toBeInTheDocument();
    field("工艺族", "视觉检测线");
    field("工位数", "8");
    button("增加阶段投入");
    field("投入人数", "5");
    field("总日历天数", "23");
    expect(read().phases[0]).toMatchObject({
      stage: "FAT",
      people: 5,
      calendar_days: 23,
    });
    field("风险来源", "SITE");
    button("增加风险事件");
    field("发生概率 %", "30");
    expect(read().events[0]).toMatchObject({
      cause: "SITE",
      probability: "30",
      stress: true,
    });
    button("关闭模型并清除参数");
    expect(read()).toBeNull();
  });
  it("选择客户限价后修改事件或资金会清除范围确认", () => {
    render(<Demo history />);
    button("启用线体模型");
    field("本次采用报价", "CAP");
    field("客户限价（元，选填）", "5650000");
    field("限价口径", "taxed");
    fireEvent.click(screen.getByRole("checkbox", { name: /已核对上方/ }));
    expect(read()).toMatchObject({
      scope_checked: true,
      customer_price: "5650000",
      quote_mode: "CAP",
      price_includes_tax: true,
    });
    button("新增垫资区间");
    expect(read().scope_checked).toBe(false);
    field("占款天数", "45");
    expect(read().funding[0].days).toBe(45);
    expect(initialModel(false).events).toEqual([]);
  });
  it("无采购、图纸权限也能查看经授权的项目资料", async () => {
    projectLibrary.capabilities.mockResolvedValue({
      archive: true,
      cost: true,
      price: false,
      purchase: false,
    });
    const project = {
      id: 27,
      code: "P27",
      name: "模拟功能测试站",
      stage: "S9",
    };
    projectLibrary.projects.mockResolvedValue({ items: [project], total: 1 });
    projectLibrary.details.mockResolvedValue({
      project,
      bom: [],
      solutions: [],
      cases: [],
      documents: null,
      purchases: null,
      issues: null,
      can_sample: true,
    });
    render(<PresaleProjectLibrary />);
    expect(await screen.findByText("变更复盘与报价样本")).toBeInTheDocument();
    expect(screen.getAllByText("当前账号不可查看")).toHaveLength(3);
    expect(screen.queryByLabelText("检查完工项目样本")).toBeNull();
  });
  it("有复盘权限时可逐页核对缺项，不需查单打开所有完工项目", async () => {
    projectLibrary.capabilities.mockResolvedValue({
      archive: true,
      cost: true,
      line_history: true,
    });
    const project = { id: 29, code: "A29", name: "合成焊接线", stage: "S8" };
    projectLibrary.projects.mockImplementation(async (params) => ({
      items: [
        params.check_samples
          ? {
              ...project,
              readiness: {
                status: "补原单",
                problems: ["未取得最新终验通过记录", "没有实际成本"],
              },
            }
          : project,
      ],
      total: 1,
    }));
    projectLibrary.details.mockResolvedValue({
      project,
      bom: [],
      issues: [],
      solutions: [],
      cases: [],
      documents: null,
      purchases: null,
    });
    render(<PresaleProjectLibrary />);
    fireEvent.click(await screen.findByLabelText("检查完工项目样本"));
    expect(
      await screen.findByText(/补原单 · 未取得最新终验通过记录 等 2 项/),
    ).toBeInTheDocument();
    expect(projectLibrary.projects).toHaveBeenLastCalledWith(
      expect.objectContaining({ check_samples: true, page: 1, page_size: 10 }),
    );
  });
  it("区分预计毛利和超过目标毛利允许的成本", () => {
    const data = {
      version: "LINE-1.0",
      strategy: "EXPECTED",
      offer: { contribution: "993280" },
      quote_mode: "CAP",
      base: "3750000",
      residual: "0",
      reserve: "102720",
      target_price: "5136960",
      customer_net: "5000000",
      historical_p80: null,
      matched: 0,
      history: [],
      notes: ["校准暂不可用"],
      risks: [],
      events: [],
      phases: [],
      sales_pct: "2",
      phase_hours: 0,
      scenarios: [
        {
          name: "预计交付",
          gross: 1147280,
          cost: 3852720,
          margin: "22.95",
          contribution: 993280,
          allowance: -102720,
          meets: false,
          target_price: 5136960,
        },
      ],
    };
    render(<ModelResult model={data} />);
    expect(screen.getByText("22.95%")).toHaveClass("pl-warn");
    expect(screen.getByText("¥-102,720.00")).toBeInTheDocument();
    expect(screen.getByText("校准暂不可用")).toBeInTheDocument();
  });
});
