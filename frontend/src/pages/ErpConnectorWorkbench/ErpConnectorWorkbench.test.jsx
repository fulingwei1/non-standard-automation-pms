import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import ErpConnectorWorkbench from "./index";
import { erpConnectorApi } from "../../services/api/erpConnector";
import { usePermission } from "../../hooks/usePermission";

vi.mock("../../services/api/erpConnector", () => ({
  erpConnectorApi: {
    getMeta: vi.fn(),
    getDashboard: vi.fn(),
    listConnectors: vi.fn(),
    createConnector: vi.fn(),
    updateConnector: vi.fn(),
    deleteConnector: vi.fn(),
    testConnector: vi.fn(),
    listMappings: vi.fn(),
    unmappedSummary: vi.fn(),
    upsertMapping: vi.fn(),
    deleteMapping: vi.fn(),
    syncImport: vi.fn(),
    listBatches: vi.fn(),
    getBatch: vi.fn(),
    listBatchErrors: vi.fn(),
    exportBatchErrors: vi.fn(),
    rerunBatch: vi.fn(),
  },
}));

vi.mock("../../hooks/usePermission", () => ({
  usePermission: vi.fn(),
}));

vi.mock("../../components/layout", () => ({
  PageHeader: ({ title }) => <h1>{title}</h1>,
}));

vi.mock("../../components/ui", () => ({
  Badge: ({ children }) => <span>{children}</span>,
  Button: ({ children, onClick, ...rest }) => (
    <button type="button" onClick={onClick} {...rest}>
      {children}
    </button>
  ),
  Card: ({ children }) => <div>{children}</div>,
  CardContent: ({ children }) => <div>{children}</div>,
  CardHeader: ({ children }) => <div>{children}</div>,
  CardTitle: ({ children }) => <div>{children}</div>,
  Input: (props) => <input {...props} />,
  Tabs: ({ children }) => <div>{children}</div>,
  TabsContent: ({ children, value }) => <div data-testid={`tab-${value}`}>{children}</div>,
  TabsList: ({ children }) => <div>{children}</div>,
  TabsTrigger: ({ children }) => <button type="button">{children}</button>,
  toast: { success: vi.fn(), error: vi.fn() },
}));

describe("ErpConnectorWorkbench", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    usePermission.mockReturnValue({
      hasPermission: (code) =>
        [
          "finance:erp_connector:read",
          "finance:erp_connector:write",
          "finance:erp_connector:sync",
        ].includes(code),
      isLoading: false,
    });
    erpConnectorApi.getDashboard.mockResolvedValue({
      data: {
        data: {
          connector_count: 2,
          batch_count_30d: 3,
          pass_rate_pct: 80,
          pending_error_count: 1,
        },
      },
    });
    erpConnectorApi.getMeta.mockResolvedValue({
      data: {
        data: {
          connector_types: { GENERIC_CSV: "通用" },
          document_types: { VOUCHER: "凭证" },
          mapping_types: { ACCOUNT_SUBJECT: "科目" },
        },
      },
    });
    erpConnectorApi.listConnectors.mockResolvedValue({
      data: {
        data: {
          items: [
            {
              id: 1,
              connector_code: "KD01",
              connector_name: "金蝶",
              connector_type: "KINGDEE_CLOUD",
              connection_mode: "OFFLINE",
              app_secret: "****",
              app_secret_configured: true,
            },
          ],
        },
      },
    });
    erpConnectorApi.listBatches.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
    erpConnectorApi.listMappings.mockResolvedValue({
      data: { data: { items: [], total: 0 } },
    });
    erpConnectorApi.unmappedSummary.mockResolvedValue({
      data: { data: { total_unmapped: 0, by_type: {} } },
    });
  });

  it("renders dashboard metrics and connector tab", async () => {
    render(<ErpConnectorWorkbench />);
    expect(await screen.findByText("ERP 数据接口与清洗")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("已配置 ERP 连接器")).toBeInTheDocument();
    });
    expect(screen.getByText("2")).toBeInTheDocument();
    expect(screen.getByText("KD01")).toBeInTheDocument();
    expect(screen.getByText("连接器与导入")).toBeInTheDocument();
    expect(screen.getByText("同步清洗批次")).toBeInTheDocument();
    expect(screen.getByText("科目与主数据映射")).toBeInTheDocument();
  });
});
