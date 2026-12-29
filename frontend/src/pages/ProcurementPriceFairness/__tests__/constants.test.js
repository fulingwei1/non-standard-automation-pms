import { describe, expect, it } from "vitest";
import {
  APPROVAL_TYPE,
  formatMoney,
  formatRatio,
  statusMeta,
} from "../constants";

describe("ProcurementPriceFairness constants", () => {
  it("maps RFQ statuses", () => {
    expect(statusMeta("PENDING_SINGLE_SOURCE").cn).toBe("单一来源待批");
    expect(statusMeta("PENDING_PREMIUM").cn).toBe("溢价待批");
    expect(statusMeta("AWARDED").cn).toBe("已定标");
  });

  it("formats money and ratio", () => {
    expect(formatMoney(10000)).toContain("10");
    expect(formatMoney(null)).toBe("-");
    expect(formatRatio(0.1)).toBe("10.0%");
    expect(formatRatio(null)).toBe("-");
  });

  it("labels approval types", () => {
    expect(APPROVAL_TYPE.SINGLE_SOURCE).toContain("单一来源");
    expect(APPROVAL_TYPE.PREMIUM_DEVIATION).toContain("溢价");
  });
});
