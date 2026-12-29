import { describe, expect, it } from "vitest";
import { COUNTDOWN_ALERTS, LOCK_STATUSES, TRAFFIC_LIGHTS, formatPct } from "../constants";

describe("LongLeadKitBoard constants", () => {
  it("defines red yellow green meta", () => {
    expect(TRAFFIC_LIGHTS.RED.cn).toBe("红灯");
    expect(TRAFFIC_LIGHTS.YELLOW.cn).toBe("黄灯");
    expect(TRAFFIC_LIGHTS.GREEN.cn).toBe("绿灯");
  });

  it("defines countdown and lock status labels", () => {
    expect(COUNTDOWN_ALERTS.T14.cn).toContain("T-14");
    expect(COUNTDOWN_ALERTS.T7.cn).toContain("T-7");
    expect(LOCK_STATUSES.LOCKED).toBe("已锁货");
  });

  it("formats kit rate percent", () => {
    expect(formatPct(0.856)).toBe("85.6%");
    expect(formatPct(null)).toBe("-");
  });
});
