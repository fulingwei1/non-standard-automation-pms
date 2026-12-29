export function listItems(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data?.items)) return data.items;
  return [];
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
