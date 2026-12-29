import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useIpoAuditEvidence } from "../useIpoAuditEvidence";
import { ipoAuditPackApi } from "../../../../services/api/ipoAuditPack";

vi.mock("../../../../services/api/ipoAuditPack", () => ({
  ipoAuditPackApi: {
    getOverview: vi.fn(),
    getHealthcheck: vi.fn(),
    getTimeline: vi.fn(),
    exportProject: vi.fn(),
    exportBatch: vi.fn(),
    batchHealthcheck: vi.fn(),
  },
}));

describe("useIpoAuditEvidence", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    ipoAuditPackApi.getOverview.mockResolvedValue({
      data: {
        data: {
          summary: {
            project_count: 1,
            avg_readiness_score: 50,
            risk_counts: { low: 0, medium: 1, high: 0, critical: 0 },
          },
          items: [
            {
              project_id: 7,
              project_code: "PJ260101001",
              project_name: "Demo",
              readiness_score: 50,
              risk_level: "medium",
              gap_count: 4,
            },
          ],
        },
      },
    });
    ipoAuditPackApi.getHealthcheck.mockResolvedValue({
      data: {
        data: {
          project_id: 7,
          project_code: "PJ260101001",
          readiness_score: 50,
          risk_level: "medium",
          nodes: [],
          node_counts: { complete: 4, missing: 4, abnormal: 0 },
        },
      },
    });
    ipoAuditPackApi.getTimeline.mockResolvedValue({
      data: { data: { events: [{ node_key: "contract_signing", summary: "Contract" }] } },
    });
    ipoAuditPackApi.exportProject.mockResolvedValue({
      data: new Blob(["zip"]),
    });
  });

  it("loads overview on mount", async () => {
    const { result } = renderHook(() => useIpoAuditEvidence());

    await waitFor(() => {
      expect(result.current.overview?.summary?.project_count).toBe(1);
    });
    expect(ipoAuditPackApi.getOverview).toHaveBeenCalled();
  });

  it("loads healthcheck and timeline when selecting a project", async () => {
    const { result } = renderHook(() => useIpoAuditEvidence());
    await waitFor(() => expect(result.current.loading).toBe(false));

    await act(async () => {
      await result.current.selectProject(7);
    });

    expect(ipoAuditPackApi.getHealthcheck).toHaveBeenCalledWith(7, {
      include_evidence: true,
    });
    expect(ipoAuditPackApi.getTimeline).toHaveBeenCalledWith(7, {});
    expect(result.current.healthcheck?.project_id).toBe(7);
    expect(result.current.timeline?.events).toHaveLength(1);
  });

  it("exports a project zip", async () => {
    const createObjectURL = vi.fn(() => "blob:mock");
    const revokeObjectURL = vi.fn();
    window.URL.createObjectURL = createObjectURL;
    window.URL.revokeObjectURL = revokeObjectURL;
    const click = vi.fn();
    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, "createElement").mockImplementation((tag) => {
      const el = originalCreateElement(tag);
      if (tag === "a") {
        el.click = click;
      }
      return el;
    });

    const { result } = renderHook(() => useIpoAuditEvidence());
    await waitFor(() => expect(result.current.loading).toBe(false));

    await act(async () => {
      await result.current.exportProject(7);
    });

    expect(ipoAuditPackApi.exportProject).toHaveBeenCalledWith(7, {});
    expect(createObjectURL).toHaveBeenCalled();
    expect(click).toHaveBeenCalled();
    document.createElement.mockRestore();
  });
});
