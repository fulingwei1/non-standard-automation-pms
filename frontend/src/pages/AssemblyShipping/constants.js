export const ASSEMBLY_STAGES = [
  { value: "KIT_READY", label: "齐套领料", pct: 10 },
  { value: "MECHANICAL_ASSEMBLY", label: "机械装配", pct: 35 },
  { value: "ELECTRICAL_WIRING", label: "电气接线", pct: 55 },
  { value: "IN_HOUSE_COMMISSIONING", label: "厂内联调", pct: 80 },
  { value: "FAT_READY", label: "FAT就绪", pct: 100 },
];

export const BLOCKER_TYPES = [
  { value: "MATERIAL_SHORTAGE", label: "缺料" },
  { value: "DESIGN_ISSUE", label: "设计问题" },
  { value: "OUTSOURCING_REWORK", label: "外协返工" },
];

export const PACKING_CATEGORIES = [
  { value: "MAIN_EQUIPMENT", label: "主设备整机" },
  { value: "PARTS_BOX", label: "分箱部件" },
  { value: "SPARE_PARTS", label: "随车备品备件" },
  { value: "SPECIAL_FIXTURE", label: "专用治具" },
  { value: "TECH_DOCS", label: "随机技术资料" },
];

export const SHIPMENT_STATUS_LABEL = {
  DRAFT: "草稿",
  GATE_PASSED: "门禁通过",
  PACKED: "已装箱",
  SHIPPED: "已发运",
  ARRIVED: "已到达",
  CUSTOMER_SIGNED: "客户已签收",
};

export function stageIndex(stage) {
  const idx = ASSEMBLY_STAGES.findIndex((s) => s.value === stage);
  return idx < 0 ? 0 : idx;
}
