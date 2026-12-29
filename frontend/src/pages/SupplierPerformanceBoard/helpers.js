export function unwrapApiData(response) {
  return response?.formatted ?? response?.data?.data ?? response?.data ?? null;
}

export function currentPeriodKey(periodType) {
  const now = new Date();
  const year = String(now.getFullYear());
  if (periodType === "YEAR") {
    return year;
  }
  const month = String(now.getMonth() + 1).padStart(2, "0");
  return `${year}-${month}`;
}

export function formatPct(value) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  return `${Number(value).toFixed(2)}%`;
}

export function formatScore(value) {
  if (value === null || value === undefined || value === "") {
    return "-";
  }
  return Number(value).toFixed(1);
}

export const QUALIFICATION_FIELD_LABELS = {
  business_license_expiry: "营业执照",
  iso_cert_expiry: "ISO 证书",
  industry_cert_expiry: "行业资质",
  next_annual_review_date: "年审",
};

export function gradeVariant(grade) {
  if (grade === "A") return "success";
  if (grade === "B") return "info";
  if (grade === "C") return "warning";
  return "danger";
}

export function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.style.visibility = "hidden";
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
