export const SCRAP_STATUS_MAP = {
  DRAFT: { label: "草稿", color: "bg-gray-500" },
  PENDING: { label: "待审批", color: "bg-amber-500" },
  APPROVED: { label: "已审批", color: "bg-blue-500" },
  DISPOSED: { label: "已处置", color: "bg-emerald-500" },
};

export const DISPOSAL_METHOD_MAP = {
  SALE: "废品变卖",
  DISASSEMBLE_REUSE: "拆解回库复用",
  DESTROY: "无害化销毁",
};
