import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Routes } from "react-router-dom";
import ErpConnectorWorkbench from "./index";
import { RDM_PATH } from "./helpers";
import IpoStandaloneRouteGuard from "../../components/layout/IpoStandaloneRouteGuard";
import { getNavGroupsForRole } from "../../components/layout/sidebarUtils";
import { usePermission } from "../../hooks/usePermission";
import { FinanceRoutes } from "../../routes/modules/financeRoutes";
import { erpConnectorApi as api } from "../../services/api/erpConnector";
import { ipoWorkpaperHubApi as hubApi } from "../../services/api/ipoWorkpaperHub";

const IPO_CONFIG = { deploy_mode: "ipo_standalone", default_route: "/finance/ipo-workpaper-hub" };

vi.mock("../../services/api/erpConnector", () => ({
  erpConnectorApi: Object.fromEntries(
    [
      "getMeta", "getTemplate", "getDashboard", "listConnectors", "createConnector",
      "updateConnector", "testConnector", "syncImport", "listBatches", "listBatchRecords",
      "listBatchErrors", "getRdmOverview", "listRdmAlerts", "simulateRdm",
    ].map((name) => [name, vi.fn()])
  ),
}));
vi.mock("../../services/api/ipoWorkpaperHub", () => ({
  ipoWorkpaperHubApi: { getDashboard: vi.fn(), listFindings: vi.fn() },
}));
vi.mock("../../hooks/usePermission", () => ({ usePermission: vi.fn() }));
vi.mock("../../hooks/useDeployMode", () => ({
  useDeployMode: () => ({
    isIpoStandalone: true, loading: false, defaultRoute: "/finance/ipo-workpaper-hub",
  }),
}));
vi.mock("../../lib/permission", () => ({ ModuleProtectedRoute: ({ children }) => children }));
vi.mock("../../components/layout", () => ({ PageHeader: ({ title }) => <h1>{title}</h1> }));

const ok = (data) => Promise.resolve({ formatted: data });
const page = (items) => ok({ items, total: items.length, pages: 1 });

const CONNECTOR = {
  id: 9, connector_code: "RDM01", connector_name: "研发中台", connector_type: "FEISHU_RDM",
  connection_mode: "ONLINE", base_url: "https://rdm.example.com", enabled: true,
};
const BATCH = {
  id: 21, batch_no: "ERPB021", connector_type: "FEISHU_RDM", source_key: "FEISHU_RDM",
  document_type: "RD_MATERIAL_DISPOSITION", source_mode: "WEBHOOK", status: "SUCCESS",
  total_count: 2, cleaned_count: 2, error_count: 0, duplicate_count: 0, pending_error_count: 0,
  pass_rate_pct: 100, error_summary: "RD_REVISED=1; RD_ALERT=1",
};
const ALERT = {
  id: 1, batch_id: 21, alert_code: "RD_PROTOTYPE_UNOFFSET", alert_label: "样机转售未冲减研发费用",
  document_date: "2026-11-10", project_code: "RD-01", amount_impact: "800.00",
  message: "领料单 LL-01 样机转售未冲减", is_active: true, is_sample: false,
};
const OVERVIEW = {
  live: { records: { RD_PROJECT: 12 }, alerts: { RD_PROTOTYPE_UNOFFSET: 1 } },
  sample: { records: { RD_PROJECT: 3 }, alerts: {} },
};

const grant = (...actions) =>
  usePermission.mockReturnValue({
    hasPermission: (code) =>
      code.startsWith("finance:ipo_workpaper:") || actions.some((a) => code === `finance:erp_connector:${a}`),
    isLoading: false,
  });
const click = (name) => fireEvent.click(screen.getByRole("button", { name }));
const change = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const renderTab = () => render(<ErpConnectorWorkbench initialTab="rdm" />);
const renderStandalone = (path) =>
  render(
    <MemoryRouter initialEntries={[path]}>
      <IpoStandaloneRouteGuard>
        <Routes>{FinanceRoutes()}</Routes>
      </IpoStandaloneRouteGuard>
    </MemoryRouter>
  );

beforeEach(() => {
  vi.clearAllMocks();
  grant("read", "write", "sync");
  api.getMeta.mockImplementation(() => ok({}));
  api.getDashboard.mockImplementation(() => ok({}));
  api.listConnectors.mockImplementation(() => ok({ items: [] }));
  api.createConnector.mockImplementation(() => ok(CONNECTOR));
  api.getTemplate.mockImplementation(() => ok({ csv: "项目编码\nRD-01" }));
  api.getRdmOverview.mockImplementation(() => ok(OVERVIEW));
  api.listRdmAlerts.mockImplementation(() => page([ALERT]));
  api.simulateRdm.mockImplementation(() => ok({ batches: [BATCH, BATCH] }));
  api.syncImport.mockImplementation(() => ok(BATCH));
  api.listBatches.mockImplementation(() => page([BATCH]));
  api.listBatchRecords.mockImplementation(() =>
    page([{
      id: 1, document_date: "2026-11-10", project_code: "RD-01", material_code: "M-1", amount: "800.00",
      rd: { pick_order_no: "LL-01", material_name: "伺服电机", disposition_type: "RESALE_OFFSET", offset_amount: "0.00" },
    }])
  );
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
});

