import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, fireEvent, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import Lifecycle from "./index";
import { lifecycle as api } from "../../services/presaleLifecycle";

// 使用真实 MemoryRouter 验证查询参数导航，覆盖通用测试环境的固定空参数。
vi.unmock("react-router-dom");
vi.mock("../../services/presaleLifecycle", () => ({
  lifecycle: Object.fromEntries(
    [
      "tickets",
      "flow",
      "open",
      "matches",
      "feedback",
      "inbox",
      "opportunities",
      "capabilities",
      "intake",
      "preview",
      "act",
      "download",
    ].map((name) => [name, vi.fn()]),
  ),
}));

const ticket = { id: 42, number: "PS42", title: "装配站", opportunity_id: 100 };
const perms = {
  owner: true,
  member: true,
  intake: true,
  matches: true,
  plan: true,
  opportunities: true,
  submit_quote: true,
  project_visible: true,
  feedback: true,
  pack: true,
  export_cost: true,
  export_proposal: true,
  backfill: true,
  purchase: true,
  tickets: true,
  library: true,
  cost: true,
  price: true,
  contract: true,
  sign: true,
  knowledge: true,
};
const summary = {
  pricing: {
    ticket_no: "PS42",
    items: [],
    cost_total: "4000",
    subtotal: "5333.31",
    total: "6026.64",
    tier: "standard",
    tax_pct: "13",
    gross_margin: "25",
    profit: "1333.31",
    tax: "693.33",
  },
  margin_policy: { minimum: "20", warning: "25", level: "normal" },
  excluded: {},
  lead_days: 60,
  estimated_hours: "8",
  overview: "技术初稿",
};
const plan = {
  modules: [],
  risks: ["确认夹具寿命", "确认交期"],
  hour_basis: "项目实际",
  scale: 1,
  overview: "技术初步方案和选型",
  materials: [
    {
      name: "定位夹具",
      group: "工装",
      number: "BOM-001",
      version: "2.0",
      code: "C42",
      unit: "套",
      quantity: "2",
      source: "purchase",
      category: "材料",
      bom_item_id: 77,
      purchase: { id: 123, price: "1200", reference: "P0001" },
      source_id: 123,
    },
  ],
  labor: [
    {
      name: "装配工时",
      unit: "小时",
      category: "人工",
      quantity: "8",
      source: "standard",
      source_id: 3,
      standard: { id: 3, price: "100", reference: "STD3" },
    },
  ],
};
const setup = (status, data = {}, permissions = {}, props = {}) => {
  api.flow.mockResolvedValue({
    status,
    data,
    ticket,
    revision: 7,
    refs: {},
    events: [],
    permissions: { ...perms, ...permissions },
    ...props,
  });
  render(
    <MemoryRouter initialEntries={["/presales/lifecycle?ticket_id=42"]}>
      <Lifecycle />
    </MemoryRouter>,
  );
};
const button = (name) => screen.getByRole("button", { name });
const click = (name) => fireEvent.click(button(name));
const input = (name, value) =>
  fireEvent.change(screen.getByLabelText(name), { target: { value } });
const check = (name) => fireEvent.click(screen.getByRole("checkbox", { name }));

