import { describe, expect, it } from "vitest";
import { TRAFFIC_LIGHTS, formatPct } from "../constants";

describe("LongLeadKitBoard constants", () => {
  it("defines red yellow green meta", () => {
    expect(TRAFFIC_LIGHTS.RED.cn).toBe("红灯");
    expect(TRAFFIC_LIGHTS.YELLOW.cn).toBe("黄灯");
    expect(TRAFFIC_LIGHTS.GREEN.cn).toBe("绿灯");
  });

  it("formats kit rate percent", () => {
    expect(formatPct(0.856)).toBe("85.6%");
    expect(formatPct(null)).toBe("-");
  });
});