describe("飞书 RDM 接入", () => {
  it("从 ERP 工作台进入并下载模板", async () => {
    render(<ErpConnectorWorkbench />);
    change("模板类型", "FEISHU_RDM");
    expect(screen.getByLabelText("单据类型")).toHaveValue("RD_PROJECT");
    fireEvent.click(screen.getByRole("tab", { name: "飞书研发工作台" }));
    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getByText("飞书研发工作台（RDM）")).toBeInTheDocument();
    click("下载研发分项目日工时与考勤核对模板");
    await waitFor(() => expect(URL.createObjectURL).toHaveBeenCalled());
    expect(api.getTemplate).toHaveBeenCalledWith({ connector_type: "FEISHU_RDM", document_type: "RD_TIMESHEET" });
  });

  it("配置 FEISHU_RDM 在线连接器", async () => {
    renderTab();
    await screen.findByText(/未配置连接器/);
    click("配置连接器");
    change("连接模式", "ONLINE");
    change("API 地址", "https://rdm.example.com");
    change("访问令牌", "tok");
    api.listConnectors.mockImplementation(() => ok({ items: [CONNECTOR] }));
    click("保存连接器");
    await waitFor(() =>
      expect(api.createConnector).toHaveBeenCalledWith(expect.objectContaining({
        connector_type: "FEISHU_RDM", connector_code: "RDM01", connection_mode: "ONLINE",
        base_url: "https://rdm.example.com", access_token: "tok",
      }))
    );
    expect(await screen.findByText("RDM01 · 在线拉取")).toBeInTheDocument();
    change("数据来源", "9");
    click("在线拉取并清洗");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenCalledWith(expect.objectContaining({
        connector_id: 9, connector_type: "FEISHU_RDM", document_type: "RD_PROJECT", source_mode: "ONLINE_PULL",
      }))
    );
  });

  it("导入研发数据并查看批次明细与红灯", async () => {
    renderTab();
    change("研发实体", "RD_MATERIAL_DISPOSITION");
    change("导入数据", '[{"pick_order_no":"LL-01"}]');
    click("运行清洗流水线");
    await waitFor(() =>
      expect(api.syncImport).toHaveBeenCalledWith(expect.objectContaining({
        connector_type: "FEISHU_RDM", document_type: "RD_MATERIAL_DISPOSITION",
        payload_text: '[{"pick_order_no":"LL-01"}]',
      }))
    );
    expect(await screen.findByText(/通过 2，拦截 0，重复跳过 0，新增红灯 1/)).toBeInTheDocument();
    await waitFor(() => expect(api.getRdmOverview).toHaveBeenCalledTimes(2));
    expect(api.listBatches).toHaveBeenCalledWith(expect.objectContaining({ connector_type: "FEISHU_RDM" }));
    expect(await screen.findByText(/Webhook 推送$/)).toBeInTheDocument();
    click("展开");
    expect(await screen.findByText("转售冲减")).toBeInTheDocument();
    expect(screen.getByText(/更新已有记录 1 条/)).toBeInTheDocument();
    click("合规红灯（1）");
    await waitFor(() =>
      expect(api.listRdmAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ batch_id: 21, include_resolved: true })
      )
    );
  });

  it("一键模拟同步后切到示例数据", async () => {
    renderTab();
    await screen.findByText("12");
    change("红灯类型", "RD_TIMESHEET_SELF_APPROVE");
    await waitFor(() =>
      expect(api.listRdmAlerts).toHaveBeenLastCalledWith(
        expect.objectContaining({ alert_code: "RD_TIMESHEET_SELF_APPROVE", sample: false })
      )
    );
    click("示例数据一键模拟同步");
    expect(await screen.findByText(/入库 4 条，触发红灯 2 条/)).toBeInTheDocument();
    expect(screen.getByText(/不进入 IPO 底稿/)).toBeInTheDocument();
    await waitFor(() =>
      expect(api.listRdmAlerts).toHaveBeenLastCalledWith(expect.objectContaining({ sample: true }))
    );
  });

  it("只读用户只能查看", async () => {
    grant("read");
    renderTab();
    expect(await screen.findByText(ALERT.message)).toBeInTheDocument();
    for (const name of ["示例数据一键模拟同步", "配置连接器", "运行清洗流水线"]) {
      expect(screen.queryByText(name)).not.toBeInTheDocument();
    }
  });
});

describe("ipo_standalone 轻模式", () => {
  it("菜单入口直达飞书 RDM 接入页", async () => {
    const items = getNavGroupsForRole("finance", false, IPO_CONFIG).flatMap((g) => g.items);
    const entry = items.find((i) => i.name === "飞书 RDM 对接");
    expect(entry.path).toBe(RDM_PATH);
    renderStandalone(entry.path);
    expect(await screen.findByText("飞书研发工作台（RDM）", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "示例数据一键模拟同步" })).toBeEnabled();
  });

  it("总控台展示研发循环指标并可进入接入页", async () => {
    hubApi.getDashboard.mockResolvedValue({
      data: {
        data: {
          cycles: [],
          rdm_summary: {
            project_count: 2, total_hours: 16, material_amount: 800, closure_rate: "75.00",
            expense_amount: 1200, alert_count: 1,
            alerts_by_type: [{ code: ALERT.alert_code, label: ALERT.alert_label, count: 1 }],
            recent_alerts: [ALERT],
          },
        },
      },
    });
    hubApi.listFindings.mockResolvedValue({
      data: { data: { items: [{ id: 5, anomaly_type: ALERT.alert_code, detail: { project_code: "RD-09" } }] } },
    });
    renderStandalone("/finance/ipo-workpaper-hub");
    expect(await screen.findByText("75.00%", {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText(`${ALERT.alert_label} 1`)).toBeInTheDocument();
    expect(screen.getByText("RD-09")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "接入飞书 RDM" }));
    expect(await screen.findByText("飞书研发工作台（RDM）", {}, { timeout: 5000 })).toBeInTheDocument();
  });
});
