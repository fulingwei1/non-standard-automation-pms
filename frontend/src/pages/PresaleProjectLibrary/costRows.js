export function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return Array.from(
    bytes,
    (b, i) =>
      ([4, 6, 8, 10].includes(i) ? "-" : "") + b.toString(16).padStart(2, "0"),
  ).join("");
}

export function makeRow(bom) {
  const source = bom?.purchase
    ? "purchase"
    : bom?.standard
      ? "standard"
      : "estimate";
  return {
    key: uuid(),
    bom,
    name: bom?.name || "",
    quantity: bom ? String(Number(bom.quantity)) : "1",
    unit: bom?.unit || "项",
    source,
    ref: bom?.[source],
    price: "",
    reason: "",
    category: bom ? "材料" : "服务",
    lossPercent: "",
    lossReason: "",
  };
}

export const materialRow = (row) =>
  row.kind
    ? row.kind === "material"
    : ["材料", "直接材料", "物料", "MATERIAL"].includes(row.category);

export function lossOK(row) {
  const value = row.lossPercent;
  if (!materialRow(row) || !value) return true;
  return (
    /^\d+(?:\.\d{1,2})?$/.test(value) &&
    Number(value) <= 100 &&
    (!Number(value) || Boolean(row.lossReason?.trim()))
  );
}

export function lossFields(row) {
  if (!materialRow(row) || !Number(row.lossPercent)) return {};
  return {
    loss_rate: (Number(row.lossPercent) / 100).toFixed(4),
    loss_reason: row.lossReason.trim(),
  };
}
