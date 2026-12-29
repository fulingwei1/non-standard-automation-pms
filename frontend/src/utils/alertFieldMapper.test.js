import { describe, expect, it } from "vitest";
import {
  buildAlertListParams,
  normalizeAlertList,
  normalizeAlertRecord,
} from "./alertFieldMapper";

describe("alertFieldMapper", () => {
  it("maps backend snake_case alert fields", () => {
    const normalized = normalizeAlertRecord({
      id: 9,
      alert_title: "进度滞后",
      alert_content: "里程碑延期 3 天",
      alert_level: "WARNING",
      target_type: "PROJECT",
      created_at: "2026-12-01T08:00:00",
    });

    expect(normalized.alert_title).toBe("进度滞后");
    expect(normalized.alert_content).toBe("里程碑延期 3 天");
    expect(normalized.alert_level).toBe("WARNING");
    expect(normalized.target_type).toBe("PROJECT");
    expect(normalized.created_at).toBe("2026-12-01T08:00:00");
    expect(normalized.title).toBe("进度滞后");
  });

  it("falls back from legacy camelCase fields", () => {
    const normalized = normalizeAlertRecord({
      title: "旧标题",
      description: "旧描述",
      level: "CRITICAL",
      type: "MACHINE",
      createdAt: "2026-11-01",
    });

    expect(normalized.alert_title).toBe("旧标题");
    expect(normalized.alert_content).toBe("旧描述");
    expect(normalized.alert_level).toBe("CRITICAL");
    expect(normalized.target_type).toBe("MACHINE");
  });

  it("builds list params with alert_level and target_type", () => {
    expect(
      buildAlertListParams({
        type: "PROJECT",
        level: "URGENT",
        status: "PENDING",
        keyword: "ignored",
        ordering: "-created_at",
      }),
    ).toEqual({
      alert_level: "URGENT",
      target_type: "PROJECT",
      status: "PENDING",
    });
  });

  it("normalizes a list and ignores non-arrays", () => {
    expect(normalizeAlertList(null)).toEqual([]);
    expect(normalizeAlertList([{ alert_title: "A" }])[0].title).toBe("A");
  });
});
