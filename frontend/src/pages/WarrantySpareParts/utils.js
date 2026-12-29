export const unwrapList = (payload) => {
  if (Array.isArray(payload)) return payload;
  if (Array.isArray(payload?.items)) return payload.items;
  if (Array.isArray(payload?.data?.items)) return payload.data.items;
  if (Array.isArray(payload?.data)) return payload.data;
  return [];
};

export const money = (value) => {
  const n = Number(value || 0);
  return Number.isFinite(n) ? n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : "-";
};

export const warrantyTone = (status) => {
  if (status === "IN_WARRANTY") return "success";
  if (status === "EXPIRING_SOON") return "warning";
  if (status === "OUT_OF_WARRANTY") return "destructive";
  return "default";
};

export const warrantyLabel = (status) => {
  const map = {
    IN_WARRANTY: "In Warranty",
    EXPIRING_SOON: "Expiring Soon",
    OUT_OF_WARRANTY: "Out of Warranty",
  };
  return map[status] || status || "-";
};

export const outstandingBalance = (quote) => {
  const total = Number(quote?.total_sale_amount || 0);
  const paid = Number(quote?.paid_amount || 0);
  const left = Math.round((total - paid) * 100) / 100;
  return left > 0 ? left : 0;
};

export const quoteStatusLabel = (status) => {
  const map = {
    DRAFT: "Draft",
    SENT: "Sent",
    CONFIRMED: "Confirmed",
    FULFILLED: "Fulfilled",
    CANCELLED: "Cancelled",
  };
  return map[status] || status || "-";
};
