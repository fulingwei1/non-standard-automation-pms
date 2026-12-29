/**
 * 质量统计 / 趋势 / 帕累托 / 工位列表字段映射
 * 后端字段：pass_rate、total_defect_qty、inspection_no、alert_level、message、
 * trend_data、pareto data_points(defect_type/defect_qty/cumulative_rate)
 */

const toNumber = (value, fallback = 0) => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : fallback;
};

export function mapQualityStatistics(raw = {}) {
  const stats = raw?.data && typeof raw.data === "object" && !Array.isArray(raw.data)
    ? raw.data
    : raw;

  return {
    ...stats,
    total_inspections: toNumber(stats.total_inspections ?? stats.total, 0),
    pass_rate: toNumber(stats.pass_rate ?? stats.overall_pass_rate, 0),
    total_defect_qty: toNumber(
      stats.total_defect_qty ?? stats.total_defects ?? stats.defect_count,
      0,
    ),
    pending_rework_count: toNumber(
      stats.pending_rework_count ?? stats.rework_count ?? stats.total_rework,
      0,
    ),
    active_alerts_count: toNumber(
      stats.active_alerts_count ?? stats.openIssues,
      0,
    ),
    pending_inspection: toNumber(
      stats.pending_inspection ?? stats.pendingInspection,
      0,
    ),
    today_inspection: toNumber(stats.today_inspection ?? stats.todayInspection, 0),
    pending_acceptance: toNumber(
      stats.pending_acceptance ?? stats.pendingAcceptance,
      0,
    ),
    week_acceptance: toNumber(stats.week_acceptance ?? stats.weekAcceptance, 0),
    pass_rate_trend: stats.pass_rate_trend ?? stats.passRateTrend ?? "",
  };
}

export function mapQualityWorkstationStats(raw = {}) {
  const stats = mapQualityStatistics(raw);
  return {
    pendingInspection: stats.pending_inspection,
    todayInspection: stats.today_inspection,
    openIssues: stats.active_alerts_count,
    criticalIssues: toNumber(raw.critical_issues ?? raw.criticalIssues, 0),
    pendingAcceptance: stats.pending_acceptance,
    weekAcceptance: stats.week_acceptance,
    passRate: stats.pass_rate,
    passRateTrend: stats.pass_rate_trend,
  };
}

export function mapInspectionTask(task = {}) {
  return {
    ...task,
    inspection_no: task.inspection_no || task.inspectionNo || "",
    inspectionNo: task.inspection_no || task.inspectionNo || "",
    materialName: task.material_name || task.materialName || task.batch_no || "",
    projectCode: task.project_code || task.projectCode || task.inspection_type || "",
    dueDate: task.inspection_date || task.dueDate || "",
    inspector: task.inspector_name || task.inspector || "",
    priority: task.priority || (task.inspection_result === "FAIL" ? "high" : "medium"),
  };
}

export function mapQualityAlertIssue(alert = {}) {
  const level = String(alert.alert_level || alert.level || "WARNING").toUpperCase();
  return {
    ...alert,
    alert_level: level,
    message: alert.message || alert.defect_description || "",
    issueNo: alert.alert_id || alert.rule_name || alert.issueNo || "",
    description: alert.message || alert.description || "",
    level: level === "CRITICAL" ? "critical" : level === "WARNING" ? "major" : "minor",
    daysOpen: alert.days_open ?? alert.daysOpen ?? 0,
    responsible: alert.material_name || alert.process_name || alert.responsible || "",
  };
}

export function mapQualityTrend(raw = {}) {
  const payload = raw?.data && typeof raw.data === "object" ? raw.data : raw;
  const points = payload.trend_data || payload.data_points || [];
  return {
    ...payload,
    trend_data: Array.isArray(points) ? points : [],
  };
}

export function mapQualityPareto(raw = {}) {
  const payload = raw?.data && typeof raw.data === "object" ? raw.data : raw;
  const points = payload.data_points || payload.items || [];
  return {
    ...payload,
    data_points: (Array.isArray(points) ? points : []).map((item) => ({
      ...item,
      defect_type: item.defect_type || item.name || "",
      defect_qty: toNumber(item.defect_qty ?? item.count, 0),
      cumulative_rate: toNumber(
        item.cumulative_rate ?? item.cumulative_percentage ?? item.percentage,
        0,
      ),
    })),
  };
}
