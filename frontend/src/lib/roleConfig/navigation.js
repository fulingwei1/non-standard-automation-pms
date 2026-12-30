/**
 * 角色导航配置
 * 根据角色返回对应的导航菜单
 */

const PERSONAL_CENTER = {
  label: "个人中心",
  items: [
    { name: "通知中心", path: "/notifications", icon: "Bell" },
    { name: "我的绩效", path: "/personal/my-performance", icon: "TrendingUp" },
    { name: "绩效评价", path: "/evaluation-tasks", icon: "ListTodo" },
    { name: "知识管理", path: "/knowledge-base", icon: "BookOpen" },
    { name: "个人设置", path: "/settings", icon: "Settings" },
  ],
};

const APPROVAL_MONITOR = {
  label: "审批与监控",
  items: [
    { name: "审批中心", path: "/approvals", icon: "ClipboardCheck" },
    { name: "预警中心", path: "/alerts", icon: "AlertTriangle" },
  ],
};

/**
 * 专属角色导航配置表
 */
export const ROLE_NAV_CONFIGS = {
  chairman: [
    {
      label: "战略决策",
      items: [
        {
          name: "老板/PMO异常总览",
          path: "/workbench/executive",
          icon: "Gauge",
          workbenchKey: "executive",
          permission: "workbench:executive",
          hideWhenDenied: true,
        },
        { name: "战略分析", path: "/strategy/analysis", icon: "Target" },
      ],
    },
    {
      label: "全面监控",
      items: [
        { name: "项目管理中心", path: "/project/management-center", icon: "Briefcase" },
        { name: "项目驾驶舱", path: "/project/management-center?tab=dashboard", icon: "Gauge" },
        { name: "运营大屏", path: "/operation", icon: "BarChart3" },
      ],
    },
    {
      label: "人员管理",
      items: [
        { name: "工程师绩效排名", path: "/engineer-performance/ranking", icon: "TrendingUp" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  gm: [
    {
      label: "经营管理",
      items: [
        {
          name: "老板/PMO异常总览",
          path: "/workbench/executive",
          icon: "Gauge",
          workbenchKey: "executive",
          permission: "workbench:executive",
          hideWhenDenied: true,
        },
        { name: "运营大屏", path: "/operation", icon: "BarChart3" },
      ],
    },
    {
      label: "项目管理",
      items: [
        { name: "项目管理中心", path: "/project/management-center", icon: "Briefcase" },
        { name: "项目驾驶舱", path: "/project/management-center?tab=dashboard", icon: "Gauge" },
        { name: "计划资源", path: "/project/management-center?tab=planning", icon: "GitBranch" },
      ],
    },
    {
      label: "人员管理",
      items: [
        { name: "工程师绩效排名", path: "/engineer-performance/ranking", icon: "TrendingUp" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  VP: [
    {
      label: "经营管理",
      items: [
        {
          name: "老板/PMO异常总览",
          path: "/workbench/executive",
          icon: "Gauge",
          workbenchKey: "executive",
          permission: "workbench:executive",
          hideWhenDenied: true,
        },
        { name: "运营大屏", path: "/operation", icon: "BarChart3" },
      ],
    },
    {
      label: "项目管理",
      items: [
        { name: "项目管理中心", path: "/project/management-center", icon: "Briefcase" },
        { name: "项目驾驶舱", path: "/project/management-center?tab=dashboard", icon: "Gauge" },
        { name: "计划资源", path: "/project/management-center?tab=planning", icon: "GitBranch" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  vp: null, // alias → VP
  vice_chairman: null, // alias → chairman
  PMO_DIR: null,
  pmo_dir: null,
  project_dept_manager: null,
  pm: [
    {
      label: "项目经理工作台",
      items: [
        {
          name: "项目经理工作台",
          path: "/workbench/pm",
          icon: "Briefcase",
          workbenchKey: "pm",
          permission: "workbench:pm",
          hideWhenDenied: true,
        },
        { name: "项目管理中心", path: "/project/management-center", icon: "Layers" },
        { name: "OTD 风险看板", path: "/otd/dashboard", icon: "ShieldCheck" },
        { name: "交付验收中心", path: "/delivery/acceptance-center", icon: "ClipboardList" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  pmc: null, // alias → pm
  PM: null,
  PMC: null,
  sales_director: [
    {
      label: "团队管理",
      items: [
        {
          name: "销售总监工作台",
          path: "/workstation/sales",
          icon: "LayoutDashboard",
        },
        { name: "销售团队管理", path: "/sales/team", icon: "Users" },
        { name: "销售目标", path: "/sales/targets", icon: "Target" },
      ],
    },
    {
      label: "销售监控",
      items: [
        { name: "销售统计", path: "/sales/statistics", icon: "BarChart3" },
        { name: "销售漏斗", path: "/sales/funnel", icon: "Target" },
        { name: "CPQ配置报价", path: "/sales/cpq", icon: "Calculator" },
        { name: "客户管理", path: "/sales/customers", icon: "Building2" },
        { name: "商机看板", path: "/opportunities", icon: "Target" },
      ],
    },
    APPROVAL_MONITOR,
    {
      label: "项目跟踪",
      items: [
        { name: "项目管理中心", path: "/project/management-center", icon: "Briefcase" },
        { name: "项目进度", path: "/project/management-center?tab=tracking", icon: "Calendar" },
      ],
    },
    PERSONAL_CENTER,
  ],
  sales_manager: [
    {
      label: "销售工作",
      items: [
        {
          name: "销售工作台",
          path: "/workstation/sales",
          icon: "LayoutDashboard",
        },
        { name: "客户管理", path: "/sales/customers", icon: "Building2" },
        { name: "商机管理", path: "/sales/opportunities", icon: "Target" },
      ],
    },
    {
      label: "销售业务",
      items: [
        { name: "线索评估", path: "/lead-assessment", icon: "Target" },
        { name: "报价管理", path: "/sales/quotes", icon: "Calculator" },
        { name: "毛利率预警", path: "/sales/margin-alerts", icon: "AlertTriangle" },
        { name: "CPQ配置报价", path: "/sales/cpq", icon: "Calculator" },
        { name: "合同管理", path: "/sales/contracts", icon: "FileCheck" },
        { name: "回款跟踪", path: "/payments", icon: "CreditCard" },
        { name: "应收账款", path: "/sales/receivables", icon: "CreditCard" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  // 采购
  procurement: [
    {
      label: "采购工作台",
      items: [
        { name: "采购工作站", path: "/workstation/procurement", icon: "LayoutDashboard" },
        { name: "采购订单", path: "/procurement/orders", icon: "ShoppingCart" },
        { name: "供应商管理", path: "/procurement/suppliers", icon: "Building2" },
        { name: "物料中心", path: "/procurement/material-center", icon: "Package" },
        { name: "长交期齐套", path: "/long-lead-kit", icon: "AlertTriangle" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  procurement_manager: null,
  procurement_engineer: null,
  buyer: null,
  PU: null,
  PU_MGR: null,
  // 制造 / 生产
  manufacturing_director: [
    {
      label: "生产制造",
      items: [
        { name: "生产工作台", path: "/workstation/production", icon: "LayoutDashboard" },
        { name: "生产看板", path: "/production/board", icon: "Factory" },
        { name: "缺料看板", path: "/shortage/dashboard", icon: "Package" },
        { name: "装配套件", path: "/assembly-kit", icon: "Boxes" },
        { name: "外协管理", path: "/outsourcing", icon: "Truck" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  manufacturing_dir: null,
  production_manager: null,
  production_mgr: null,
  PRODUCTION_MGR: null,
  MANUFACTURING_DIR: null,
  assembler: [
    {
      label: "生产作业",
      items: [
        { name: "生产工作台", path: "/workstation/production", icon: "LayoutDashboard" },
        { name: "生产看板", path: "/production/board", icon: "Factory" },
        { name: "缺料看板", path: "/shortage/dashboard", icon: "Package" },
        { name: "工时填报", path: "/timesheet", icon: "Clock" },
      ],
    },
    PERSONAL_CENTER,
  ],
  // 客服 / 售后
  customer_service: [
    {
      label: "售后服务",
      items: [
        { name: "售后工作台", path: "/workstation/service", icon: "LayoutDashboard" },
        { name: "服务工单", path: "/service/tickets", icon: "Headset" },
        {
          name: "质保备件盈利",
          path: "/service/warranty-spare-parts",
          icon: "ShieldCheck",
          permission: "warranty_spare:read",
        },
        { name: "ITR 管理", path: "/itr", icon: "Wrench" },
        { name: "知识库", path: "/knowledge-base", icon: "BookOpen" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  customer_service_engineer: null,
  customer_service_manager: null,
  customer_service_mgr: null,
  CUSTOMER_SERVICE: null,
  CUSTOMER_SERVICE_MGR: null,
  // 财务
  finance: [
    {
      label: "财务管理",
      items: [
        { name: "财务工作台", path: "/workstation/management", icon: "LayoutDashboard" },
        { name: "成本毛利", path: "/project/management-center?tab=cost", icon: "CreditCard" },
        { name: "毛利成本红线", path: "/finance/margin-cost-redline", icon: "AlertTriangle" },
        { name: "现金流风险看板", path: "/finance/cashflow-risk", icon: "Coins", permission: "cashflow_risk:read" },
        { name: "凭证外部证据勾稽", path: "/finance/voucher-evidence", icon: "ShieldAlert", permission: "finance:voucher_evidence:read" },
        { name: "ERP数据接口与清洗", path: "/finance/erp-connector", icon: "Database", permission: "finance:erp_connector:read" },
        { name: "IPO收入确认合规", path: "/finance/revenue-compliance", icon: "FileCheck", permission: "finance:revenue_compliance:read" },
        { name: "IPO存货账实核查", path: "/finance/inventory-compliance", icon: "PackageSearch", permission: "finance:inventory_compliance:read" },
        {
          name: "发行人IPO合规总控台",
          path: "/finance/ipo-workpaper-hub",
          icon: "Shield",
          permission: "finance:ipo_workpaper:read",
        },
        { name: "回款跟踪", path: "/payments", icon: "Wallet" },
        { name: "企业预算中心", path: "/enterprise-budget-center", icon: "PieChart" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  finance_manager: null,
  FI: null,
  CFO: null,
  FINANCE: null,
  FINANCE_MANAGER: null,
  // 研发工程师
  rd_engineer: [
    {
      label: "研发工程师工作台",
      items: [
        {
          name: "研发工程师工作台",
          path: "/workbench/engineer",
          icon: "Cpu",
          workbenchKey: "engineer",
          permission: "workbench:engineer",
          hideWhenDenied: true,
        },
        { name: "ECN中心", path: "/change-management/ecn-center", icon: "FileText" },
        { name: "技术评审", path: "/technical-reviews", icon: "FileCheck" },
        { name: "BOM 管理", path: "/bom", icon: "Package" },
        { name: "工时填报", path: "/timesheet", icon: "Clock" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
  me_engineer: null,
  ee_engineer: null,
  sw_engineer: null,
  te_engineer: null,
  ME: null,
  EE: null,
  SW: null,
  DEBUG: null,
  ENGINEER: null,
  me_leader: null,
  ee_leader: null,
  te_leader: null,
  tech_dev_manager: null,
  me_dept_manager: null,
  ee_dept_manager: null,
  te_dept_manager: null,
  hr_manager: [
    {
      label: "人力资源",
      items: [
        {
          name: "人事工作台",
          path: "/hr-dashboard",
          icon: "LayoutDashboard",
        },
        { name: "人员管理", path: "/employees", icon: "Users" },
        { name: "绩效管理", path: "/performance", icon: "Award" },
      ],
    },
    PERSONAL_CENTER,
  ],
  default_user: [
    {
      label: "概览",
      items: [
        { name: "工作台", path: "/workstation", icon: "LayoutDashboard" },
        { name: "运营大屏", path: "/operation", icon: "BarChart3" },
      ],
    },
    {
      label: "项目管理",
      items: [
        { name: "项目管理中心", path: "/project/management-center", icon: "Briefcase" },
        { name: "计划资源", path: "/project/management-center?tab=planning", icon: "GitBranch" },
        { name: "任务中心", path: "/project/management-center?tab=tasks", icon: "ListTodo" },
      ],
    },
    APPROVAL_MONITOR,
    PERSONAL_CENTER,
  ],
};

/** 角色别名 → 主配置键 */
const ROLE_NAV_ALIASES = {
  vp: "VP",
  vice_chairman: "chairman",
  VICE_CHAIRMAN: "chairman",
  CHAIRMAN: "chairman",
  GM: "gm",
  PMO_DIR: "gm",
  pmo_dir: "gm",
  PMO_DIRECTOR: "gm",
  pmo_director: "gm",
  project_dept_manager: "gm",
  PROJECT_DEPT_MANAGER: "gm",
  PM: "pm",
  PMC: "pmc",
  pmc: "pm",
  procurement_manager: "procurement",
  procurement_engineer: "procurement",
  buyer: "procurement",
  PU: "procurement",
  PU_MGR: "procurement",
  manufacturing_dir: "manufacturing_director",
  MANUFACTURING_DIR: "manufacturing_director",
  production_manager: "manufacturing_director",
  production_mgr: "manufacturing_director",
  PRODUCTION_MGR: "manufacturing_director",
  production_director: "manufacturing_director",
  assembler_mechanic: "assembler",
  assembler_electrician: "assembler",
  customer_service_engineer: "customer_service",
  customer_service_manager: "customer_service",
  customer_service_mgr: "customer_service",
  CUSTOMER_SERVICE: "customer_service",
  CUSTOMER_SERVICE_MGR: "customer_service",
  finance_manager: "finance",
  FI: "finance",
  CFO: "finance",
  FINANCE: "finance",
  FINANCE_MANAGER: "finance",
  me_engineer: "rd_engineer",
  ee_engineer: "rd_engineer",
  sw_engineer: "rd_engineer",
  te_engineer: "rd_engineer",
  ME: "rd_engineer",
  EE: "rd_engineer",
  SW: "rd_engineer",
  DEBUG: "rd_engineer",
  ENGINEER: "rd_engineer",
  me_leader: "rd_engineer",
  ee_leader: "rd_engineer",
  te_leader: "rd_engineer",
  tech_dev_manager: "rd_engineer",
  me_dept_manager: "rd_engineer",
  ee_dept_manager: "rd_engineer",
  te_dept_manager: "rd_engineer",
  ME_ENGINEER: "rd_engineer",
  EE_ENGINEER: "rd_engineer",
  SW_ENGINEER: "rd_engineer",
  TE_ENGINEER: "rd_engineer",
  RD_ENGINEER: "rd_engineer",
  HR_MGR: "hr_manager",
  hr_mgr: "hr_manager",
  SALES_DIR: "sales_director",
  SA: "sales_manager",
  sales: "sales_manager",
};

function resolveNavKey(role) {
  if (!role) return null;
  if (ROLE_NAV_CONFIGS[role] && Array.isArray(ROLE_NAV_CONFIGS[role])) {
    return role;
  }
  const alias = ROLE_NAV_ALIASES[role];
  if (alias && Array.isArray(ROLE_NAV_CONFIGS[alias])) {
    return alias;
  }
  return null;
}

/**
 * 是否存在专属导航（非 default_user）
 */
export function hasDedicatedNav(role) {
  return Boolean(resolveNavKey(role));
}

/**
 * 获取角色的默认导航菜单
 * @param {string} role 角色代码
 * @returns {array} 导航组配置
 */
export function getNavForRole(role) {
  const key = resolveNavKey(role);
  if (key) {
    return ROLE_NAV_CONFIGS[key];
  }
  return ROLE_NAV_CONFIGS.default_user;
}
