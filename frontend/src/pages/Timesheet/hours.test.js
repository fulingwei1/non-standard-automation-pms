import { describe, it, expect } from "vitest";
import { weeklyEntries, rowTotal, payload } from "./hours";

describe("工时分行与原单对应", () => {
  it("同日同任务保留不同工时性质和同类多行，关联研发只传研发编号", () => {
    const common = {
      user_id: 1,
      project_id: 8,
      task_id: 11,
      work_date: "2026-04-13",
      status: "APPROVED",
      description: "软件验证",
      work_hours: "2.00",
    };
    const rows = weeklyEntries([
      { ...common, id: 1, work_type: "NORMAL" },
      { ...common, id: 2, work_type: "OVERTIME" },
      { ...common, id: 3, work_type: "NORMAL" },
      { ...common, id: 4, rd_project_id: 6, work_type: "WEEKEND" },
    ]);
    expect(rows).toHaveLength(4);
    expect(rows.flatMap((v) => v.timesheet_ids).sort()).toEqual([1, 2, 3, 4]);
    expect(rowTotal(rows.map((r) => r.hours[common.work_date]))).toBe(8);
    const rd = payload(rows.at(-1), common.work_date, 2);
    expect(rd.rd_project_id).toBe(6);
    expect(rd.project_id).toBeUndefined();
  });
  it("不同机台、时段、单据保留关联，尾数精确至百分之一小时", () => {
    const a = {
      project_id: 1,
      id: 5,
      work_type: "NORMAL",
      work_date: "2026-01-02",
      work_hours: "1.10",
      machine_id: 9,
      work_order_id: 15,
      start_at: "09:00",
      end_at: "10:06",
      reference: "A-12",
    };
    const rows = weeklyEntries([
      a,
      { ...a, id: 6, work_date: "2026-01-03", machine_id: 12 },
    ]);
    expect(rows).toHaveLength(2);
    expect(payload(rows[0], a.work_date, 1.1)).toMatchObject({
      machine_id: 9,
      work_order_id: 15,
      start_at: "09:00",
      end_at: "10:06",
      reference: "A-12",
    });
    expect(rowTotal(["0.12", "0.18", "1.1"])).toBe(1.4);
  });
});
