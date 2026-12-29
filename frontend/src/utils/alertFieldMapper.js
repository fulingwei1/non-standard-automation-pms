/**
 * 预警字段与筛选参数归一化
 * 后端使用 alert_title / alert_content / alert_level / target_type / created_at
 */

export function normalizeAlertRecord(alert = {}) {
  const alertTitle = alert.alert_title || alert.title || "";
  const alertContent =
    alert.alert_content || alert.content || alert.description || "";
  const alertLevel = alert.alert_level || alert.level || "";
  const targetType = alert.target_type || alert.alert_type || alert.type || "";
  const createdAt =
    alert.created_at || alert.createdAt || alert.triggered_at || "";

  return {
    ...alert,
    alert_title: alertTitle,
    alert_content: alertContent,
    alert_level: alertLevel,
    target_type: targetType,
    created_at: createdAt,
    title: alertTitle,
    description: alertContent,
    content: alertContent,
    type: targetType,
    level: alertLevel,
    alert_type: targetType,
    triggered_at: alert.triggered_at || createdAt,
  };
}

export function normalizeAlertList(alerts) {
  if (!Array.isArray(alerts)) {
    return [];
  }
  return alerts.map((item) => normalizeAlertRecord(item));
}

export function buildAlertListParams(filters = {}) {
  const params = {};

  if (filters.alert_level) {
    params.alert_level = filters.alert_level;
  } else if (filters.level) {
    params.alert_level = filters.level;
  }

  if (filters.target_type) {
    params.target_type = filters.target_type;
  } else if (filters.type) {
    params.target_type = filters.type;
  }

  if (filters.status) {
    params.status = filters.status;
  }
  if (filters.project_id) {
    params.project_id = filters.project_id;
  }
  if (filters.page) {
    params.page = filters.page;
  }
  if (filters.page_size) {
    params.page_size = filters.page_size;
  }
  if (filters.date_from) {
    params.date_from = filters.date_from;
  }
  if (filters.date_to) {
    params.date_to = filters.date_to;
  }

  return params;
}
