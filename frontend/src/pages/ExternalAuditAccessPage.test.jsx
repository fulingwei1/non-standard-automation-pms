import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import ExternalAuditAccessPage from "./ExternalAuditAccessPage";

vi.mock("../services/api/externalAudit", () => ({
  externalAuditApi: {
    getDashboard: vi.fn(),
    listGrants: vi.fn(),
    listAccessLogs: vi.fn(),
    issueGrant: vi.fn(),
    extendGrant: vi.fn(),
    revokeGrant: vi.fn(),
    exportAccessLogs: vi.fn(),
  },
}));

vi.mock("../components/layout", () => ({
  PageHeader: ({ title }) => <div>{title}</div>,
}));

import { externalAuditApi } from "../services/api/externalAudit";

const ONE_TIME_TOKEN = "eat_test_one_time_token_abc123";

function mockListPayloads() {
  externalAuditApi.getDashboard.mockResolvedValue({
    // 模拟 Axios + ResponseModel：formatted 为解包后的 data
    data: {
      success: true,
      code: 200,
      data: {
        active_grants: 2,
        access_last_7d: 10,
        exports_last_7d: 3,
        blocked_last_7d: 1,
        expiring_within_7d: 1,
      },
    },
    formatted: {
      active_grants: 2,
      access_last_7d: 10,
      exports_last_7d: 3,
      blocked_last_7d: 1,
      expiring_within_7d: 1,
    },
  });
  externalAuditApi.listGrants.mockResolvedValue({
    data: {
      success: true,
      code: 200,
      data: {
        items: [
          {
            id: 1,
            grant_no: "EAG260101001",
            org_name: "某会计师事务所",
            intermediary_type: "CPA",
            visitor_name: "审计员A",
            visitor_email: "a@example.com",
            scopes_json: '["revenue"]',
            mask_level: "STANDARD",
            status: "ACTIVE",
            expires_at: "2026-12-31T00:00:00",
          },
        ],
        total: 1,
      },
    },
    formatted: {
      items: [
        {
          id: 1,
          grant_no: "EAG260101001",
          org_name: "某会计师事务所",
          intermediary_type: "CPA",
          visitor_name: "审计员A",
          visitor_email: "a@example.com",
          scopes_json: '["revenue"]',
          mask_level: "STANDARD",
          status: "ACTIVE",
          expires_at: "2026-12-31T00:00:00",
        },
      ],
      total: 1,
    },
  });
  externalAuditApi.listAccessLogs.mockResolvedValue({
    data: { success: true, code: 200, data: { items: [], total: 0 } },
    formatted: { items: [], total: 0 },
  });
}

describe("ExternalAuditAccessPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockListPayloads();
  });

  it("renders dashboard summary and grants", async () => {
    render(<ExternalAuditAccessPage />);
    expect(screen.getByTestId("external-audit-access-page")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("某会计师事务所")).toBeInTheDocument();
    });
    expect(screen.getByText("生效中授权")).toBeInTheDocument();
    expect(screen.getByTestId("audit-watermark-overlay")).toBeInTheDocument();
  });

  it("shows one-time token dialog after issuing grant via ResponseModel envelope", async () => {
    externalAuditApi.issueGrant.mockResolvedValue({
      // Axios 原始信封：response.data = ResponseModel
      data: {
        success: true,
        code: 200,
        message: "授权已签发，请妥善保存令牌（仅显示一次）",
        data: {
          grant: {
            id: 2,
            grant_no: "EAG260101002",
            org_name: "某券商",
            intermediary_type: "BROKER",
            visitor_name: "访客B",
            visitor_email: "b@example.com",
            scopes_json: '["revenue","voucher"]',
            mask_level: "STANDARD",
            status: "ACTIVE",
          },
          raw_token: ONE_TIME_TOKEN,
        },
      },
      // 拦截器解包后的 formatted
      formatted: {
        grant: {
          id: 2,
          grant_no: "EAG260101002",
          org_name: "某券商",
          intermediary_type: "BROKER",
          visitor_name: "访客B",
          visitor_email: "b@example.com",
          scopes_json: '["revenue","voucher"]',
          mask_level: "STANDARD",
          status: "ACTIVE",
        },
        raw_token: ONE_TIME_TOKEN,
      },
    });

    render(<ExternalAuditAccessPage />);
    await waitFor(() => {
      expect(screen.getByTestId("issue-grant-btn")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTestId("issue-grant-btn"));
    const dialog = await screen.findByTestId("issue-grant-dialog");
    expect(dialog).toBeInTheDocument();

    const textInputs = Array.from(dialog.querySelectorAll('input:not([type="checkbox"]):not([type="number"])'));
    // 机构名称、访客姓名、访客邮箱（中介类型为 select）
    fireEvent.change(textInputs[0], { target: { value: "某券商" } });
    fireEvent.change(textInputs[1], { target: { value: "访客B" } });
    fireEvent.change(dialog.querySelector('input[type="email"]'), {
      target: { value: "b@example.com" },
    });

    fireEvent.click(screen.getByRole("button", { name: "签发" }));

    const tokenDialog = await screen.findByTestId("issued-token-dialog");
    expect(tokenDialog).toBeInTheDocument();
    expect(screen.getByTestId("issued-token-warning")).toHaveTextContent("仅展示一次");
    expect(screen.getByTestId("issued-token-value")).toHaveTextContent(ONE_TIME_TOKEN);
    expect(screen.getByText(/EAG260101002/)).toBeInTheDocument();
    expect(screen.getByTestId("copy-issued-token-btn")).toBeInTheDocument();
    expect(externalAuditApi.issueGrant).toHaveBeenCalled();
  });
});
