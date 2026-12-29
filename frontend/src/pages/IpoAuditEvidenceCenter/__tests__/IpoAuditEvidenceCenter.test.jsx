import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import IpoAuditEvidenceCenter from "../index";
import { ipoAuditPackApi } from "../../../services/api/ipoAuditPack";

vi.mock("../../../services/api/ipoAuditPack", () => ({
  ipoAuditPackApi: {
    getOverview: vi.fn(),
    getHealthcheck: vi.fn(),
    getTimeline: vi.fn(),
    exportProject: vi.fn(),
    exportBatch: vi.fn(),
    batchHealthcheck: vi.fn(),
  },
}));

describe("IpoAuditEvidenceCenter", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ipoAuditPackApi.getOverview.mockResolvedValue({
      data: {
        data: {
          summary: {
            project_count: 1,
            avg_readiness_score: 37.5,
            risk_counts: { low: 0, medium: 0, high: 1, critical: 0 },
          },
          items: [
            {
              project_id: 3,
              project_code: "PJ260128001",
              project_name: "Line A",
              readiness_score: 37.5,
              risk_level: "high",
              gap_count: 5,
            },
          ],
        },
      },
    });
    ipoAuditPackApi.getHealthcheck.mockResolvedValue({
      data: {
        data: {
          project_id: 3,
          project_code: "PJ260128001",
          readiness_score: 37.5,
          risk_level: "high",
          node_counts: { complete: 3, missing: 4, abnormal: 1 },
          nodes: [
            {
              key: "contract_signing",
              name: "合同签署",
              status: "missing",
              evidence_count: 0,
              score: 0,
              gaps: ["缺少关联销售合同"],
            },
          ],
        },
      },
    });
    ipoAuditPackApi.getTimeline.mockResolvedValue({
      data: {
        data: {
          events: [
            {
              node_key: "initiation_approval",
              node_name: "立项审批",
              event_at: "2026-01-01",
              summary: "立项申请 APP-1",
              ref_no: "APP-1",
            },
          ],
        },
      },
    });
  });

  it("renders overview and drills into node gaps", async () => {
    render(<IpoAuditEvidenceCenter />);

    expect(await screen.findByText("IPO Audit Evidence Center")).toBeInTheDocument();
    expect(await screen.findByText("PJ260128001")).toBeInTheDocument();

    await userEvent.click(screen.getByText("PJ260128001"));

    await waitFor(() => {
      expect(ipoAuditPackApi.getHealthcheck).toHaveBeenCalled();
    });

    expect(await screen.findByText("缺少关联销售合同")).toBeInTheDocument();
    expect(await screen.findByText(/立项申请 APP-1/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Download ZIP/i })).toBeInTheDocument();
  });
});
