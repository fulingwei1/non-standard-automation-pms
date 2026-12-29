import { describe, expect, it } from "vitest";
import {
  mapInspectionTask,
  mapQualityAlertIssue,
  mapQualityPareto,
  mapQualityStatistics,
  mapQualityTrend,
  mapQualityWorkstationStats,
} from "./qualityStatsMapper";

describe("qualityStatsMapper", () => {
  it("maps statistics snake_case fields", () => {
    const stats = mapQualityStatistics({
      total_inspections: 12,
      pass_rate: 97.5,
      total_defect_qty: 8,
      pending_rework_count: 2,
      active_alerts_count: 3,
    });

    expect(stats.pass_rate).toBe(97.5);
    expect(stats.total_defect_qty).toBe(8);
    expect(stats.total_inspections).toBe(12);
  });

  it("maps workstation cards from backend stats", () => {
    const cards = mapQualityWorkstationStats({
      pass_rate: 96,
      active_alerts_count: 4,
      pending_rework_count: 1,
    });

    expect(cards.passRate).toBe(96);
    expect(cards.openIssues).toBe(4);
  });

  it("keeps a zero pass_rate instead of treating it as missing", () => {
    const cards = mapQualityWorkstationStats({
      pass_rate: 0,
      total_inspections: 0,
      active_alerts_count: 0,
    });
    expect(cards.passRate).toBe(0);
  });

  it("maps inspection and alert list items", () => {
    expect(mapInspectionTask({ inspection_no: "QI-1" }).inspectionNo).toBe("QI-1");
    const issue = mapQualityAlertIssue({
      alert_level: "CRITICAL",
      message: "不良率超限",
    });
    expect(issue.alert_level).toBe("CRITICAL");
    expect(issue.message).toBe("不良率超限");
    expect(issue.description).toBe("不良率超限");
  });

  it("reads trend_data and pareto data_points", () => {
    const trend = mapQualityTrend({
      trend_data: [{ date: "2026-12-01", defect_qty: 2 }],
    });
    expect(trend.trend_data).toHaveLength(1);

    const pareto = mapQualityPareto({
      data_points: [
        { defect_type: "划伤", defect_qty: 5, cumulative_rate: 62.5 },
      ],
    });
    expect(pareto.data_points[0].defect_type).toBe("划伤");
    expect(pareto.data_points[0].defect_qty).toBe(5);
    expect(pareto.data_points[0].cumulative_rate).toBe(62.5);
  });
});