describe("售前到交付", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    api.capabilities.mockResolvedValue({
      permissions: perms,
      formats: [".png", ".txt", ".pdf", ".dxf"],
      max_file: 100,
      max_total: 200,
      max_files: 3,
      ocr: true,
      ai_available: false,
    });
    api.tickets.mockResolvedValue({ items: [], total: 0 });
    api.opportunities.mockResolvedValue({ items: [], total: 0 });
    api.act.mockResolvedValue({});
    api.intake.mockResolvedValue({});
  });

  it("没有商机时只登记询盘标识，不代建客户", async () => {
    api.open.mockResolvedValue({ id: 42 });
    api.flow.mockResolvedValue({
      ticket,
      status: "NEW",
      data: {},
      events: [],
      refs: {},
      permissions: perms,
      revision: 0,
    });
    render(
      <MemoryRouter initialEntries={["/presales/lifecycle"]}>
        <Lifecycle />
      </MemoryRouter>,
    );
    await screen.findByText("新询盘");
    click("新询盘");
    click("先登记询盘");
    expect(screen.queryByText(/当前账号可以登记询盘/)).toBeNull();
    input("售前工单标题", "功能测试站");
    expect(button("创建或打开工单")).toBeDisabled();
    input("询盘客户标识", "客户代号 A");
    click("创建或打开工单");
    await screen.findByText("收集客户资料");
    expect(api.open).toHaveBeenCalledWith({
      customer_name: "客户代号 A",
      title: "功能测试站",
    });
  });

  it("资料分类、大小与模型不可用时的降级提示", async () => {
    setup("NEW");
    const box = await screen.findByRole("checkbox", { name: /本机模型未就绪/ });
    expect(box).not.toBeChecked();
    const upload = screen.getByLabelText("上传询盘资料");
    fireEvent.change(upload, {
      target: { files: [new File(["a"], "spec.docm")] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent("不支持");
    fireEvent.change(upload, {
      target: { files: [new File(["A".repeat(101)], "bad.txt")] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent("非空");
    fireEvent.change(upload, {
      target: {
        files: [
          new File(["a"], "drawing.dxf"),
          new File(["b"], "现场.png"),
          new File(["c"], "spec.pdf"),
        ],
      },
    });
    click("提取技术需求");
    await waitFor(() => expect(api.intake).toHaveBeenCalled());
    const [id, cmd] = api.intake.mock.calls[0];
    expect(id).toEqual(42);
    expect(cmd.use_local_ai).toBe(false);
    expect(cmd.revision).toBe(7);
    expect(cmd.sources.map((s) => s.kind)).toEqual([
      "drawing",
      "photo",
      "agreement",
    ]);
  });

  it("冲突不自动定值，核对客户依据后才可确认", async () => {
    setup("ANALYZED", {
      sources: [{ id: 1, name: "图纸" }],
      analysis: {
        fields: [
          {
            key: "cycle",
            label: "节拍或产能",
            value: "",
            required: true,
            state: "conflict",
            candidates: [
              {
                source: 0,
                evidence: "CT: 45s",
                value: "45秒",
                method: "OCR",
                location: "第1页",
              },
            ],
          },
        ],
        questions: [{ key: "cycle", question: "请确认35秒或45秒" }],
        warnings: [],
        observations: [],
      },
    });
    await screen.findByText("采用 45秒");
    expect(button(/还有 1 项/)).toBeDisabled();
    click("采用 45秒");
    expect(button("确认需求并检索项目")).toBeDisabled();
    input("客户确认依据与冲突处理说明", "技术附件确认");
    click("确认需求并检索项目");
    await waitFor(() =>
      expect(api.act).toHaveBeenCalledWith(
        42,
        expect.objectContaining({
          action: "confirm",
          answers: { cycle: "45秒" },
          revision: 7,
          backfill: false,
        }),
      ),
    );
  });

  it("不接受未通过终验的模块，网络重试沿用同一请求号", async () => {
    api.matches.mockResolvedValue([
      {
        id: 1,
        name: "FCT",
        code: "PP",
        matched: ["FCT"],
        modules: [
          { id: 88, name: "不合格模组", recommended: false, examples: [] },
        ],
      },
    ]);
    api.act.mockRejectedValueOnce({
      response: { data: { detail: "网络异常" } },
    });
    setup("CONFIRMED");
    expect(
      await screen.findByRole("checkbox", { name: /不合格模组/ }),
    ).toBeDisabled();
    click("不复用，生成待选型方案");
    await screen.findByText("网络异常");
    click("不复用，生成待选型方案");
    await waitFor(() => expect(api.act).toHaveBeenCalledTimes(2));
    const [first, second] = api.act.mock.calls;
    expect(first[1].key).toEqual(second[1].key);
    expect(first[1].module_ids).toEqual([]);
  });

  it("复用历史 BOM 的原行和采购行，修改后重新试算", async () => {
    api.preview.mockResolvedValue(summary);
    setup("PLANNED", { plan });
    await screen.findByText(/BOM-001/);
    input("目标毛利率 %", "25");
    input("税率 %", "13");
    input("交期（天）", "60");
    click("按原单试算");
    await screen.findByText("保存方案与核价");
    const items = api.preview.mock.calls[0][1].items;
    expect(items[0]).toMatchObject({
      kind: "material",
      bom_item_id: 77,
      source: "purchase",
      source_id: 123,
      origin: 0,
    });
    expect(items[1]).toMatchObject({
      kind: "labor",
      origin: 1,
      source: "standard",
      source_id: 3,
    });
    expect(button("保存方案与核价")).toBeDisabled();
    check(/我已核对方案/);
    expect(button("保存方案与核价")).toBeEnabled();
    input("目标毛利率 %", "28");
    expect(screen.queryByText("保存方案与核价")).toBeNull();
  });

  it("编制人不能自审，有权导出当前已保存版本", async () => {
    api.download.mockResolvedValue(undefined);
    setup("REVIEW", { plan, estimate: summary }, { review: true });
    await screen.findByText(/编制人不能自审/);
    expect(screen.queryByText("通过工程评审")).toBeNull();
    click("下载内部核价 Excel");
    await waitFor(() =>
      expect(api.download).toHaveBeenCalledWith(
        42,
        "exports/cost?revision=7",
        "PS42-R7-内部核价.xlsx",
      ),
    );
  });

  it("工程师须逐项填写风险处置", async () => {
    setup(
      "REVIEW",
      { plan, estimate: summary },
      { review: true, owner: false },
    );
    await screen.findByText("通过工程评审");
    input("评审意见", "已核对实物");
    check(/已核对技术/);
    input("风险处置 1", "试制复测");
    expect(button("通过工程评审")).toBeDisabled();
    input("风险处置 2", "核对交期");
    click("通过工程评审");
    await waitFor(() =>
      expect(api.act).toHaveBeenCalledWith(
        42,
        expect.objectContaining({
          action: "engineering",
          dispositions: ["试制复测", "核对交期"],
          verified: true,
        }),
      ),
    );
  });

  it("未完成终验不能回填，重新取得证据后才可提交", async () => {
    const feedback = {
      project_code: "PJ7",
      orders: [],
      issues: [],
      breakdown: {},
      problems: ["尚无终验"],
      basis: "b".repeat(64),
    };
    api.feedback
      .mockResolvedValueOnce(feedback)
      .mockResolvedValue({ ...feedback, problems: [] });
    setup("HANDED_OVER", {
      handover: { project_id: 7, project_code: "PJ7", name: "项目" },
    });
    await screen.findByText("尚无终验");
    expect(screen.queryByText("确认回填项目知识库")).toBeNull();
    click("刷新原单");
    await screen.findByText("确认回填项目知识库");
    input("补充工程经验", "换型接口要复测");
    check(/已核对实际成本/);
    click("确认回填项目知识库");
    await waitFor(() =>
      expect(api.act).toHaveBeenCalledWith(
        42,
        expect.objectContaining({ action: "feedback", basis: feedback.basis }),
      ),
    );
  });

  it("按角色展示审批摘要，不返回物料成本和底稿下载入口", async () => {
    const brief = {
      number: "Q42",
      version: "V1",
      total: "6026.64",
      lead_days: 60,
      gross_margin: "25.00",
      margin_policy: summary.margin_policy,
    };
    const approval = {
      kind: "QUOTE",
      number: "AP1",
      status: "PENDING",
      steps: [{ id: 5, node: "销售总监审核", mine: true, status: "PENDING" }],
    };
    api.inbox.mockResolvedValue({ items: [], total: 0 });
    setup(
      "QUOTE_REVIEW",
      { approval_brief: brief },
      { member: false, owner: false, cost: false, approve_quote: true },
      { approval },
    );
    await screen.findByText("报价审批摘要");
    expect(screen.getByText("25.00%")).toBeInTheDocument();
    expect(screen.queryByText("未税成本")).toBeNull();
    expect(screen.queryByText("下载内部核价 Excel")).toBeNull();
    input("审批意见", "核对完成");
    expect(button("批准当前节点")).toBeDisabled();
    check(/我已核对报价版本/);
    click("批准当前节点");
    await waitFor(() =>
      expect(api.act).toHaveBeenCalledWith(
        42,
        expect.objectContaining({
          action: "decision",
          decision: "approve",
          task_id: 5,
        }),
      ),
    );
  });

  it("只沿用勾选的已存附件，原始询盘按文本提交", async () => {
    setup("ANALYZED", {
      inquiry: "客户最新回复",
      sources: [
        { id: 5, kind: "inquiry", name: "客户询盘", size: 12 },
        { id: 6, kind: "drawing", name: "工站图纸.png", size: 56 },
        { id: 7, kind: "agreement", name: "协议.pdf", size: 67 },
      ],
      analysis: { fields: [], questions: [], observations: [], warnings: [] },
    });
    fireEvent.click(await screen.findByText("补交资料并重新分析"));
    await screen.findByRole("checkbox", { name: /本机模型未就绪/ });
    check(/技术协议 协议/);
    click("提取技术需求");
    await waitFor(() =>
      expect(api.intake).toHaveBeenCalledWith(
        42,
        expect.objectContaining({
          keep_source_ids: [6],
          inquiry: "客户最新回复",
          sources: [],
        }),
      ),
    );
  });

  it("技术审核角色可见物料工时但看不到采购价", async () => {
    setup(
      "REVIEW",
      {
        technical: {
          overview: "测试",
          estimated_hours: "8",
          lead_days: 60,
          parts: [
            { name: "夹具", description: "双工位", quantity: "2", unit: "套" },
          ],
          omitted: [],
          risks: ["核对精度"],
          hour_basis: "已审批",
        },
      },
      { owner: false, review: true, cost: false, price: false },
    );
    expect(await screen.findByText("物料、工时与服务")).toBeInTheDocument();
    expect(screen.getByText(/夹具 双工位/)).toBeInTheDocument();
    expect(screen.queryByText("未税成本")).toBeNull();
    expect(screen.queryByText("下载内部核价 Excel")).toBeNull();
    expect(button("通过工程评审")).toBeDisabled();
  });

  it("没有复盘权限时不读明细，不展示下载或刷新", async () => {
    setup(
      "HANDED_OVER",
      { handover: { project_code: "P7", name: "试制七号", project_id: 7 } },
      { feedback: false, pack: false, cost: false, knowledge: false },
    );
    await screen.findByText(/复盘明细仅对/);
    expect(api.feedback).not.toHaveBeenCalled();
    expect(screen.queryByText("刷新原单")).toBeNull();
    expect(screen.queryByText("下载项目交接包")).toBeNull();
    expect(screen.queryByRole("alert")).toBeNull();
  });
  it("可下载交接包但没有完整复盘读取权限时分开显示", async () => {
    setup(
      "HANDED_OVER",
      { handover: { project_code: "P7", project_id: 7 } },
      { feedback: false, pack: true },
    );
    await screen.findByText("下载项目交接包");
    expect(api.feedback).not.toHaveBeenCalled();
    expect(screen.queryByText("确认回填项目知识库")).toBeNull();
  });
  it("无项目匹配权限时不调用接口，仍可查看确认信息", async () => {
    setup(
      "CONFIRMED",
      { confirmed: { product: "产品A" } },
      {
        matches: false,
        plan: false,
        cost: false,
        price: false,
        link_opportunity: true,
      },
      { ticket: { ...ticket, opportunity_id: null } },
    );
    await screen.findByText("技术需求已确认");
    expect(api.matches).not.toHaveBeenCalled();
    expect(screen.queryByText(/生成待选型方案/)).toBeNull();
    expect(button("选择并关联商机")).toBeEnabled();
    expect(screen.queryByText(/可先生成|完成核价后/)).toBeNull();
  });
  it("仅可查询历史项目时不引导核价或关联商机", async () => {
    api.matches.mockResolvedValue([]);
    setup(
      "CONFIRMED",
      {},
      {
        owner: false,
        intake: false,
        plan: false,
        price: false,
        cost: false,
        link_opportunity: false,
      },
      { ticket: { ...ticket, opportunity_id: null } },
    );
    await screen.findByText("未找到可见相似项目。");
    expect(api.matches).toHaveBeenCalled();
    expect(screen.queryByText(/生成待选型|在本页关联/)).toBeNull();
    expect(screen.queryByText("选择并关联商机")).toBeNull();
  });
  it("销售失去核价权限后不能提交评审或生成报价", async () => {
    setup(
      "COSTED",
      { plan, estimate: summary },
      { price: false, submit_quote: false },
    );
    await screen.findByText("逐项风险评估");
    expect(screen.queryByText("提交工程评审")).toBeNull();
    expect(screen.queryByText("返回核价")).toBeNull();
  });
  it("不能删除最后一项物料或人工", async () => {
    setup("PLANNED", { plan });
    await screen.findByText(/BOM-001/);
    expect(button("移除成本项 1")).toBeDisabled();
    expect(button("移除成本项 2")).toBeDisabled();
    click("加物料");
    expect(button("移除成本项 1")).toBeEnabled();
    expect(button("移除成本项 2")).toBeDisabled();
  });
  it("动态上传限制以服务端为准", async () => {
    setup("NEW");
    await screen.findByText(/最多 3 份，每份 100 B，合计 200 B/);
    const upload = screen.getByLabelText("上传询盘资料");
    fireEvent.change(upload, {
      target: { files: [new File(["A".repeat(101)], "超限.txt")] },
    });
    expect(screen.getByRole("alert")).toHaveTextContent("100 B");
  });
  it("待定词和空值一样保留追问，不能确认", async () => {
    setup(
      "ANALYZED",
      {
        analysis: {
          fields: [
            {
              key: "site",
              label: "现场约束",
              value: "",
              required: true,
              candidates: [],
            },
          ],
          questions: [{ key: "site", question: "请补充场地" }],
          observations: [],
          warnings: [],
        },
      },
      {},
      { unknown_values: ["待定", "暂无", "tbd"] },
    );
    await screen.findByText("核对工程需求");
    input("客户确认依据与冲突处理说明", "确认记录");
    for (const val of ["待 定", "暂无", " ＴＢＤ "]) {
      input("现场约束", val);
      expect(button(/还有 1 项/)).toBeDisabled();
      expect(screen.getByText(/请补充场地/)).toBeInTheDocument();
    }
    input("现场约束", "场地3m");
    expect(button("确认需求并检索项目")).toBeEnabled();
  });
  it("提取需求前提示缺少后续方案权限，保留登记入口", async () => {
    setup("NEW", {}, { plan: false, matches: false });
    expect(await screen.findByText(/当前账号可以登记询盘/)).toBeInTheDocument();
    expect(screen.getByLabelText("上传询盘资料")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
    expect(api.matches).not.toHaveBeenCalled();
  });

  it("能发起询盘但无商机读取权限时不访问商机列表", async () => {
    api.capabilities.mockResolvedValue({
      permissions: {
        tickets: true,
        intake: true,
        plan: false,
        opportunities: false,
        review: false,
        inbox: false,
        library: false,
      },
    });
    render(
      <MemoryRouter initialEntries={["/presales/lifecycle"]}>
        <Lifecycle />
      </MemoryRouter>,
    );
    fireEvent.click(await screen.findByRole("button", { name: "新询盘" }));
    expect(screen.getByText(/当前账号可以登记询盘/)).toBeInTheDocument();
    expect(screen.getByLabelText("询盘客户标识")).toBeInTheDocument();
    expect(api.opportunities).not.toHaveBeenCalled();
    expect(screen.queryByText("待工程评审")).toBeNull();
    expect(screen.queryByText("我的审批")).toBeNull();
  });
});
