/**
 * 安全解析 localStorage 中的 user JSON。
 * 损坏或非对象数据时返回 fallback，避免页面初始化白屏。
 *
 * @param {Object} fallback
 * @returns {Object}
 */
export function parseStoredUser(fallback = {}) {
  try {
    const raw = localStorage.getItem("user");
    if (!raw) {
      return { ...fallback };
    }
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === "object" && !Array.isArray(parsed)) {
      return parsed;
    }
    return { ...fallback };
  } catch (e) {
    console.warn("Failed to parse user from localStorage:", e);
    return { ...fallback };
  }
}
