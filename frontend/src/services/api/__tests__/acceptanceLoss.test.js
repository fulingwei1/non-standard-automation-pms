import { describe, expect, it, vi } from "vitest";

vi.mock("../client.js", () => ({
  api: {
    get: vi.fn((url) => Promise.resolve({ data: { data: { url } } })),
    post: vi.fn((url, data) => Promise.resolve({ data: { data: { url, data } } })),
    put: vi.fn((url, data) => Promise.resolve({ data: { data: { url, data } } })),
  },
}));

import { api } from "../client.js";
import { acceptanceLossApi } from "../acceptanceLoss.js";

describe("acceptanceLossApi", () => {
  it("calls burn dashboard and standby endpoints", async () => {
    await acceptanceLossApi.burnDashboard({ status: "OPEN" });
    expect(api.get).toHaveBeenCalledWith("/acceptance-loss/burn/dashboard", {
      params: { status: "OPEN" },
    });

    await acceptanceLossApi.createStandby({
      project_id: 1,
      reason_code: "MISSING_MATERIAL",
      started_at: "2026-12-29T10:00:00Z",
    });
    expect(api.post).toHaveBeenCalledWith(
      "/acceptance-loss/standbys",
      expect.objectContaining({ reason_code: "MISSING_MATERIAL" }),
    );

    await acceptanceLossApi.overdueLedger({ risk_only: true });
    expect(api.get).toHaveBeenCalledWith("/acceptance-loss/overdue-ledger", {
      params: { risk_only: true },
    });

    await acceptanceLossApi.checkFatGate(12);
    expect(api.get).toHaveBeenCalledWith("/acceptance-loss/fat-gate/projects/12");
  });
});
