import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../client", () => ({
  default: {
    get: vi.fn(),
    put: vi.fn(),
  },
}));

import api from "../client";
import { marginCostRedlineApi } from "../marginCostRedline";

describe("marginCostRedlineApi", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads dashboard with risk filter", async () => {
    api.get.mockResolvedValue({ data: { code: 200, data: { summary: {} } } });
    await marginCostRedlineApi.getDashboard({ risk_level: "RED" });
    expect(api.get).toHaveBeenCalledWith("/margin-cost-redline/dashboard", {
      params: { risk_level: "RED" },
    });
  });

  it("loads project drilldown", async () => {
    api.get.mockResolvedValue({ data: { code: 200, data: {} } });
    await marginCostRedlineApi.getProjectDrilldown(12);
    expect(api.get).toHaveBeenCalledWith("/margin-cost-redline/projects/12");
  });

  it("exports weekly csv as blob", async () => {
    api.get.mockResolvedValue({ data: new Blob(["a,b"]) });
    await marginCostRedlineApi.exportWeeklyCsv({ risk_level: "YELLOW" });
    expect(api.get).toHaveBeenCalledWith("/margin-cost-redline/export/weekly-csv", {
      params: { risk_level: "YELLOW" },
      responseType: "blob",
    });
  });

  it("updates disposition", async () => {
    api.put.mockResolvedValue({ data: { code: 200 } });
    await marginCostRedlineApi.updateDisposition(3, {
      status: "MITIGATING",
      management_note: "纠偏中",
    });
    expect(api.put).toHaveBeenCalledWith(
      "/margin-cost-redline/projects/3/disposition",
      { status: "MITIGATING", management_note: "纠偏中" }
    );
  });
});
