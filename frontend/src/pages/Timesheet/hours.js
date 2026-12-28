export const kinds = {
  NORMAL: "正常",
  OVERTIME: "工作日加班",
  WEEKEND: "休息日加班",
  HOLIDAY: "节假日加班",
  COMP_TIME: "转调休",
  LEAVE: "带薪假期",
};
export const indirect = {
  INDIRECT: "车间间接",
  SALES: "销售",
  ADMIN: "管理",
  SERVICE: "售后",
  LEAVE: "带薪假期",
};
export function weeklyEntries(records) {
  const groups = new Map();
  for (const ts of records) {
    const day = ts.work_date.split("T")[0],
      kind = ts.work_type || "UNCLASSIFIED";
    const other =
      !ts.project_id && !ts.rd_project_id && indirect[ts.task_name]
        ? ts.task_name
        : null;
    const key = JSON.stringify([
      ts.project_id,
      ts.rd_project_id,
      other,
      ts.task_id,
      ts.status,
      kind,
      ts.description,
      ts.machine_id,
      ts.work_order_id,
      ts.reference,
      ts.start_at,
      ts.end_at,
    ]);
    const group = groups.get(key) || [];
    let entry = group.find((row) => !row.timesheet_map[day]);
    if (!entry) {
      entry = {
        id: "entry_" + ts.id,
        project_id: ts.project_id,
        rd_project_id: ts.rd_project_id,
        other_category: other,
        project_name: ts.project_name || indirect[other] || "待补充归属",
        project_code: ts.rd_project_id
          ? "研发 #" + ts.rd_project_id
          : ts.project_id
            ? "项目 #" + ts.project_id
            : "",
        machine_id: ts.machine_id,
        work_order_id: ts.work_order_id,
        reference: ts.reference,
        start_at: ts.start_at,
        end_at: ts.end_at,
        task_id: ts.task_id,
        task_name: ts.description || ts.task_name,
        work_type: kind,
        status: ts.status || "DRAFT",
        timesheet_map: {},
        hours: {},
        timesheet_ids: [],
      };
      group.push(entry);
      groups.set(key, group);
    }
    entry.timesheet_map[day] = ts.id;
    entry.hours[day] = Number(ts.work_hours);
    entry.timesheet_ids.push(ts.id);
  }
  return [...groups.values()].flat();
}
export function payload(entry, day, hours) {
  const data = {
    work_date: day,
    work_hours: hours,
    work_type: entry.work_type || "NORMAL",
    description: entry.task_name || "",
    task_id: entry.task_id || null,
  };
  for (const key of [
    "machine_id",
    "work_order_id",
    "reference",
    "start_at",
    "end_at",
  ])
    if (entry[key]) data[key] = entry[key];
  if (entry.rd_project_id) data.rd_project_id = entry.rd_project_id;
  else if (entry.project_id) data.project_id = entry.project_id;
  else data.other_category = entry.other_category;
  return data;
}
export const rowTotal = (values) =>
  values.reduce((a, v) => a + Math.round(Number(v || 0) * 100), 0) / 100;
export const timeError = (e) => {
  const msg = e.response?.data?.detail || e.response?.data?.message;
  return typeof msg === "string" ? msg : "工时操作未完成，请刷新核对原始记录。";
};
