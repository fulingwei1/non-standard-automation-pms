import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ErpConnectorWorkbench from "./index";
import { erpConnectorApi as api } from "../../services/api/erpConnector";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/erpConnector", () => ({
  erpConnectorApi: Object.fromEntries(
    [
      "getMeta", "getTemplate", "getDashboard", "listConnectors", "createConnector",
      "updateConnector", "deleteConnector", "testConnector", "listMappings",
      "unmappedSummary", "importExistingMappings", "upsertMapping", "updateMapping",
      "deleteMapping", "syncImport", "listBatches", "listBatchRecords",
      "listBatchErrors", "exportBatchErrors", "rerunBatch", "publishEvidence",
      "listRdComplianceAlerts",
    ].map((name) => [name, vi.fn()])
  ),
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));
vi.mock("../../components/layout", () => ({ PageHeader: ({ title }) => <h1>{title}</h1> }));

const ok = (data) => Promise.resolve({ formatted: data });
const page = (items, extra = {}) => ok({ items, total: items.length, pages: 1, ...extra });

const CONNECTOR = {
  id: 7, connector_code: "KD01", connector_name: "总部金蝶", connector_type: "KINGDEE_CLOUD",
  connection_mode: "ONLINE", app_secret: "********", app_secret_configured: true, enabled: true,
};
const BATCH = {
  id: 3, batch_no: "ERPB001", connector_type: "GENERIC_CSV", document_type: "VOUCHER",
  source_mode: "MANUAL_IMPORT", status: "PARTIAL", total_count: 2, cleaned_count: 1,
  error_count: 1, duplicate_count: 0, pending_error_count: 1, pass_rate_pct: 50,
};
const MAPPING = {
  id: 5, mapping_type: "ACCOUNT_SUBJECT", erp_code: "1002", pms_code: "bank",
  is_active: true, remark: "旧备注",
};

const grant = (...actions) =>
  usePermission.mockReturnValue({
    hasPermission: (code) => actions.some((a) => code === `finance:erp_connector:${a}`),
    isLoading: false,
  });
const click = (name) => fireEvent.click(screen.getByRole("button", { name }));
const change = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const openTab = (name) => fireEvent.click(screen.getByRole("tab", { name }));

