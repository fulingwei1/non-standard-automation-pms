/**
 * 将任意值规范为数组，避免对 null/undefined/对象调用 map/filter 导致白屏。
 *
 * @param {*} value
 * @returns {Array}
 */
export function asArray(value) {
  return Array.isArray(value) ? value : [];
}
