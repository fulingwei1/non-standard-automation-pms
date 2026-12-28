// 合同总额用于收款。只有金额和成本都核实的项目进入未税毛利汇总。
export function settlementSummary(rows) {
  const valid = rows.filter(
    (r) => r.grossProfit != null && Number(r.amountWithoutTax) > 0,
  );
  const cents = (records, name) =>
    records.reduce((n, r) => n + Math.round(Number(r[name] ?? 0) * 100), 0);
  const profit = cents(valid, "grossProfit");
  const net = cents(valid, "amountWithoutTax");
  return {
    total: rows.length,
    checked: valid.length,
    pending: rows.length - valid.length,
    totalContractAmount: cents(rows, "contractAmount") / 100,
    totalCost: cents(rows, "totalCost") / 100,
    totalProfit: valid.length ? profit / 100 : null,
    averageMargin: net > 0 ? (profit * 100) / net : null,
    totalReceived: cents(rows, "receivedAmount") / 100,
    totalReceivable: cents(rows, "receivableAmount") / 100,
  };
}

export function settlementCsv(rows) {
  const fields = [
    ["settlementNo", "结算单号"],
    ["projectName", "项目"],
    ["customerName", "客户"],
    ["contractNo", "销售合同"],
    ["contractAmount", "合同总额"],
    ["amountWithoutTax", "未税合同额"],
    ["materialCost", "材料"],
    ["laborCost", "人工"],
    ["outsourcingCost", "外协"],
    ["expenseCost", "费用"],
    ["otherCost", "其他"],
    ["totalCost", "已归集成本"],
    ["grossProfit", "测算毛利"],
    ["grossMargin", "毛利率 (%)"],
    ["marginNote", "毛利待核原因"],
    ["costNote", "成本核对"],
    ["receivedAmount", "已收"],
    ["receivableAmount", "待收"],
    ["statusLabel", "项目结算状态"],
  ];
  const cell = (value) => {
    const text = String(value ?? "");
    const plain =
      typeof value === "string" && /^\s*[=+\-@]/.test(text) ? "'" + text : text;
    return '"' + plain.replace(/"/g, '""') + '"';
  };
  return (
    "\uFEFF" +
    [
      fields.map(([, name]) => cell(name)).join(","),
      ...rows.map((r) => fields.map(([key]) => cell(r[key])).join(",")),
    ].join("\r\n")
  );
}

export function downloadSettlement(rows) {
  const url = URL.createObjectURL(
    new Blob([settlementCsv(rows)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = "项目结算与毛利核对.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
