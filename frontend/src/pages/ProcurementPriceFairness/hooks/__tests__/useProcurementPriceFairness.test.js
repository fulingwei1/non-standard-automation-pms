import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useProcurementPriceFairness } from "../useProcurementPriceFairness";

vi.mock("../../../../services/api/procurementPriceFairness.js", () => ({
  procurementPriceFairnessApi: {
    getConfig: vi.fn(),
    listRfqs: vi.fn(),
    listApprovals: vi.fn(),
    listAlerts: vi.fn(),
    listHistory: vi.fn(),
  },
}));

import { procurementPriceFairnessApi } from "../../../../services/api/procurementPriceFairness.js";

describe("useProcurementPriceFairness", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    procurementPriceFairnessApi.getConfig.mockResolvedValue({
      data: { comparison_threshold_amount: "10000.00", deviation_ratio_threshold: "0.1000" },
    });
    procurementPriceFairnessApi.listRfqs.mockResolvedValue({
      data: [{ id: 1, rfq_no: "RFQ1", material_code: "M1", valid_quote_count: 3 }],
    });
    procurementPriceFairnessApi.listApprovals.mockResolvedValue({
      data: [{ id: 9, approval_type: "SINGLE_SOURCE", status: "PENDING" }],
    });
    procurementPriceFairnessApi.listAlerts.mockResolvedValue({
      data: [{ rfq_id: 1, deviation_ratio: "0.12" }],
    });
    procurementPriceFairnessApi.listHistory.mockResolvedValue({
      data: [{ id: 2, material_code: "M1", weighted_avg_price: "100.0000" }],
    });
  });

  it("loads rfqs approvals alerts and history", async () => {
    const { result } = renderHook(() => useProcurementPriceFairness());
    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.rfqs[0].rfq_no).toBe("RFQ1");
    expect(result.current.approvals).toHaveLength(1);
    expect(result.current.alerts[0].deviation_ratio).toBe("0.12");
    expect(result.current.history[0].material_code).toBe("M1");
    expect(result.current.config.comparison_threshold_amount).toBe("10000.00");
  });
});
