import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, fireEvent, screen, waitFor } from "@testing-library/react";
import { projectLibrary as api } from "../../services/projectLibrary";
import PresaleProjectLibrary from "./index";

vi.mock("../../services/projectLibrary", () => ({
  projectLibrary: {
    capabilities: vi.fn(),
    suggestion: vi.fn(),
    unlinked: vi.fn(),
    link: vi.fn(),
    projects: vi.fn(),
    details: vi.fn(),
    preview: vi.fn(),
    save: vi.fn(),
    prices: vi.fn(),
    tickets: vi.fn(),
    drafts: vi.fn(),
    promote: vi.fn(),
  },
}));
const project = { id: 14, name: "FCT 终检站", code: "P14", stage: "S9" };
const purchase = {
  id: 17,
  price: "1200.0000",
  reference: "PO-2026",
  date: "2026-01-01",
};
const line = {
  id: 5,
  number: "BOM-F",
  version: "2",
  name: "治具",
  code: "FX1",
  unit: "套",
  quantity: "2",
  purchase,
};
const detail = {
  project,
  documents: [],
  cases: [],
  purchases: [purchase],
  solutions: [],
  issues: [],
  bom: [line],
  hours: "8",
};
const calc = {
  id: 1,
  number: "COST-A",
  ticket_no: "T001",
  opportunity_id: 9,
  total: "3390",
  subtotal: "3000",
  tax: "390",
  profit: "600",
  gross_margin: "20",
  cost_total: "2400",
  items: [],
  tier: "standard",
  status: "draft",
};
function click(name) {
  fireEvent.click(screen.getByRole("button", { name }));
}
function fill(name, value) {
  fireEvent.change(screen.getByLabelText(name), { target: { value } });
}
async function open() {
  render(<PresaleProjectLibrary />);
  await screen.findByText(/带入核价清单/);
  click(/带入核价清单/);
  await screen.findByText(/T001 ·/);
  fill("目标售前工单", "12");
  fill("目标毛利率 %", "20");
  fill("税率 %", "13");
}
describe("历史项目与核价", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.capabilities.mockResolvedValue({
      archive: true,
      cost: true,
      price: true,
      purchase: true,
      bom: true,
      link: true,
    });
    api.projects.mockResolvedValue({ items: [project], total: 1 });
    api.details.mockResolvedValue(detail);
    api.tickets.mockResolvedValue({
      items: [{ id: 12, number: "T001", title: "工站扩容", opportunity_id: 9 }],
      total: 1,
    });
    api.drafts.mockResolvedValue({ items: [calc], total: 1 });
    api.preview.mockResolvedValue(calc);
    api.save.mockResolvedValue(calc);
  });
  it("绑定原始采购行并在修改用量时清除旧计算", async () => {
    await open();
    expect(screen.getByLabelText("未税单位成本")).toBeDisabled();
    click("计算报价");
    expect(await screen.findByText("¥3,390.00")).toBeInTheDocument();
    expect(api.preview).toHaveBeenCalledWith(
      expect.objectContaining({
        ticket_id: 12,
        items: [
          expect.objectContaining({
            source: "purchase",
            source_id: 17,
            bom_item_id: 5,
          }),
        ],
      }),
    );
    expect(screen.getByText("保存核价草稿")).toBeDisabled();
    fill("数量", "3");
    expect(screen.queryByText("保存核价草稿")).toBeNull();
  });
  it("缺价时阻断，工程估算必须有理由", async () => {
    api.details.mockResolvedValueOnce({
      ...detail,
      bom: [{ ...line, purchase: null }],
    });
    await open();
    expect(screen.getByText("计算报价")).toBeDisabled();
    fill("未税单位成本", "980");
    expect(screen.getByText("计算报价")).toBeDisabled();
    fill("工程估算依据", "评审单 A37");
    expect(screen.getByText("计算报价")).toBeEnabled();
    expect(api.save).not.toHaveBeenCalled();
  });
  it("核对后保存，未经确认不转商机", async () => {
    await open();
    click("计算报价");
    fireEvent.click(await screen.findByRole("checkbox", { name: /已核对/ }));
    click("保存核价草稿");
    await waitFor(() => expect(api.save).toHaveBeenCalledTimes(1));
    await screen.findByText(/已保存 COST-A/);
    expect(api.promote).not.toHaveBeenCalled();
    expect(api.save.mock.calls[0][0].confirmed).toBe(true);
  });
  it("API 拒绝时保留清单并告知用户", async () => {
    api.preview.mockRejectedValueOnce({
      response: { data: { detail: "采购价格已变动" } },
    });
    await open();
    click("计算报价");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "采购价格已变动",
    );
    expect(screen.getByLabelText("数量")).toHaveValue(2);
    expect(api.save).not.toHaveBeenCalled();
  });
  it("项目检索按条件重新从第一页查询", async () => {
    render(<PresaleProjectLibrary />);
    await screen.findByLabelText("检索项目");
    fill("检索项目", "扫描模块");
    click("搜索项目");
    await waitFor(() =>
      expect(api.projects).toHaveBeenLastCalledWith(
        expect.objectContaining({ page: 1, keyword: "扫描模块" }),
      ),
    );
  });

  it("AI 参考项只带入名称数量，不能把建议售价当成本", async () => {
    window.history.replaceState(
      {},
      "",
      "/presales/project-library?ticket_id=12&suggestion=1",
    );
    try {
      api.suggestion.mockResolvedValue({
        presale_ticket_id: 12,
        quotation_number: "QT-1",
        quotation_type: "basic",
        items: [
          { name: "测试工装", quantity: 2, unit: "套", unit_price: 88888 },
        ],
      });
      render(<PresaleProjectLibrary />);
      fireEvent.click(await screen.findByText("带入待核价项"));
      expect(screen.getByLabelText("未税单位成本")).toHaveValue(null);
      expect(screen.getByLabelText("名称")).toHaveValue("测试工装");
      expect(screen.getByText("计算报价")).toBeDisabled();
    } finally {
      window.history.replaceState({}, "", "/");
    }
  });
  it("取消确认不修改来源项目", async () => {
    api.details.mockResolvedValueOnce({ ...detail, can_link: true });
    api.unlinked.mockResolvedValue({
      total: 1,
      items: [{ id: 31, name: "历史方案" }],
    });
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    try {
      render(<PresaleProjectLibrary />);
      fireEvent.click(await screen.findByText("关联已有案例"));
      fireEvent.click(await screen.findByText("关联到此项目"));
      expect(confirm).toHaveBeenCalledOnce();
      expect(api.link).not.toHaveBeenCalled();
    } finally {
      confirm.mockRestore();
    }
  });

  it("四位用量不截断，超过四位不试算", async () => {
    await open();
    expect(screen.getByLabelText("数量")).toHaveAttribute("step", "0.0001");
    fill("数量", "0.00001");
    expect(buttonDisabled()).toBe(true);
    fill("数量", "1.2345");
    click("计算报价");
    await waitFor(() => expect(api.preview).toHaveBeenCalled());
    expect(api.preview.mock.calls[0][0].items[0].quantity).toBe("1.2345");
    function buttonDisabled() {
      return screen.getByText("计算报价").disabled;
    }
  });
  it("只有成本查看权限时提供只读查询，不请求档案或核价单", async () => {
    api.capabilities.mockResolvedValue({
      cost: true,
      price: false,
      purchase: false,
      archive: false,
    });
    api.prices.mockResolvedValue({
      items: [
        {
          id: 123,
          name: "标价记录",
          unit: "套",
          price: "10.0000",
          reference: "STD1",
          date: "2026-01-01",
        },
      ],
      total: 1,
    });
    render(<PresaleProjectLibrary />);
    await screen.findByText("标价记录");
    expect(api.projects).not.toHaveBeenCalled();
    expect(api.tickets).not.toHaveBeenCalled();
    expect(api.prices).toHaveBeenCalledWith(
      expect.objectContaining({ source: "standard" }),
    );
    expect(screen.queryByText("历史采购")).toBeNull();
    expect(screen.queryByText("核价记录")).toBeNull();
  });
  it("可查看档案但不能核价时不显示带入操作", async () => {
    api.capabilities.mockResolvedValue({
      cost: false,
      price: false,
      purchase: false,
      archive: true,
      bom: true,
    });
    render(<PresaleProjectLibrary />);
    await screen.findByText("未开放成本查看");
    expect(screen.queryByRole("button", { name: /带入/ })).toBeNull();
    expect(screen.getByLabelText("检索项目")).toHaveAttribute(
      "maxLength",
      "120",
    );
    click("AOI");
    await waitFor(() =>
      expect(api.projects).toHaveBeenLastCalledWith(
        expect.objectContaining({ equipment: "AOI" }),
      ),
    );
    click("ATE");
    await waitFor(() =>
      expect(api.projects).toHaveBeenLastCalledWith(
        expect.objectContaining({ equipment: "ATE" }),
      ),
    );
  });
  it.each([
    [
      [
        {
          loc: ["body", "items", 1, "quantity"],
          type: "decimal_max_places",
          ctx: { decimal_places: 4 },
        },
      ],
      /第 2 行的数量.*4 位小数/,
    ],
    [
      [
        {
          loc: ["query", "keyword"],
          type: "string_too_long",
          ctx: { max_length: 100 },
        },
      ],
      /检索词.*100 个字符/,
    ],
    [
      [{ loc: ["body", "request_id"], type: "uuid_parsing" }],
      /核价请求编号.*UUID/,
    ],
    [[{ field: "body", message: "第 3 行的规格过长" }], /第 3 行的规格过长/],
  ])("展示实际的字段错误 %j", async (detail, pattern) => {
    api.preview.mockRejectedValueOnce({ response: { data: { detail } } });
    await open();
    click("计算报价");
    expect(await screen.findByRole("alert")).toHaveTextContent(pattern);
  });
});