beforeEach(() => {
  vi.clearAllMocks();
  grant("read", "write", "sync");
  api.getMeta.mockImplementation(() => ok({}));
  api.getDashboard.mockImplementation(() =>
    ok({ connector_count: 4, batch_count_30d: 9, pass_rate_pct: 80, pending_error_count: 6 })
  );
  api.listConnectors.mockImplementation(() => ok({ items: [CONNECTOR] }));
  api.getTemplate.mockImplementation(() => ok({ csv: "document_no\nV1" }));
  api.syncImport.mockImplementation(() => ok(BATCH));
  api.listRdComplianceAlerts.mockImplementation(() => ok({ items: [], total: 0 }));
  api.listBatches.mockImplementation(() => page([BATCH], { total: 45, pages: 3 }));
  api.listBatchErrors.mockImplementation(() =>
    page([{ id: 1, row_no: 2, document_no: "V2", error_code: "INVALID_AMOUNT", error_message: "金额为 0" }])
  );
  api.listBatchRecords.mockImplementation(() =>
    page([{ id: 1, document_no: "V1", account_code: "1002", pms_account_code: "bank", amount: "10.00" }])
  );
  api.exportBatchErrors.mockImplementation(() => Promise.resolve({ data: new Blob(["_row_no\n2"]) }));
  api.rerunBatch.mockImplementation(() => ok({ ...BATCH, id: 4 }));
  api.listMappings.mockImplementation((params) =>
    params.unmapped_only
      ? page([{ mapping_type: "PROJECT", erp_code: "PJ1", occurrences: 2, blocking: true, suggested_pms_code: "PJ1" }])
      : page([MAPPING])
  );
  api.unmappedSummary.mockImplementation(() =>
    ok({ total_unmapped: 1, blocking_count: 1, by_type: { PROJECT: 1 } })
  );
  for (const name of ["createConnector", "updateConnector", "upsertMapping", "updateMapping", "deleteMapping"]) {
    api[name].mockImplementation(() => ok({}));
  }
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

describe("ErpConnectorWorkbench", () => {
  it("展示指标并拦截无权限用户", async () => {
    const { unmount } = render(<ErpConnectorWorkbench />);
    expect(await screen.findByText("80%")).toBeInTheDocument();
    expect(await screen.findByText("********")).toBeInTheDocument();
    expect(screen.getByText("FEISHU_RDM")).toBeInTheDocument();
    unmount();
    grant();
    render(<ErpConnectorWorkbench />);
    expect(screen.getByText(/没有访问/)).toBeInTheDocument();
  });

  it("飞书 RDM 卡片支持模板下载与示例同步", async () => {
    render(<ErpConnectorWorkbench />);
    expect(await screen.findByText("FEISHU_RDM")).toBeInTheDocument();
    click("示例数据一键模拟同步");
    await waitFor(() => expect(api.syncImport.mock.calls.length).toBeGreaterThanOrEqual(4));
    expect(api.syncImport).toHaveBeenCalledWith(
      expect.objectContaining({
        connector_type: "FEISHU_RDM",
        use_builtin_template: true,
        document_type: "RD_PROJECT",
      })
    );
    await waitFor(() => expect(api.listRdComplianceAlerts).toHaveBeenCalled());
    const templateBtns = screen.getAllByRole("button", { name: "模板" });
    expect(templateBtns.length).toBeGreaterThanOrEqual(4);
    fireEvent.click(templateBtns[0]);
    await waitFor(() =>
      expect(api.getTemplate).toHaveBeenCalledWith(
        expect.objectContaining({ connector_type: "FEISHU_RDM" })
      )
    );
  });

  it("只读用户看不到写操作", async () => {
    grant("read");
    render(<ErpConnectorWorkbench />);
    await screen.findByText("KD01");
    expect(screen.queryByText("运行清洗流水线")).not.toBeInTheDocument();
    expect(screen.queryByText("保存连接器")).not.toBeInTheDocument();
  });

  it("粘贴数据导入后跳转到批次明细", async () => {
    render(<ErpConnectorWorkbench />);
    expect(screen.getByRole("button", { name: "运行清洗流水线" })).toBeDisabled();
    change("模板类型", "YONYOU_U9");
    change("声明会计期间", "2026-01");
    change("导入数据", "DocNo\nU1");
    click("运行清洗流水线");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenCalledWith(
        expect.objectContaining({
          connector_type: "YONYOU_U9", accounting_period: "2026-01",
          payload_text: "DocNo\nU1", source_mode: "MANUAL_IMPORT",
        })
      )
    );
    fireEvent.click(await screen.findByText("查看批次明细"));
    expect(await screen.findByText("金额为 0")).toBeInTheDocument();
  });

  it("支持文件上传、模板样例与在线拉取", async () => {
    render(<ErpConnectorWorkbench />);
    click("填入模板样例");
    await waitFor(() => expect(screen.getByLabelText("导入数据")).toHaveValue("document_no\nV1"));
    click("运行清洗流水线");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenLastCalledWith(expect.objectContaining({ use_builtin_template: true }))
    );
    const file = new File(["a,b"], "data.csv", { type: "text/csv" });
    fireEvent.change(screen.getByLabelText("导入数据文件"), { target: { files: [file] } });
    await screen.findByText(/data.csv/);
    click("运行清洗流水线");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenLastCalledWith(expect.objectContaining({ file_base64: btoa("a,b") }))
    );
    await screen.findByText("KD01");
    change("数据来源", "7");
    click("在线拉取并清洗");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenLastCalledWith(
        expect.objectContaining({ connector_id: 7, connector_type: "KINGDEE_CLOUD", source_mode: "ONLINE_PULL" })
      )
    );
  });

  it("新建和编辑连接器时不回填密钥", async () => {
    render(<ErpConnectorWorkbench />);
    await screen.findByText("KD01");
    change("连接器编码", "NC01");
    change("连接器名称", "NC");
    change("连接模式", "ONLINE");
    change("API 地址", "https://nc.example.com");
    change("AppSecret", "s3cret");
    click("保存连接器");
    await waitFor(() =>
      expect(api.createConnector).toHaveBeenCalledWith(expect.objectContaining({ app_secret: "s3cret" }))
    );
    click("编辑");
    expect(screen.getByLabelText("AppSecret")).toHaveValue("");
    click("保存连接器");
    await waitFor(() =>
      expect(api.updateConnector).toHaveBeenCalledWith(7, expect.objectContaining({ app_secret: "" }))
    );
  });

  it("批次台账支持翻页、导出与修正重跑", async () => {
    render(<ErpConnectorWorkbench />);
    openTab("同步清洗批次");
    await screen.findByText("ERPB001");
    click("下一页");
    await waitFor(() => expect(api.listBatches).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2 })));
    click("展开");
    await screen.findByText("金额为 0");
    click("清洗结果（1）");
    expect(await screen.findByText("1002 → bank")).toBeInTheDocument();
    click("导出脏数据 CSV");
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalled());
    click("整改重跑");
    click("载入待整改数据");
    await waitFor(() => expect(screen.getByLabelText("修正后的数据")).toHaveValue("_row_no\n2"));
    click("重跑批次");
    await waitFor(() =>
      expect(api.rerunBatch).toHaveBeenCalledWith(3, expect.objectContaining({ payload_text: "_row_no\n2" }))
    );
  });

  it("映射支持编辑、删除和未映射项配置", async () => {
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<ErpConnectorWorkbench />);
    openTab("科目与主数据映射");
    await screen.findByText("旧备注");
    click("编辑");
    change("备注", "新备注");
    fireEvent.click(screen.getByRole("checkbox"));
    click("保存映射");
    await waitFor(() =>
      expect(api.updateMapping).toHaveBeenCalledWith(5, expect.objectContaining({ remark: "新备注", is_active: false }))
    );
    fireEvent.click(await screen.findByRole("button", { name: "删除" }));
    await waitFor(() => expect(api.deleteMapping).toHaveBeenCalledWith(5));

    click("一键汇总未映射项");
    fireEvent.click(await screen.findByRole("button", { name: "项目映射 1" }));
    fireEvent.click(await screen.findByRole("button", { name: "配置映射" }));
    expect(api.listMappings).toHaveBeenLastCalledWith(
      expect.objectContaining({ unmapped_only: true, mapping_type: "PROJECT" })
    );
    click("保存映射");
    await waitFor(() =>
      expect(api.upsertMapping).toHaveBeenCalledWith(
        expect.objectContaining({ mapping_type: "PROJECT", erp_code: "PJ1", pms_code: "PJ1" })
      )
    );
  });
});
