/** 售前待询价 → RFQ 请求体映射与回填匹配（工位作用域）。 */

const NON_MATERIAL_KINDS = new Set(["labor", "service"]);

/**
 * 将 pendingInquiry 行映射为 CreatePresaleRfqsRequest.lines。
 * 保留 price_status 以兼容后端字段；不转发未知多余字段。
 */
export function toRfqCreateLines(lines) {
  return (lines || []).map((line) => ({
    line_index: line.line_index,
    name: line.name,
    unit: line.unit || "件",
    quantity: line.quantity,
    specification: line.specification || "",
    material_code: line.material_code || "",
    station_group: line.station_group || "",
    estimated_amount: line.estimated_amount ?? "0",
    cost_line_key: line.cost_line_key,
    ...(line.price_status != null && line.price_status !== ""
      ? { price_status: line.price_status }
      : {}),
  }));
}

export function isEditableMaterialRow(row) {
  if (!row) return false;
  const kind = String(row.kind || "").toLowerCase();
  if (NON_MATERIAL_KINDS.has(kind)) return false;
  if (kind === "material" || kind === "concept" || kind === "purchase") {
    return true;
  }
  if (!kind) {
    return ["材料", "直接材料", "物料", "MATERIAL"].includes(row.category);
  }
  // BOM source_type（MAKE/FABRICATE 等）落在 materials 区时仍按物料处理
  return !NON_MATERIAL_KINDS.has(kind);
}

function stationOf(row) {
  return row?.station_group || row?.group || "";
}

/**
 * 仅按 cost_line_key / 工位维度匹配，禁止跨工位按名称覆盖。
 */
export function rowMatchesAppliedRfq(row, rfq, pending = []) {
  if (!isEditableMaterialRow(row) || !rfq?.cost_line_key) return false;
  const key = rfq.cost_line_key;
  if (row.cost_line_key && row.cost_line_key === key) return true;

  const pendingLine = (pending || []).find((p) => p.cost_line_key === key);
  if (!pendingLine) return false;

  return (
    row.name === pendingLine.name &&
    (row.specification || "") === (pendingLine.specification || "") &&
    stationOf(row) === (pendingLine.station_group || "")
  );
}
