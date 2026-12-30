import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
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

describe("ExternalAuditAccessPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    externalAuditApi.getDashboard.mockResolvedValue({
      data: {
        active_grants: 2,
        access_last_7d: 10,
        exports_last_7d: 3,
        blocked_last_7d: 1,
        expiring_within_7d: 1,
      },
    });
    externalAuditApi.listGrants.mockResolvedValue({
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
    });
    externalAuditApi.listAccessLogs.mockResolvedValue({ items: [] });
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
});
