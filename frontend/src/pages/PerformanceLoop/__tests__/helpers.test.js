import { describe, expect, it } from "vitest";
import { buildPerformanceLoopTabs } from "../helpers";

describe("buildPerformanceLoopTabs", () => {
  const allowAll = () => true;

  it("hides closed-loop business tabs when master switch is off", () => {
    const tabs = buildPerformanceLoopTabs(
      {
        enabled: false,
        goal_alignment_enabled: true,
        coaching_enabled: true,
        forced_distribution_enabled: true,
        interview_pip_enabled: true,
      },
      allowAll,
    );
    expect(tabs.map((t) => t.value)).toEqual(["loop-settings"]);
  });

  it("shows enabled feature tabs after master switch is on", () => {
    const tabs = buildPerformanceLoopTabs(
      {
        enabled: true,
        goal_alignment_enabled: true,
        coaching_enabled: true,
        forced_distribution_enabled: false,
        interview_pip_enabled: true,
      },
      allowAll,
    );
    expect(tabs.map((t) => t.value)).toEqual([
      "loop-settings",
      "goal-alignment",
      "coaching",
      "interview-pip",
    ]);
  });

  it("hides settings tab without config permission", () => {
    const tabs = buildPerformanceLoopTabs(
      { enabled: true, goal_alignment_enabled: true },
      (code) => code === "performance:goal:read",
    );
    expect(tabs.map((t) => t.value)).toEqual(["goal-alignment"]);
  });
});
