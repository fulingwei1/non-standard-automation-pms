import { describe, expect, it, vi, beforeEach } from "vitest";

vi.mock("../client.js", () => ({
  default: {
    get: vi.fn(),
    put: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
  },
}));

import api from "../client.js";
import { longLeadKitApi } from "../longLeadKit.js";

describe("longLeadKitApi", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("calls board endpoint with params", () => {
    longLeadKitApi.getBoard({ traffic_light: "RED", persist: true });
    expect(api.get).toHaveBeenCalledWith("/long-lead-kit/board", {
      params: { traffic_light: "RED", persist: true },
    });
  });

  it("builds export url", () => {
    const url = longLeadKitApi.exportUrl({ traffic_light: "YELLOW", project_id: 3 });
    expect(url).toContain("/api/v1/long-lead-kit/export?");
    expect(url).toContain("traffic_light=YELLOW");
    expect(url).toContain("project_id=3");
  });

  it("posts expedite log", () => {
    longLeadKitApi.createExpediteLog(12, { content: "催料", promised_date: "2026-12-30" });
    expect(api.post).toHaveBeenCalledWith(
      "/long-lead-kit/bottlenecks/12/expedite-logs",
      { content: "催料", promised_date: "2026-12-30" }
    );
  });

  it("calls kit readiness and disposition endpoints", () => {
    longLeadKitApi.getKitReadiness(9);
    expect(api.get).toHaveBeenCalledWith("/long-lead-kit/projects/9/kit-readiness");
    longLeadKitApi.createDisposition({ disposition_type: "EXPEDITE", project_id: 1, material_id: 2 });
    expect(api.post).toHaveBeenCalledWith("/long-lead-kit/dispositions", {
      disposition_type: "EXPEDITE",
      project_id: 1,
      material_id: 2,
    });
  });
});
