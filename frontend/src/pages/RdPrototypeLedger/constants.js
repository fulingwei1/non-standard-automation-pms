export const SOURCE_MAP = {
  SELF_MADE: "自制",
  PURCHASED: "外购",
  MODIFIED: "改装",
};

export const STATUS_MAP = {
  DEVELOPING: { label: "研制中", color: "bg-blue-500" },
  TESTING: { label: "测试中", color: "bg-amber-500" },
  CAPITALIZED: { label: "已转固", color: "bg-emerald-500" },
  SOLD: { label: "已转售", color: "bg-violet-500" },
  DISASSEMBLED: { label: "已拆解复用", color: "bg-slate-500" },
  SCRAPPED: { label: "已报废", color: "bg-red-500" },
};

export const NEXT_STATUS = {
  DEVELOPING: ["TESTING", "CAPITALIZED", "SOLD", "DISASSEMBLED", "SCRAPPED"],
  TESTING: ["DEVELOPING", "CAPITALIZED", "SOLD", "DISASSEMBLED", "SCRAPPED"],
  CAPITALIZED: ["SOLD", "DISASSEMBLED", "SCRAPPED"],
  SOLD: [],
  DISASSEMBLED: ["SCRAPPED"],
  SCRAPPED: [],
};
