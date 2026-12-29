import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import ContractSealGuardPage from "./index";
import { contractSealGuardApi } from "../../services/api/contractSealGuard";

vi.mock("../../services/api/contractSealGuard", () => ({
  contractSealGuardApi: {
    workbench: vi.fn(),
    hashVerify: vi.fn(),
    auditExportUrl: vi.fn(() => "/contract-seal-guard/audit-export"),
  },
}));

vi.mock("../../services/api/client", () => ({
  api: { get: vi.fn() },
}));

vi.mock("../../components/layout/PageHeader", () => ({
  PageHeader: ({ title, actions }) => (
    <div>
      <h1>{title}</h1>
      {actions}
    </div>
  ),
}));

describe("ContractSealGuardPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    contractSealGuardApi.workbench.mockResolvedValue({
      data: {
        pending_countersign: [
          {
            id: 1,
            case_no: "CSG0001000001",
            contract_ref: "HT-001",
            contract_title: "非标检测线合同",
            amount: "600000.00",
            status: "COUNTERSIGNING",
            is_non_standard: true,
            nodes: [
              {
                id: 11,
                node_type: "TECH_ENGINEERING",
                status: "PENDING",
                auto_upgraded: false,
              },
              {
                id: 12,
                node_type: "GM_FINAL",
                status: "PENDING",
                auto_upgraded: true,
              },
            ],
          },
        ],
        seal_applications: [
          {
            id: 2,
            application_no: "SEA0001000001",
            case_id: 1,
            seal_type: "CONTRACT",
            status: "PENDING",
            take_out: false,
          },
        ],
        overdue_dual_sign: [],
        backdate_risks: [
          {
            id: 3,
            case_no: "CSG0001000002",
            signed_date: "2026-01-01",
            approved_at: "2026-01-10T10:00:00",
          },
        ],
        seal_assets: [
          {
            id: 9,
            seal_code: "YZ-HT",
            seal_name: "合同专用章",
            seal_type: "CONTRACT",
            status: "IN_VAULT",
          },
        ],
      },
    });
  });

  it("renders workbench queues", async () => {
    render(
      <MemoryRouter>
        <ContractSealGuardPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("待会签合同队列")).toBeInTheDocument();
    });
    expect(screen.getByText(/CSG0001000001/)).toBeInTheDocument();
    expect(screen.getByText(/用印申请与保管人登记台账/)).toBeInTheDocument();
    expect(screen.getByText(/倒签风险/)).toBeInTheDocument();
    expect(screen.getByText(/文件 SHA-256 防篡改验真/)).toBeInTheDocument();
  });

  it("runs hash verify", async () => {
    contractSealGuardApi.hashVerify.mockResolvedValue({
      data: {
        matched: true,
        message: "哈希一致",
        sha256_hex: "a".repeat(64),
        backdate_risk: false,
      },
    });

    render(
      <MemoryRouter>
        <ContractSealGuardPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      expect(screen.getByText("哈希校验")).toBeInTheDocument();
    });

    fireEvent.change(
      screen.getByPlaceholderText("粘贴合同正文或扫描件文本内容"),
      { target: { value: "contract-body" } },
    );
    fireEvent.click(screen.getByText("哈希校验"));

    await waitFor(() => {
      expect(screen.getByTestId("verify-result")).toHaveTextContent("哈希一致");
    });
  });
});
