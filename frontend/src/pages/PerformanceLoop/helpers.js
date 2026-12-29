export function listItems(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.items)) return data.items;
  return [];
}

/**
 * 按闭环开关与权限生成绩效中心 Tab（关闭态隐藏业务 Tab）。
 * hasPermission: (code) => boolean
 */
export function buildPerformanceLoopTabs(loopSettings, hasPermission) {
  const items = [];
  const canConfigLoop =
    hasPermission("performance:loop:config") || hasPermission("performance:manage");
  if (canConfigLoop) {
    items.push({
      value: "loop-settings",
      label: "闭环设置",
      permissionAny: ["performance:loop:config", "performance:manage"],
    });
  }
  if (!loopSettings?.enabled) return items;
  if (loopSettings.goal_alignment_enabled) {
    items.push({
      value: "goal-alignment",
      label: "目标对齐",
      permissionAny: ["performance:goal:read", "performance:manage"],
    });
  }
  if (loopSettings.coaching_enabled) {
    items.push({
      value: "coaching",
      label: "过程辅导",
      permissionAny: ["performance:coaching:read", "performance:manage"],
    });
  }
  if (loopSettings.forced_distribution_enabled) {
    items.push({
      value: "calibration",
      label: "强制分布",
      permissionAny: ["performance:distribution:manage", "performance:manage"],
    });
  }
  if (loopSettings.interview_pip_enabled) {
    items.push({
      value: "interview-pip",
      label: "面谈PIP",
      permissionAny: [
        "performance:interview:read",
        "performance:pip:manage",
        "performance:manage",
      ],
    });
  }
  return items;
}

export function errText(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (typeof detail?.detail === "string") return detail.detail;
  if (typeof error?.response?.data?.message === "string") {
    return error.response.data.message;
  }
  return error?.message || "请求失败，请稍后重试";
}

export function toInt(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number : undefined;
}

export function emptyToUndef(value) {
  if (value === "" || value == null) return undefined;
  return value;
}
