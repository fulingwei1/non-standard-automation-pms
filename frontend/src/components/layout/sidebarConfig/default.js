/**
 * 默认导航组配置
 * 用于管理员和通用场景
 *
 * permission: 访问该菜单所需的权限码
 * permissionAny: 命中任一权限即可访问
 * permissionLabel: 无权限时显示的提示文字
 */

export const defaultNavGroups = [
  // 1. 概览 — 三大角色工作台为一级核心入口（按角色/权限严格隔离，无权限时隐藏）
  {
    label: "概览",
    items: [
      {
        name: "项目经理工作台",
        path: "/workbench/pm",
        icon: "Briefcase",
        workbenchKey: "pm",
        permission: "workbench:pm",
        hideWhenDenied: true,
        permissionLabel: "项目经理工作台"
      },
      {
        name: "研发工程师工作台",
        path: "/workbench/engineer",
        icon: "Cpu",
        workbenchKey: "engineer",
        permission: "workbench:engineer",
        hideWhenDenied: true,
        permissionLabel: "研发工程师工作台"
      },
      {
        name: "老板/PMO异常总览",
        path: "/workbench/executive",
        icon: "Gauge",
        workbenchKey: "executive",
        permission: "workbench:executive",
        hideWhenDenied: true,
        permissionLabel: "老板/PMO异常总览"
      },
      { name: "通用工作台", path: "/dashboard", icon: "LayoutDashboard", badge: null },
      { name: "运营大屏", path: "/operation", icon: "BarChart3", permission: "operation:dashboard:read", permissionLabel: "运营大屏" },
      { name: "通知中心", path: "/notifications", icon: "Bell", badge: null },
      { name: "审批中心", path: "/approvals", icon: "ClipboardCheck", badge: "2", permission: "approval:read", permissionLabel: "审批查看" },
      { name: "知识库", path: "/knowledge-base", icon: "BookOpen" }
    ]
  },
    {
    label: "战略管理",
    items: [
      { name: "决策驾驶舱", path: "/strategy/strategy-dashboard", icon: "Gauge", permission: "executive:dashboard:read", permissionLabel: "决策驾驶舱" },
      { name: "战略分析", path: "/strategy/analysis", icon: "Target", permission: "strategy:dashboard:read", permissionLabel: "战略分析" },
      { name: "战略地图", path: "/strategy/map", icon: "Map", permission: "strategy:dashboard:read", permissionLabel: "战略地图" },
      { name: "CSF 管理", path: "/strategy/csf", icon: "Layers", permission: "strategy:csf:read", permissionLabel: "CSF 管理" },
      { name: "KPI 管理", path: "/strategy/kpi", icon: "Activity", permission: "strategy:kpi:read", permissionLabel: "KPI 管理" },
      { name: "重点工作", path: "/strategy/annual-work", icon: "Briefcase", permission: "strategy:annual-work:read", permissionLabel: "重点工作" },
      { name: "战略分解", path: "/strategy/decomposition", icon: "GitBranch", permission: "strategy:decomposition:read", permissionLabel: "战略分解" },
      { name: "战略日历", path: "/strategy/calendar", icon: "Calendar", permission: "strategy:calendar:read", permissionLabel: "战略日历" },
      { name: "同比分析", path: "/strategy/comparison", icon: "TrendingUp", permission: "strategy:comparison:read", permissionLabel: "同比分析" },
      { name: "关键决策", path: "/key-decisions", icon: "Lightbulb", permission: "executive:decision:read", permissionLabel: "关键决策" },
      { name: "管理节拍", path: "/management-rhythm-dashboard", icon: "Activity", permission: "pmo:rhythm:read", permissionLabel: "管理节拍" }
    ]
  },
  // 2. 销售管理
  {
    label: "销售管理",
    items: [
      // 工作站入口
      {
        name: "销售工作站",
        path: "/sales/workstation",
        icon: "Monitor",
        permissionAny: ["sales:opportunity:read", "sales:lead:read", "sales:funnel:read"],
        permissionLabel: "销售工作站"
      },
      // 战略层
      { name: "目标预测", path: "/sales/forecast-dashboard", icon: "BarChart3", permission: "sales:funnel:read", permissionLabel: "目标预测" },
      // 漏斗流程层 (L2C顺序)
      { name: "销售漏斗", path: "/sales/funnel", icon: "TrendingDown", permission: "sales:funnel:read", permissionLabel: "销售漏斗" },
      {
        name: "商机中心",
        path: "/sales/opportunity-center",
        icon: "Target",
        permissionAny: ["sales:lead:read", "sales:opportunity:read"],
        permissionLabel: "商机中心"
      },
      { name: "投标管理", path: "/presales/technical-solutions?tab=bids", icon: "Target", permission: "sales:bid:read", permissionLabel: "投标管理" },
      { name: "报价管理", path: "/cost-quotes/quotes", icon: "Calculator", permission: "sales:quote:read", permissionLabel: "报价管理" },
      { name: "合同管理", path: "/sales/contracts", icon: "FileCheck", permission: "sales:contract:read", permissionLabel: "合同管理" },
      { name: "立项管理", path: "/pmo/initiations", icon: "FileText", permission: "project:initiation:read", permissionLabel: "立项管理" },
      // 客户关系层
      { name: "客户管理", path: "/sales/customers", icon: "Building2", permission: "customer:read", permissionLabel: "客户查看" },
      { name: "会议纪要AI", path: "/sales/meeting-minutes-ai", icon: "Sparkles", permission: "customer:read", permissionLabel: "会议纪要AI解读" },
      { name: "标准模块库", path: "/engineering/module-library", icon: "Boxes", permission: "standard_module:read", permissionLabel: "标准模块库" },
      { name: "模块复用看板", path: "/engineering/module-analytics", icon: "BarChart3", permission: "standard_module:analytics:read", permissionLabel: "模块复用看板" },
      { name: "AI故障诊断", path: "/service/fault-diagnosis", icon: "Wrench", permission: "customer:read", permissionLabel: "AI故障诊断" },
      { name: "AI助手(图纸/问答)", path: "/ai/assistant", icon: "Sparkles", permission: "customer:read", permissionLabel: "AI助手" },
      { name: "AI接入配置", path: "/admin/ai-config", icon: "Settings", permission: "customer:read", permissionLabel: "AI接入配置(管理员)" },
      { name: "AI效果看板", path: "/ai/effectiveness", icon: "Sparkles", permission: "customer:read", permissionLabel: "AI效果看板(采纳率/报价对账)" },
      // 财务回收层
      { name: "应收账款", path: "/sales/receivables", icon: "CreditCard", permission: "finance:receivable:read", permissionLabel: "应收账款" },
      { name: "发票管理", path: "/invoices", icon: "Receipt", permission: "finance:invoice:read", permissionLabel: "发票管理" },
      // 团队管理层
      {
        name: "销售团队",
        path: "/sales/team-center",
        icon: "Users",
        permissionAny: ["sales:team:read", "sales:opportunity:read"],
        permissionLabel: "销售团队"
      },
      { name: "数据质量", path: "/sales/data-quality", icon: "Star", permission: "sales:opportunity:read", permissionLabel: "数据质量" },
      {
        name: "销售费用与合规审查",
        path: "/sales/expense-compliance",
        icon: "ShieldAlert",
        permission: "sales_expense_compliance:read",
        permissionLabel: "销售费用与合规审查"
      }
    ]
  },
  // 4. 售前技术
  {
    label: "售前技术",
    items: [
      // 工作台
      {
        name: "售前工作台",
        path: "/presales/workbench",
        icon: "Monitor",
        permissionAny: ["presales:task:read", "presales:task:manage"],
        permissionLabel: "售前工作台"
      },
      // 业务功能
      { name: "售前到交付", path: "/presales/lifecycle", icon: "Workflow", permissionAny: [
          "presales:task:read", "presales:task:manage", "presale:manage", "quote:create",
          "contract:create", "contract:sign", "project:create", "knowledge:read", "cost:read",
          ["quote:approve", "quote:read"], ["contract:approve", "contract:read"],
          ["approval:approve","approval:read","quote:read"], ["approval:approve","approval:read","contract:read"]
        ], permissionLabel: "工单、核价或审批权限" },
      { name: "售前五件套", path: "/presales/document-suite", icon: "FileText", permissionAny: [
          "presale:agreement:read", "presale:contract_draft:read", "presale:manage", "presales:task:read"
        ], permissionLabel: "技术协议/商务合同草稿" },
      { name: "历史项目与核价", path: "/presales/project-library", icon: "BookOpen", permissionAny: [["knowledge:read","project:read"], "cost:read"], permissionLabel: "项目及知识读取，或成本查看" },
      { name: "AI需求工作台", path: "/presales/ai-workbench", icon: "Sparkles", permission: "presales:task:read", permissionLabel: "AI需求工作台(分析/方案/报价)" },
      { name: "售前智能体", path: "/presales/agent", icon: "Sparkles", permission: "presales:task:read", permissionLabel: "售前智能体(需求→方案→报价→风险)" },
      { name: "方案审核", path: "/presales/proposal-review", icon: "CheckCircle", permission: "presales:task:manage", permissionLabel: "售前方案审核队列" },
      { name: "验厂资料", path: "/presales/audit-pack", icon: "ClipboardCheck", permission: "presales:task:read", permissionLabel: "验厂资料准备(上传清单→AI生成)" },
      { name: "使用反馈", path: "/presales/usage-feedback", icon: "MessageSquare", permission: "presales:task:read", permissionLabel: "售前智能体使用反馈(帮助AI改进)" },
      { name: "技术方案", path: "/presales/technical-solutions?tab=solutions", icon: "Lightbulb", permission: "presales:task:read", permissionLabel: "技术方案" },
      { name: "优势产品", path: "/presales/advantage-products", icon: "Package", permission: "presales:task:read", permissionLabel: "优势产品" },
      { name: "成本估算", path: "/presales/technical-solutions?tab=cost", icon: "Calculator", permission: "presales:task:read", permissionLabel: "成本估算" },
      // 资源与工具
      { name: "模板库", path: "/presales/technical-solutions?tab=knowledge", icon: "Layers", permission: "presales:task:read", permissionLabel: "模板库" },
      // 运营管理
      { name: "数据分析", path: "/presales/presale-analytics", icon: "BarChart3", permission: "sales:funnel:read", permissionLabel: "售前数据分析" }
    ]
  },
  // 5. 项目管理 — 工作台入口 + 明细页二级折叠
  {
    label: "项目管理",
    items: [
      {
        name: "项目经理工作台",
        path: "/workbench/pm",
        icon: "Monitor",
        workbenchKey: "pm",
        permission: "workbench:pm",
        hideWhenDenied: true,
        permissionLabel: "项目经理工作台"
      },
      {
        name: "项目管理中心",
        path: "/project/management-center",
        icon: "Briefcase",
        permission: "project:project:read",
        permissionLabel: "项目管理中心"
      },
      {
        name: "项目明细",
        icon: "Layers",
        children: [
          { name: "项目任务", path: "/project/management-center?tab=tasks", icon: "ListTodo", permission: "project:project:read", permissionLabel: "项目任务" },
          { name: "计划与资源", path: "/project/management-center?tab=planning", icon: "GitBranch", permission: "project:read", permissionLabel: "计划与资源" },
          {
            name: "成本毛利",
            path: "/project/management-center?tab=cost",
            icon: "CreditCard",
            permissionAny: ["budget:read", "cost:accounting:read"],
            permissionLabel: "成本毛利"
          },
          { name: "项目收尾", path: "/project/management-center?tab=closing", icon: "CheckCircle2", permission: "project:close", permissionLabel: "项目收尾" },
          { name: "长交期齐套红绿灯", path: "/long-lead-kit", icon: "AlertTriangle", permission: "purchase:read", permissionLabel: "长交期齐套红绿灯" },
          { name: "毛利成本红线", path: "/finance/margin-cost-redline", icon: "AlertTriangle", permissionAny: ["cost:read", "cost:accounting:read", "finance:report:read"], permissionLabel: "毛利成本红线看板" },
          { name: "交付验收中心", path: "/delivery/acceptance-center", icon: "ClipboardList", permissionAny: ["acceptance:read", "installation_dispatch:read"], permissionLabel: "交付验收中心" },
          { name: "现场调试工作台", path: "/mobile/commissioning", icon: "Wrench", permission: "field_commissioning:read", permissionLabel: "现场调试工作台" }
        ]
      },
      {
        name: "交付智能体明细",
        icon: "ShieldCheck",
        children: [
          { name: "OTD 风险看板", path: "/otd/dashboard", icon: "ShieldCheck", permission: "project:project:read", permissionLabel: "OTD 风险看板" },
          { name: "毛利率看板", path: "/otd/margin-dashboard", icon: "DollarSign", permission: "project:project:read", permissionLabel: "毛利率看板" },
          { name: "7 核心指标", path: "/otd/metrics", icon: "BarChart3", permission: "project:project:read", permissionLabel: "OTD 核心指标" },
          { name: "对比分析", path: "/otd/compare", icon: "GitCompare", permission: "project:project:read", permissionLabel: "对比分析" },
          { name: "PM 月度自检", path: "/otd/pm-check", icon: "ClipboardList", permission: "project:project:read", permissionLabel: "PM 月度自检" },
          { name: "BOM 成本检查", path: "/otd/bom-check", icon: "Package", permission: "project:project:read", permissionLabel: "BOM 成本检查" },
          { name: "阈值配置", path: "/otd/thresholds", icon: "Settings2", permission: "project:project:read", permissionLabel: "阈值配置" }
        ]
      }
    ]
  },
  // 6. 工程技术 — 工程师工作台 + 明细折叠
  {
    label: "工程技术",
    items: [
      {
        name: "研发工程师工作台",
        path: "/workbench/engineer",
        icon: "Monitor",
        workbenchKey: "engineer",
        permission: "workbench:engineer",
        hideWhenDenied: true,
        permissionLabel: "研发工程师工作台"
      },
      {
        name: "ECN中心",
        path: "/change-management/ecn-center",
        icon: "FileText",
        permissionAny: ["ecn:read", "ecn:type:read", "ecn:statistics:read"],
        permissionLabel: "ECN中心"
      },
      {
        name: "工程明细",
        icon: "Layers",
        children: [
          { name: "技术评审", path: "/technical-reviews", icon: "FileCheck", permission: "technical:review:read", permissionLabel: "技术评审" },
          {
            name: "设计评审门禁/BOM基线",
            path: "/design-review-bom-baseline",
            icon: "GitCompare",
            permission: "bom:read",
            permissionLabel: "设计评审门禁与BOM基线"
          },
          { name: "BOM 管理", path: "/bom", icon: "Package", permission: "bom:read", permissionLabel: "BOM 管理" },
          { name: "工时填报", path: "/timesheet", icon: "Clock" },
          { name: "物料中心", path: "/procurement/material-center", icon: "Layers", permissionAny: ["bom:read", "material:read", "material:demand:read"], permissionLabel: "物料中心" }
        ]
      }
    ]
  },
  // 7. 研发管理 — 明细折叠
  {
    label: "研发管理",
    items: [
      { name: "研发项目", path: "/rd-projects", icon: "Briefcase", permission: "rd:project:read", permissionLabel: "研发项目" },
      {
        name: "研发明细",
        icon: "Layers",
        children: [
          { name: "研发成本", path: "/rd-cost", icon: "DollarSign", permission: "rd:cost:read", permissionLabel: "研发成本" },
          { name: "研发成本硬隔离", path: "/rd-cost-isolation", icon: "Shield", permission: "rd:cost:read", permissionLabel: "研发成本硬隔离" },
          { name: "研发税务辅助账", path: "/rd-tax-ledger", icon: "Calculator", permission: "rd_tax_ledger:read", permissionLabel: "研发税务辅助账" },
          { name: "研发样机台账", path: "/rd-prototype-ledger", icon: "Cpu", permission: "rd_prototype:read", permissionLabel: "研发样机台账" },
          { name: "研发报废处置", path: "/rd-scrap-disposal-ledger", icon: "Recycle", permission: "rd_prototype:read", permissionLabel: "研发报废处置" }
        ]
      }
    ]
  },
  // 8. 采购管理
  {
    label: "采购管理",
    items: [
      {
        name: "采购执行中心",
        path: "/procurement/execution-center",
        icon: "ShoppingCart",
        permissionAny: ["purchase:read", "purchase:request:read", "purchase:receipt:read"],
        permissionLabel: "采购执行中心"
      },
      { name: "供应商管理", path: "/suppliers", icon: "Building2", permission: "supplier:read", permissionLabel: "供应商管理" },
      {
        name: "供应商准入与AVL",
        path: "/supplier-onboarding-avl",
        icon: "Shield",
        permission: "supplier:read",
        permissionLabel: "供应商准入与AVL"
      },
      {
        name: "供应商绩效与IPO核查",
        path: "/supplier-performance",
        icon: "BarChart3",
        permission: "supplier:read",
        permissionLabel: "供应商绩效与IPO核查"
      },
      {
        name: "采购比价与价格公允性",
        path: "/procurement-price-fairness",
        icon: "Coins",
        permission: "purchase:read",
        permissionLabel: "采购比价公允性"
      },
      {
        name: "长交期齐套红绿灯",
        path: "/long-lead-kit",
        icon: "AlertTriangle",
        permission: "purchase:read",
        permissionLabel: "长交期齐套红绿灯"
      },
      {
        name: "物料中心",
        path: "/procurement/material-center",
        icon: "Layers",
        permissionAny: ["bom:read", "material:read", "material:demand:read"],
        permissionLabel: "物料中心"
      },
      {
        name: "采购分析中心",
        path: "/procurement/analysis-center",
        icon: "BarChart3",
        permissionAny: ["material:analysis:read", "purchase:read", "purchase:analysis:read"],
        permissionLabel: "采购分析中心"
      }
    ]
  },
  // 9. 生产管理
  {
    label: "生产管理",
    items: [
      {
        name: "异常中心",
        path: "/production/exception-center",
        icon: "AlertCircle",
        permissionAny: ["issue:read", "production:exception:read"],
        permissionLabel: "异常中心"
      },
      { name: "生产看板", path: "/production-board", icon: "Kanban", permission: "production:board:read", permissionLabel: "生产看板" },
      { name: "产能分析", path: "/production/capacity-analysis", icon: "BarChart3", permission: "production:board:read", permissionLabel: "产能分析" },
      {
        name: "工程师产能负荷工作台",
        path: "/resources/capacity-load",
        icon: "Activity",
        permission: "capacity_load:read",
        permissionLabel: "工程师产能负荷与防冲突"
      },
      {
        name: "生产执行中心",
        path: "/production/execution-center",
        icon: "ClipboardList",
        permissionAny: ["workorder:read", "dispatch:read", "production:plan:read"],
        permissionLabel: "生产执行中心"
      },
      {
        name: "装配中心",
        path: "/production/assembly-center",
        icon: "Wrench",
        permissionAny: ["assembly:task:read", "production:board:read"],
        permissionLabel: "装配中心"
      },
      {
        name: "装配发运闭环",
        path: "/production/assembly-shipping",
        icon: "Truck",
        permissionAny: ["production:assembly:read", "production:shipment:read"],
        permissionLabel: "装配发运闭环"
      },
      { name: "领料管理", path: "/material-requisitions", icon: "Package", permission: "material:requisition:read", permissionLabel: "领料管理" },
      {
        name: "现场资源",
        path: "/production/resource-center",
        icon: "Building2",
        permissionAny: ["workshop:read", "worker:read"],
        permissionLabel: "现场资源"
      },
      { name: "外协订单", path: "/outsourcing-orders", icon: "Truck", permission: "outsourcing:read", permissionLabel: "外协订单" },
      { name: "外协闭环", path: "/outsourcing-closed-loop", icon: "Workflow", permission: "outsourcing:read", permissionLabel: "外协闭环" },
      {
        name: "外协机加与IQC绩效",
        path: "/supply-chain/outsourcing-iqc",
        icon: "Gauge",
        permission: "outsourcing:read",
        permissionLabel: "外协机加与IQC绩效",
      },
      { name: "发货管理", path: "/pmc/delivery-orders", icon: "Truck", permission: "delivery:order:read", permissionLabel: "发货管理" },
      {
        name: "发出商品审计",
        path: "/shipped-goods-audit",
        icon: "ClipboardCheck",
        permission: "shipped_goods_audit:read",
        permissionLabel: "发出商品审计"
      },
      {
        name: "车间材料成本",
        path: "/production/workshop-material-cost",
        icon: "Package",
        permission: "workshop_material:read",
        permissionLabel: "车间材料成本"
      },
      {
        name: "跨项目调拨与退料冲回",
        path: "/cross-project-transfers",
        icon: "PackageMinus",
        permission: "inventory:view",
        permissionLabel: "跨项目调拨与退料冲回"
      }
    ]
  },
  // 10. 客服验收
  {
    label: "客服验收",
    items: [
      {
        name: "服务中心",
        path: "/service/center",
        icon: "FileText",
        permissionAny: ["service:read"],
        permissionLabel: "服务中心"
      },
      {
        name: "质保备件盈利工作台",
        path: "/service/warranty-spare-parts",
        icon: "ShieldCheck",
        permission: "warranty_spare:read",
        permissionLabel: "质保边界与售后备件盈利"
      },
      {
        name: "交付验收中心",
        path: "/delivery/acceptance-center",
        icon: "ClipboardList",
        permissionAny: ["acceptance:read", "installation_dispatch:read"],
        permissionLabel: "交付验收中心"
      },
      {
        name: "验收合规存证",
        path: "/quality/acceptance-compliance",
        icon: "ShieldCheck",
        permissionAny: ["acceptance:read", "acceptance:manage"],
        permissionLabel: "验收合规存证"
      },
      {
        name: "FAT/SAT调试点检",
        path: "/quality/fat-sat-checklist",
        icon: "ClipboardCheck",
        permission: "fat_sat_checklist:read",
        permissionLabel: "FAT/SAT调试点检"
      },
      {
        name: "验收止损闭环",
        path: "/quality/acceptance-loss",
        icon: "AlertTriangle",
        permission: "acceptance_loss:read",
        permissionLabel: "验收止损闭环"
      }
    ]
  },
  // 11. 财务管理
  {
    label: "财务分析",
    items: [
      {
        name: "成本中心",
        path: "/finance/cost-center",
        icon: "Calculator",
        permission: "cost:accounting:read",
        permissionLabel: "成本中心"
      },
      { name: "人工月结", path: "/finance/payroll-cost", icon: "Calculator", permission: "hr:read_sensitive", permissionAll: ["hr:read_sensitive"], permissionAny: ["cost:manage","finance:report:read"], permissionLabel: "人工月结" },
      { name: "三单匹配", path: "/finance/ap-three-way-match", icon: "ClipboardCheck", permission: "ap_three_way_match:read", permissionLabel: "采购三单匹配" },
      {
        name: "毛利成本红线看板",
        path: "/finance/margin-cost-redline",
        icon: "AlertTriangle",
        permissionAny: ["cost:read", "cost:accounting:read", "finance:report:read"],
        permissionLabel: "毛利成本红线看板"
      },
      {
        name: "IPO审计证据中心",
        path: "/ipo-audit-evidence",
        icon: "FileSearch",
        permission: "ipo_audit:read",
        permissionLabel: "IPO审计证据中心"
      },
      {
        name: "AI文档识别及证据关联",
        path: "/finance/ai-evidence",
        icon: "FileSearch",
        permission: "finance:ai_evidence:read",
        permissionLabel: "AI文档识别及证据关联"
      },
      { name: "存货库龄与跌价准备", path: "/finance/inventory-aging-impairment", icon: "Package", permission: "inventory:view", permissionLabel: "存货库龄与跌价准备" },
      {
        name: "IPO存货账实核查",
        path: "/finance/inventory-compliance",
        icon: "PackageSearch",
        permission: "finance:inventory_compliance:read",
        permissionLabel: "IPO存货账实核查"
      },
      {
        name: "客户信用与应收账龄",
        path: "/finance/credit-aging-provision",
        icon: "CreditCard",
        permission: "finance:read",
        permissionLabel: "客户信用与应收账龄"
      },
      {
        name: "现金流风险看板",
        path: "/finance/cashflow-risk",
        icon: "Coins",
        permission: "cashflow_risk:read",
        permissionLabel: "现金流风险看板"
      },
      {
        name: "发行人IPO合规总控台",
        path: "/finance/ipo-workpaper-hub",
        icon: "Shield",
        permission: "finance:ipo_workpaper:read",
        permissionLabel: "发行人IPO合规总控台"
      },
      { name: "全面预算中心", path: "/finance/enterprise-budget", icon: "DollarSign", permission: "enterprise_budget:read", permissionLabel: "全面预算中心" },
      { name: "工时成本研发归集", path: "/finance/timesheet-cost-rd-bridge", icon: "Calculator", permission: "cost:manage", permissionLabel: "工时成本与研发归集联动" },
      {
        name: "设备校准与研发折旧分摊",
        path: "/finance/equipment-calibration-depreciation",
        icon: "Calculator",
        permission: "equipment_calibration:read",
        permissionLabel: "设备校准与研发折旧分摊"
      },
      { name: "月度关账", path: "/period-closing", icon: "Lock", permission: "period_closing:read", permissionLabel: "月度财务关账" },
      { name: "财务凭证导出", path: "/finance/voucher-export", icon: "FileText", permission: "finance_voucher:read", permissionLabel: "财务凭证导出" },
      {
        name: "凭证外部证据勾稽",
        path: "/finance/voucher-evidence",
        icon: "ShieldAlert",
        permission: "finance:voucher_evidence:read",
        permissionLabel: "凭证外部证据勾稽"
      },
      {
        name: "ERP数据接口与清洗",
        path: "/finance/erp-connector",
        icon: "Database",
        permission: "finance:erp_connector:read",
        permissionLabel: "ERP数据接口与清洗"
      },
      {
        name: "IPO收入确认合规",
        path: "/finance/revenue-compliance",
        icon: "FileCheck",
        permission: "finance:revenue_compliance:read",
        permissionLabel: "IPO收入确认合规"
      },
      { name: "飞书消息通知", path: "/integrations/feishu", icon: "MessageSquare", permission: "feishu:config", permissionLabel: "飞书消息通知" },
      { name: "项目利润统一口径", path: "/finance/project-profit-accounting", icon: "BarChart3", permission: "finance:report:read", permissionLabel: "项目利润统一口径" },
      { name: "毛利瀑布穿透", path: "/finance/margin-waterfall", icon: "TrendingDown", permission: "finance:margin_waterfall:read", permissionLabel: "毛利瀑布穿透与终验复盘" },
      {
        name: "经销商/贸易IPO内控",
        path: "/finance/distributor-trade-control",
        icon: "ShieldCheck",
        permission: "distributor_trade:read",
        permissionLabel: "经销商/贸易IPO内控"
      },
      { name: "ITGC与集团合并", path: "/finance/itgc-group-consolidation", icon: "Shield", permission: "finance:report:read", permissionLabel: "ITGC与集团合并" },
      {
        name: "固定资产全生命周期",
        path: "/finance/fixed-asset-lifecycle",
        icon: "Building2",
        permission: "fixed_asset_lifecycle:read",
        permissionLabel: "固定资产全生命周期"
      },
      {
        name: "关联方管控",
        path: "/finance/related-party-control",
        icon: "Shield",
        permission: "related_party:read",
        permissionAny: ["related_party:read", "related_party:write", "finance:report:read"],
        permissionLabel: "关联方管控"
      },
      { name: "付款审批", path: "/payment-approval", icon: "ClipboardCheck", permission: "payment:approve", permissionLabel: "付款审批" },
      { name: "项目结算", path: "/settlement", icon: "FileText", permission: "settlement:read", permissionLabel: "项目结算" },
      { name: "财务报表", path: "/financial-reports", icon: "BarChart3", permission: "finance:report:read", permissionLabel: "财务报表" },
      { name: "多币种", path: "/multi-currency", icon: "Coins", permission: "finance:read", permissionLabel: "多币种管理" }
    ],
    roles: ["finance", "accounting", "财务", "会计", "admin", "super_admin"]
  },
  // 12. 人力资源
  {
    label: "人力资源",
    items: [
      {
        name: "绩效中心",
        path: "/hr/performance-center",
        icon: "TrendingUp",
        permissionAny: [
          "performance:manage",
          "evaluation:config:manage",
          "performance:loop:config",
          "performance:goal:read",
          "performance:coaching:read",
          "performance:distribution:manage",
          "performance:interview:read",
          "performance:pip:manage",
        ],
        permissionLabel: "绩效中心"
      },
      { name: "资质管理", path: "/qualifications", icon: "Award", permission: "qualification:read", permissionLabel: "资质管理" },
      {
        name: "人才匹配中心",
        path: "/hr/talent-matching-center",
        icon: "Layers",
        permissionAny: ["staff:tag:manage", "staff:profile:read", "staff:need:read", "staff:match:read"],
        permissionLabel: "人才匹配中心"
      }
    ]
  },
  // 13. 个人中心
  {
    label: "个人中心",
    items: [
      { name: "工时填报", path: "/timesheet", icon: "Clock" },
      { name: "我的绩效", path: "/personal/my-performance", icon: "TrendingUp" },
      { name: "绩效评价", path: "/evaluation-tasks", icon: "ListTodo", permission: "evaluation:task:read", permissionLabel: "绩效评价" },
      { name: "工程师绩效", path: "/engineer-performance", icon: "Gauge", permission: "performance:engineer:read", permissionLabel: "工程师绩效" },
      { name: "工程师协作", path: "/engineer-performance/collaboration", icon: "Users", permission: "engineer:collaboration:read", permissionLabel: "工程师协作" },
      { name: "个人设置", path: "/settings", icon: "Settings" }
    ]
  },
  // 14. 系统管理
  {
    label: "系统管理",
    items: [
      {
        name: "模板中心",
        path: "/system/template-center",
        icon: "Layers",
        permission: "system:template:manage",
        permissionLabel: "模板中心"
      },
      {
        name: "账号权限中心",
        path: "/system/account-permission-center",
        icon: "Users",
        permissionAny: ["USER_VIEW", "ROLE_VIEW"],
        permissionLabel: "账号权限中心"
      },
      {
        name: "组织架构中心",
        path: "/system/organization-center",
        icon: "Building2",
        permissionAny: ["system:org:manage", "system:position:manage"],
        permissionLabel: "组织架构中心"
      },
      { name: "定时任务", path: "/scheduler-monitoring", icon: "Activity", permission: "system:scheduler:read", permissionLabel: "定时任务" },
      { name: "审计日志", path: "/audit-logs", icon: "FileText", permission: "AUDIT_VIEW", permissionLabel: "审计日志" },
      {
        name: "SOD权限复核",
        path: "/system/sod-access-review",
        icon: "Shield",
        permission: "sod:read",
        permissionLabel: "SOD权限复核"
      },
      {
        name: "外部审计访问授权",
        path: "/system/external-audit-access",
        icon: "ShieldCheck",
        permission: "system:external_audit:read",
        permissionLabel: "外部审计访问授权"
      },
      { name: "数据导入导出", path: "/data-import-export", icon: "Archive", permission: "system:data:manage", permissionLabel: "数据导入导出" }
    ],
    roles: ["admin", "super_admin"]
  }
];
