# -*- coding: utf-8 -*-
"""
API权限数据初始化 - 内嵌版本

不依赖外部SQL文件，直接在代码中定义权限数据
确保幂等性，可重复执行
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.permission_codes import canonicalize_permission_code, get_equivalent_permission_codes
from app.models.user import ApiPermission, Role, RoleApiPermission

logger = logging.getLogger(__name__)


def _get_existing_permission(db: Session, perm_code: str) -> ApiPermission | None:
    """按新旧口径查找已存在权限。"""
    normalized_code = canonicalize_permission_code(perm_code)

    existing = db.query(ApiPermission).filter(ApiPermission.perm_code == normalized_code).first()
    if existing:
        return existing

    legacy_codes = [
        code for code in get_equivalent_permission_codes(normalized_code) if code != normalized_code
    ]
    if not legacy_codes:
        return None

    return db.query(ApiPermission).filter(ApiPermission.perm_code.in_(legacy_codes)).first()

# 定义所有API权限
API_PERMISSIONS = [
    {
        "perm_code": "user:read",
        "perm_name": "查看用户",
        "module": "USER",
        "action": "VIEW",
    },
    {
        "perm_code": "user:create",
        "perm_name": "创建用户",
        "module": "USER",
        "action": "CREATE",
    },
    {
        "perm_code": "user:update",
        "perm_name": "编辑用户",
        "module": "USER",
        "action": "UPDATE",
    },
    {
        "perm_code": "user:delete",
        "perm_name": "删除用户",
        "module": "USER",
        "action": "DELETE",
    },
    {
        "perm_code": "role:read",
        "perm_name": "查看角色",
        "module": "ROLE",
        "action": "VIEW",
    },
    {
        "perm_code": "role:create",
        "perm_name": "创建角色",
        "module": "ROLE",
        "action": "CREATE",
    },
    {
        "perm_code": "role:update",
        "perm_name": "编辑角色",
        "module": "ROLE",
        "action": "UPDATE",
    },
    {
        "perm_code": "role:delete",
        "perm_name": "删除角色",
        "module": "ROLE",
        "action": "DELETE",
    },
    {
        "perm_code": "role:assign",
        "perm_name": "分配角色",
        "module": "ROLE",
        "action": "EDIT",
    },
    {
        "perm_code": "permission:read",
        "perm_name": "查看权限",
        "module": "PERMISSION",
        "action": "VIEW",
    },
    {
        "perm_code": "permission:update",
        "perm_name": "修改权限",
        "module": "PERMISSION",
        "action": "UPDATE",
    },
    {
        "perm_code": "project:read",
        "perm_name": "查看项目",
        "module": "PROJECT",
        "action": "VIEW",
    },
    {
        "perm_code": "project:create",
        "perm_name": "创建项目",
        "module": "PROJECT",
        "action": "CREATE",
    },
    {
        "perm_code": "project:update",
        "perm_name": "编辑项目",
        "module": "PROJECT",
        "action": "UPDATE",
    },
    {
        "perm_code": "project:delete",
        "perm_name": "删除项目",
        "module": "PROJECT",
        "action": "DELETE",
    },
    {
        "perm_code": "opportunity:read",
        "perm_name": "查看商机",
        "module": "OPPORTUNITY",
        "action": "VIEW",
    },
    {
        "perm_code": "opportunity:create",
        "perm_name": "创建商机",
        "module": "OPPORTUNITY",
        "action": "CREATE",
    },
    {
        "perm_code": "opportunity:update",
        "perm_name": "编辑商机",
        "module": "OPPORTUNITY",
        "action": "UPDATE",
    },
    {
        "perm_code": "opportunity:delete",
        "perm_name": "删除商机",
        "module": "OPPORTUNITY",
        "action": "DELETE",
    },
    {
        "perm_code": "contract:read",
        "perm_name": "查看合同",
        "module": "CONTRACT",
        "action": "VIEW",
    },
    {
        "perm_code": "contract:create",
        "perm_name": "创建合同",
        "module": "CONTRACT",
        "action": "CREATE",
    },
    {
        "perm_code": "contract:update",
        "perm_name": "编辑合同",
        "module": "CONTRACT",
        "action": "UPDATE",
    },
    {
        "perm_code": "contract:delete",
        "perm_name": "删除合同",
        "module": "CONTRACT",
        "action": "DELETE",
    },
    {
        "perm_code": "contract:approve",
        "perm_name": "审批合同",
        "module": "CONTRACT",
        "action": "APPROVE",
    },
    {
        "perm_code": "contract:sign",
        "perm_name": "签订合同",
        "module": "CONTRACT",
        "action": "SIGN",
    },
    {
        "perm_code": "contract:export",
        "perm_name": "导出合同",
        "module": "CONTRACT",
        "action": "EXPORT",
    },
    {
        "perm_code": "task:read",
        "perm_name": "查看任务",
        "module": "TASK",
        "action": "VIEW",
    },
    {
        "perm_code": "task:create",
        "perm_name": "创建任务",
        "module": "TASK",
        "action": "CREATE",
    },
    {
        "perm_code": "task:update",
        "perm_name": "编辑任务",
        "module": "TASK",
        "action": "UPDATE",
    },
    {
        "perm_code": "task:delete",
        "perm_name": "删除任务",
        "module": "TASK",
        "action": "DELETE",
    },
    {
        "perm_code": "task_center:read",
        "perm_name": "查看任务中心",
        "module": "TASK_CENTER",
        "action": "VIEW",
    },
    {
        "perm_code": "task_center:create",
        "perm_name": "创建任务中心任务",
        "module": "TASK_CENTER",
        "action": "CREATE",
    },
    {
        "perm_code": "task_center:update",
        "perm_name": "编辑任务中心任务",
        "module": "TASK_CENTER",
        "action": "UPDATE",
    },
    {
        "perm_code": "task_center:assign",
        "perm_name": "分配任务中心任务",
        "module": "TASK_CENTER",
        "action": "EDIT",
    },
    {
        "perm_code": "warehouse:view",
        "perm_name": "查看仓库",
        "module": "WAREHOUSE",
        "action": "VIEW",
    },
    {
        "perm_code": "warehouse:create",
        "perm_name": "创建库位",
        "module": "WAREHOUSE",
        "action": "CREATE",
    },
    {
        "perm_code": "warehouse:update",
        "perm_name": "编辑库位",
        "module": "WAREHOUSE",
        "action": "UPDATE",
    },
    {
        "perm_code": "warehouse:delete",
        "perm_name": "删除库位",
        "module": "WAREHOUSE",
        "action": "DELETE",
    },
    {
        "perm_code": "inventory:view",
        "perm_name": "查看库存",
        "module": "INVENTORY",
        "action": "VIEW",
    },
    {
        "perm_code": "inventory:create",
        "perm_name": "创建出入库单",
        "module": "INVENTORY",
        "action": "CREATE",
    },
    {
        "perm_code": "inventory:update",
        "perm_name": "更新出入库状态",
        "module": "INVENTORY",
        "action": "UPDATE",
    },
    {
        "perm_code": "inventory:count",
        "perm_name": "盘点操作",
        "module": "INVENTORY",
        "action": "EDIT",
    },
    {
        "perm_code": "finance:read",
        "perm_name": "查看财务",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:create",
        "perm_name": "创建财务记录",
        "module": "FINANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "finance:update",
        "perm_name": "编辑财务",
        "module": "FINANCE",
        "action": "UPDATE",
    },
    {
        "perm_code": "finance:delete",
        "perm_name": "删除财务记录",
        "module": "FINANCE",
        "action": "DELETE",
    },
    {
        "perm_code": "finance:margin_waterfall:read",
        "perm_name": "查看毛利瀑布穿透",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:ipo_workpaper:read",
        "perm_name": "查看IPO四大循环迎检底稿",
        "module": "FINANCE",
        "action": "READ",
    },
    {
        "perm_code": "finance:ipo_workpaper:write",
        "perm_name": "管理IPO合规整改台账",
        "module": "FINANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "finance:ipo_workpaper:export",
        "perm_name": "导出IPO四大循环迎检底稿包",
        "module": "FINANCE",
        "action": "EXPORT",
    },
    {
        "perm_code": "finance:inventory_compliance:read",
        "perm_name": "查看IPO存货账实核查",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:inventory_compliance:write",
        "perm_name": "维护IPO存货账实核查",
        "module": "FINANCE",
        "action": "UPDATE",
    },
    {
        "perm_code": "project:post_mortem:read",
        "perm_name": "查看项目复盘报告",
        "module": "PROJECT",
        "action": "VIEW",
    },
    {
        "perm_code": "project:post_mortem:write",
        "perm_name": "编写项目复盘报告",
        "module": "PROJECT",
        "action": "EDIT",
    },
    {
        "perm_code": "project:post_mortem:approve",
        "perm_name": "定稿项目复盘报告",
        "module": "PROJECT",
        "action": "APPROVE",
    },
    {
        "perm_code": "cost:read",
        "perm_name": "查看成本",
        "module": "COST",
        "action": "READ",
    },
    {
        "perm_code": "cost:accounting:read",
        "perm_name": "成本核算只读",
        "module": "COST",
        "action": "READ",
    },
    {
        "perm_code": "budget:read",
        "perm_name": "查看预算",
        "module": "BUDGET",
        "action": "VIEW",
    },
    {
        "perm_code": "budget:create",
        "perm_name": "创建预算",
        "module": "BUDGET",
        "action": "CREATE",
    },
    {
        "perm_code": "budget:update",
        "perm_name": "更新预算",
        "module": "BUDGET",
        "action": "UPDATE",
    },
    {
        "perm_code": "budget:approve",
        "perm_name": "审批/锁定立项预算",
        "module": "BUDGET",
        "action": "APPROVE",
    },
    {
        "perm_code": "budget:delete",
        "perm_name": "删除预算",
        "module": "BUDGET",
        "action": "DELETE",
    },
    {
        "perm_code": "alert:read",
        "perm_name": "查看预警",
        "module": "ALERT",
        "action": "VIEW",
    },
    {
        "perm_code": "alert:manage",
        "perm_name": "管理预警规则",
        "module": "ALERT",
        "action": "EDIT",
    },
    {
        "perm_code": "margin_alert:read",
        "perm_name": "查看毛利率预警",
        "module": "SALES",
        "action": "READ",
    },
    {
        "perm_code": "margin_alert:config",
        "perm_name": "配置毛利率预警阈值",
        "module": "SALES",
        "action": "EDIT",
    },
    {
        "perm_code": "margin_alert:request",
        "perm_name": "申请低毛利特批",
        "module": "SALES",
        "action": "CREATE",
    },
    {
        "perm_code": "margin_alert:approve",
        "perm_name": "审批毛利率特批",
        "module": "SALES",
        "action": "APPROVE",
    },
    {
        "perm_code": "quote_tier:read",
        "perm_name": "查看多档配置报价",
        "module": "SALES",
        "action": "READ",
    },
    {
        "perm_code": "quote_tier:manage",
        "perm_name": "维护多档配置报价",
        "module": "SALES",
        "action": "EDIT",
    },
    {
        "perm_code": "quote_tier:export",
        "perm_name": "导出客户版多档对比PDF",
        "module": "SALES",
        "action": "EXPORT",
    },
    {
        "perm_code": "quote_tier:export_internal",
        "perm_name": "导出内部评审版多档对比PDF",
        "module": "SALES",
        "action": "EXPORT",
    },
    {
        "perm_code": "presale:agreement:read",
        "perm_name": "查看售前技术协议",
        "module": "PRESALE",
        "action": "READ",
    },
    {
        "perm_code": "presale:agreement:write",
        "perm_name": "拟定/编辑售前技术协议",
        "module": "PRESALE",
        "action": "EDIT",
    },
    {
        "perm_code": "presale:agreement:approve",
        "perm_name": "评审/定稿售前技术协议",
        "module": "PRESALE",
        "action": "APPROVE",
    },
    {
        "perm_code": "presale:contract_draft:read",
        "perm_name": "查看售前商务合同草稿",
        "module": "PRESALE",
        "action": "READ",
    },
    {
        "perm_code": "presale:contract_draft:write",
        "perm_name": "拟定/编辑售前商务合同草稿",
        "module": "PRESALE",
        "action": "EDIT",
    },
    {
        "perm_code": "presale:contract_draft:approve",
        "perm_name": "审批/转正式售前商务合同",
        "module": "PRESALE",
        "action": "APPROVE",
    },
    {
        "perm_code": "cashflow_risk:read",
        "perm_name": "查看回款风控与资金占用",
        "module": "FINANCE",
        "action": "READ",
    },
    {
        "perm_code": "cashflow_risk:calculate",
        "perm_name": "测算资金占用与净毛利",
        "module": "FINANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "cashflow_risk:config",
        "perm_name": "配置回款风控参数",
        "module": "FINANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "cashflow_risk:collect",
        "perm_name": "登记催收跟进",
        "module": "FINANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "cashflow_risk:special_ship_request",
        "perm_name": "申请带欠款特批发货",
        "module": "FINANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "cashflow_risk:special_ship_approve",
        "perm_name": "审批带欠款特批发货",
        "module": "FINANCE",
        "action": "APPROVE",
    },
    {
        "perm_code": "hr:read",
        "perm_name": "查看HR数据",
        "module": "HR",
        "action": "VIEW",
    },
    {
        "perm_code": "hr:create",
        "perm_name": "创建HR数据",
        "module": "HR",
        "action": "CREATE",
    },
    {
        "perm_code": "hr:update",
        "perm_name": "编辑HR数据",
        "module": "HR",
        "action": "UPDATE",
    },
    {
        "perm_code": "hr:approve",
        "perm_name": "审批人事事务",
        "module": "HR",
        "action": "APPROVE",
    },
    {
        "perm_code": "hr:read_sensitive",
        "perm_name": "查看HR敏感数据",
        "module": "HR",
        "action": "VIEW",
    },
    # 飞书通知集成
    {
        "perm_code": "feishu:config",
        "perm_name": "配置飞书消息通知",
        "module": "INTEGRATION",
        "action": "EDIT",
    },
    # 标准财务凭证导出
    {
        "perm_code": "finance_voucher:read",
        "perm_name": "查看财务凭证导出",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance_voucher:config",
        "perm_name": "配置财务凭证科目映射",
        "module": "FINANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "finance_voucher:export",
        "perm_name": "导出财务凭证",
        "module": "FINANCE",
        "action": "EXPORT",
    },
    # 凭证外部证据勾稽与缺证标红
    {
        "perm_code": "finance:voucher_evidence:read",
        "perm_name": "查看凭证外部证据勾稽",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:voucher_evidence:write",
        "perm_name": "维护凭证外部证据与勾稽",
        "module": "FINANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "finance:voucher_evidence:verify",
        "perm_name": "核销/补证/转整改凭证证据红灯",
        "module": "FINANCE",
        "action": "APPROVE",
    },
    # ERP 数据接口及清洗流水线
    {
        "perm_code": "finance:erp_connector:read",
        "perm_name": "查看ERP数据接口与清洗",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:erp_connector:write",
        "perm_name": "配置ERP连接器与主数据映射",
        "module": "FINANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "finance:erp_connector:sync",
        "perm_name": "执行ERP同步与清洗重跑",
        "module": "FINANCE",
        "action": "EXECUTE",
    },
    # 绩效闭环增强
    {
        "perm_code": "performance:loop:config",
        "perm_name": "配置绩效闭环开关",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "performance:goal:read",
        "perm_name": "查看目标对齐",
        "module": "PERFORMANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "performance:goal:write",
        "perm_name": "维护目标对齐",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "performance:coaching:read",
        "perm_name": "查看过程辅导",
        "module": "PERFORMANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "performance:coaching:write",
        "perm_name": "维护过程辅导",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "performance:distribution:manage",
        "perm_name": "管理强制分布校准",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "performance:interview:read",
        "perm_name": "查看绩效面谈",
        "module": "PERFORMANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "performance:interview:write",
        "perm_name": "维护绩效面谈",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    {
        "perm_code": "performance:pip:manage",
        "perm_name": "管理 PIP 改进计划",
        "module": "PERFORMANCE",
        "action": "EDIT",
    },
    # ECN 核心与进阶闭环权限
    {
        "perm_code": "ecn:read",
        "perm_name": "查看ECN",
        "module": "ECN",
        "action": "VIEW",
    },
    {
        "perm_code": "ecn:create",
        "perm_name": "创建ECN",
        "module": "ECN",
        "action": "CREATE",
    },
    {
        "perm_code": "ecn:update",
        "perm_name": "编辑ECN",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:submit",
        "perm_name": "提交ECN",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:approve",
        "perm_name": "审批ECN",
        "module": "ECN",
        "action": "APPROVE",
    },
    {
        "perm_code": "ecn:cancel",
        "perm_name": "取消ECN",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:execute",
        "perm_name": "执行ECN",
        "module": "ECN",
        "action": "EXECUTE",
    },
    {
        "perm_code": "ecn:supplier_notice:read",
        "perm_name": "查看供应商换图签收",
        "module": "ECN",
        "action": "VIEW",
    },
    {
        "perm_code": "ecn:supplier_notice:write",
        "perm_name": "维护供应商换图签收",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:disposition:write",
        "perm_name": "维护旧料处置单",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:expand:read",
        "perm_name": "查看共性缺陷横展",
        "module": "ECN",
        "action": "VIEW",
    },
    {
        "perm_code": "ecn:expand:write",
        "perm_name": "发起共性缺陷横展",
        "module": "ECN",
        "action": "CREATE",
    },
    {
        "perm_code": "ecn:checklist:read",
        "perm_name": "查看执行核销清单",
        "module": "ECN",
        "action": "VIEW",
    },
    {
        "perm_code": "ecn:checklist:write",
        "perm_name": "维护执行核销清单",
        "module": "ECN",
        "action": "EDIT",
    },
    {
        "perm_code": "ecn:dashboard:read",
        "perm_name": "查看责任复盘看板",
        "module": "ECN",
        "action": "VIEW",
    },
    {
        "perm_code": "sod:read",
        "perm_name": "查看SOD与权限复核",
        "module": "SOD",
        "action": "VIEW",
    },
    {
        "perm_code": "sod:manage",
        "perm_name": "管理SOD规则与权限复核",
        "module": "SOD",
        "action": "EDIT",
    },
    {
        "perm_code": "bonus:read",
        "perm_name": "查看奖金发放",
        "module": "BONUS",
        "action": "VIEW",
    },
    {
        "perm_code": "bonus:distribute",
        "perm_name": "创建奖金发放",
        "module": "BONUS",
        "action": "CREATE",
    },
    {
        "perm_code": "bonus:pay",
        "perm_name": "确认奖金付款",
        "module": "BONUS",
        "action": "APPROVE",
    },
    {
        "perm_code": "bonus:manage",
        "perm_name": "管理全部奖金发放",
        "module": "BONUS",
        "action": "EDIT",
    },
    {
        "perm_code": "outsourcing:read",
        "perm_name": "查看外协",
        "module": "OUTSOURCING",
        "action": "VIEW",
    },
    {
        "perm_code": "outsourcing:create",
        "perm_name": "创建外协单据",
        "module": "OUTSOURCING",
        "action": "CREATE",
    },
    {
        "perm_code": "outsourcing:approve",
        "perm_name": "确认外协对账",
        "module": "OUTSOURCING",
        "action": "APPROVE",
    },
    {
        "perm_code": "approval:view",
        "perm_name": "查看审批",
        "module": "APPROVAL",
        "action": "VIEW",
    },
    {
        "perm_code": "approval:create",
        "perm_name": "发起审批",
        "module": "APPROVAL",
        "action": "CREATE",
    },
    {
        "perm_code": "approval:approve",
        "perm_name": "审批操作",
        "module": "APPROVAL",
        "action": "APPROVE",
    },
    {
        "perm_code": "approval:template:view",
        "perm_name": "查看审批模板",
        "module": "APPROVAL",
        "action": "VIEW",
    },
    {
        "perm_code": "approval:template:manage",
        "perm_name": "管理审批模板",
        "module": "APPROVAL",
        "action": "EDIT",
    },
    {
        "perm_code": "ipo_audit:read",
        "perm_name": "查看IPO审计证据",
        "module": "IPO_AUDIT",
        "action": "VIEW",
    },
    {
        "perm_code": "ipo_audit:export",
        "perm_name": "导出IPO审计证据包",
        "module": "IPO_AUDIT",
        "action": "EXPORT",
    },
    {
        "perm_code": "finance:ai_evidence:read",
        "perm_name": "AI证据识别只读",
        "module": "AI_EVIDENCE",
        "action": "READ",
    },
    {
        "perm_code": "finance:ai_evidence:write",
        "perm_name": "AI证据识别写入",
        "module": "AI_EVIDENCE",
        "action": "WRITE",
    },
    {
        "perm_code": "finance:ai_evidence:review",
        "perm_name": "AI证据人工复核",
        "module": "AI_EVIDENCE",
        "action": "REVIEW",
    },
    {
        "perm_code": "system:external_audit:read",
        "perm_name": "查看外部审计授权",
        "module": "SYSTEM",
        "action": "READ",
    },
    {
        "perm_code": "system:external_audit:write",
        "perm_name": "签发外部审计授权",
        "module": "SYSTEM",
        "action": "WRITE",
    },
    {
        "perm_code": "system:external_audit:revoke",
        "perm_name": "吊销外部审计授权",
        "module": "SYSTEM",
        "action": "REVOKE",
    },
    {
        "perm_code": "finance:revenue_compliance:read",
        "perm_name": "查看IPO收入确认合规",
        "module": "FINANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "finance:revenue_compliance:write",
        "perm_name": "登记收入确认与先备货特批",
        "module": "FINANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "finance:revenue_compliance:approve",
        "perm_name": "审批收入确认与先备货特批",
        "module": "FINANCE",
        "action": "APPROVE",
    },
    {
        "perm_code": "fat_sat_checklist:read",
        "perm_name": "查看FAT/SAT点检",
        "module": "FAT_SAT_CHECKLIST",
        "action": "VIEW",
    },
    {
        "perm_code": "fat_sat_checklist:create",
        "perm_name": "创建FAT/SAT点检执行单",
        "module": "FAT_SAT_CHECKLIST",
        "action": "CREATE",
    },
    {
        "perm_code": "fat_sat_checklist:update",
        "perm_name": "更新FAT/SAT点检结果",
        "module": "FAT_SAT_CHECKLIST",
        "action": "UPDATE",
    },
    {
        "perm_code": "fat_sat_checklist:manage",
        "perm_name": "管理FAT/SAT点检模板",
        "module": "FAT_SAT_CHECKLIST",
        "action": "MANAGE",
    },
    {
        "perm_code": "fat_sat_checklist:sign",
        "perm_name": "FAT/SAT双签放行",
        "module": "FAT_SAT_CHECKLIST",
        "action": "APPROVE",
    },
    {
        "perm_code": "field_commissioning:read",
        "perm_name": "查看现场调试任务",
        "module": "FIELD_COMMISSIONING",
        "action": "VIEW",
    },
    {
        "perm_code": "field_commissioning:create",
        "perm_name": "创建现场调试任务",
        "module": "FIELD_COMMISSIONING",
        "action": "CREATE",
    },
    {
        "perm_code": "field_commissioning:update",
        "perm_name": "更新现场调试任务/问题上报/工时差旅",
        "module": "FIELD_COMMISSIONING",
        "action": "UPDATE",
    },
    {
        "perm_code": "field_commissioning:manage",
        "perm_name": "管理现场调试配置",
        "module": "FIELD_COMMISSIONING",
        "action": "MANAGE",
    },
    {
        "perm_code": "field_commissioning:sign",
        "perm_name": "现场客户签字确认",
        "module": "FIELD_COMMISSIONING",
        "action": "APPROVE",
    },
    {
        "perm_code": "standard_module:read",
        "perm_name": "查看标准模块库",
        "module": "STANDARD_MODULE",
        "action": "VIEW",
    },
    {
        "perm_code": "standard_module:write",
        "perm_name": "维护标准模块库",
        "module": "STANDARD_MODULE",
        "action": "EDIT",
    },
    {
        "perm_code": "standard_module:review",
        "perm_name": "评审标准模块版本",
        "module": "STANDARD_MODULE",
        "action": "APPROVE",
    },
    {
        "perm_code": "standard_module:publish",
        "perm_name": "发布标准模块版本",
        "module": "STANDARD_MODULE",
        "action": "PUBLISH",
    },
    {
        "perm_code": "standard_module:analytics:read",
        "perm_name": "查看模块复用与知识资产看板",
        "module": "STANDARD_MODULE",
        "action": "VIEW",
    },
    {
        "perm_code": "standard_module:incentive:manage",
        "perm_name": "管理模块复用激励规则与台账",
        "module": "STANDARD_MODULE",
        "action": "MANAGE",
    },
    {
        "perm_code": "presale_configurator:read",
        "perm_name": "查看售前模块配置器",
        "module": "STANDARD_MODULE",
        "action": "VIEW",
    },
    {
        "perm_code": "presale_configurator:write",
        "perm_name": "维护售前模块配置器",
        "module": "STANDARD_MODULE",
        "action": "EDIT",
    },
    {
        "perm_code": "standard_module:reuse_override",
        "perm_name": "模块复用率放行审批",
        "module": "STANDARD_MODULE",
        "action": "APPROVE",
    },
    {
        "perm_code": "production:assembly:read",
        "perm_name": "查看车间装配联调进度",
        "module": "PRODUCTION",
        "action": "VIEW",
    },
    {
        "perm_code": "production:assembly:write",
        "perm_name": "维护车间装配联调进度",
        "module": "PRODUCTION",
        "action": "UPDATE",
    },
    {
        "perm_code": "production:shipment:read",
        "perm_name": "查看装箱发运签收",
        "module": "PRODUCTION",
        "action": "VIEW",
    },
    {
        "perm_code": "production:shipment:write",
        "perm_name": "维护装箱发运签收",
        "module": "PRODUCTION",
        "action": "UPDATE",
    },
    {
        "perm_code": "production:shipment:approve_override",
        "perm_name": "审批发运财务/技术特批放行",
        "module": "PRODUCTION",
        "action": "APPROVE",
    },
    {
        "perm_code": "acceptance_loss:read",
        "perm_name": "查看验收止损台账/预警",
        "module": "ACCEPTANCE_LOSS",
        "action": "VIEW",
    },
    {
        "perm_code": "acceptance_loss:create",
        "perm_name": "创建窝工单/催签记录/技术协议指标",
        "module": "ACCEPTANCE_LOSS",
        "action": "CREATE",
    },
    {
        "perm_code": "acceptance_loss:update",
        "perm_name": "更新窝工确认/预警处理/条款配置",
        "module": "ACCEPTANCE_LOSS",
        "action": "UPDATE",
    },
    {
        "perm_code": "acceptance_loss:manage",
        "perm_name": "管理租户止损阈值与FAT硬门禁",
        "module": "ACCEPTANCE_LOSS",
        "action": "MANAGE",
    },
    {
        "perm_code": "acceptance_loss:approve",
        "perm_name": "特批放行/超期驻场VO确认",
        "module": "ACCEPTANCE_LOSS",
        "action": "APPROVE",
    },
    {
        "perm_code": "equipment_calibration:read",
        "perm_name": "查看设备校准与折旧分摊",
        "module": "EQUIPMENT_CALIBRATION",
        "action": "VIEW",
    },
    {
        "perm_code": "equipment_calibration:write",
        "perm_name": "维护设备校准与折旧分摊",
        "module": "EQUIPMENT_CALIBRATION",
        "action": "EDIT",
    },
    {
        "perm_code": "equipment_calibration:export",
        "perm_name": "导出折旧分摊底稿",
        "module": "EQUIPMENT_CALIBRATION",
        "action": "EXPORT",
    },
    {
        "perm_code": "capacity_load:read",
        "perm_name": "查看工程师产能负荷热力图与冲突",
        "module": "CAPACITY_LOAD",
        "action": "VIEW",
    },
    {
        "perm_code": "capacity_load:write",
        "perm_name": "维护产能分配/可用工时并检测冲突",
        "module": "CAPACITY_LOAD",
        "action": "EDIT",
    },
    {
        "perm_code": "capacity_load:request",
        "perm_name": "发起借调/外包补位申请",
        "module": "CAPACITY_LOAD",
        "action": "CREATE",
    },
    {
        "perm_code": "capacity_load:approve",
        "perm_name": "审批借调/外包补位申请",
        "module": "CAPACITY_LOAD",
        "action": "APPROVE",
    },
    {
        "perm_code": "warranty_spare:read",
        "perm_name": "查看质保台账与售后备件工作台",
        "module": "WARRANTY_SPARE",
        "action": "VIEW",
    },
    {
        "perm_code": "warranty_spare:write",
        "perm_name": "维护设备质保与易损件清单",
        "module": "WARRANTY_SPARE",
        "action": "EDIT",
    },
    {
        "perm_code": "warranty_spare:quote",
        "perm_name": "有偿售后/备件报价与收款",
        "module": "WARRANTY_SPARE",
        "action": "CREATE",
    },
    {
        "perm_code": "warranty_spare:dashboard",
        "perm_name": "查看售后盈亏与质保看板",
        "module": "WARRANTY_SPARE",
        "action": "VIEW",
    },
    {
        "perm_code": "sales_expense_compliance:read",
        "perm_name": "查看销售费用合规",
        "module": "SALES_EXPENSE_COMPLIANCE",
        "action": "VIEW",
    },
    {
        "perm_code": "sales_expense_compliance:write",
        "perm_name": "录入销售费用合规单据",
        "module": "SALES_EXPENSE_COMPLIANCE",
        "action": "CREATE",
    },
    {
        "perm_code": "sales_expense_compliance:approve",
        "perm_name": "审批销售费用合规单据",
        "module": "SALES_EXPENSE_COMPLIANCE",
        "action": "APPROVE",
    },
    {
        "perm_code": "sales_expense_compliance:export",
        "perm_name": "导出销售费用IPO核查底稿",
        "module": "SALES_EXPENSE_COMPLIANCE",
        "action": "EXPORT",
    },
    {
        "perm_code": "shipped_goods_audit:read",
        "perm_name": "查看发出商品审计",
        "module": "SHIPPED_GOODS_AUDIT",
        "action": "VIEW",
    },
    {
        "perm_code": "shipped_goods_audit:write",
        "perm_name": "编辑发出商品审计",
        "module": "SHIPPED_GOODS_AUDIT",
        "action": "EDIT",
    },
    {
        "perm_code": "shipped_goods_audit:approve",
        "perm_name": "审批盘点差异",
        "module": "SHIPPED_GOODS_AUDIT",
        "action": "APPROVE",
    },
    {
        "perm_code": "fixed_asset_lifecycle:read",
        "perm_name": "查看固定资产全生命周期",
        "module": "FIXED_ASSET_LIFECYCLE",
        "action": "VIEW",
    },
    {
        "perm_code": "fixed_asset_lifecycle:write",
        "perm_name": "维护固定资产全生命周期",
        "module": "FIXED_ASSET_LIFECYCLE",
        "action": "EDIT",
    },
    {
        "perm_code": "fixed_asset_lifecycle:approve",
        "perm_name": "审批固定资产/样机转换",
        "module": "FIXED_ASSET_LIFECYCLE",
        "action": "APPROVE",
    },
    {
        "perm_code": "fixed_asset_lifecycle:export",
        "perm_name": "导出固定资产审计底稿",
        "module": "FIXED_ASSET_LIFECYCLE",
        "action": "EXPORT",
    },
    {
        "perm_code": "rd_cost_isolation:attendance:read",
        "perm_name": "查看考勤-工时交叉核验",
        "module": "RD_COST_ISOLATION",
        "action": "VIEW",
    },
    {
        "perm_code": "rd_cost_isolation:attendance:write",
        "perm_name": "导入维护考勤与发起例外",
        "module": "RD_COST_ISOLATION",
        "action": "EDIT",
    },
    {
        "perm_code": "rd_cost_isolation:attendance:approve_exception",
        "perm_name": "审批考勤-工时例外放行",
        "module": "RD_COST_ISOLATION",
        "action": "APPROVE",
    },
    # 三大角色工作台入口（可由后台角色权限配置勾选）
    {
        "perm_code": "workbench:pm",
        "perm_name": "项目经理工作台",
        "module": "WORKBENCH",
        "action": "VIEW",
    },
    {
        "perm_code": "workbench:engineer",
        "perm_name": "研发工程师工作台",
        "module": "WORKBENCH",
        "action": "VIEW",
    },
    {
        "perm_code": "workbench:executive",
        "perm_name": "老板/PMO异常总览",
        "module": "WORKBENCH",
        "action": "VIEW",
    },
]

# 定义角色权限映射（角色代码 -> 权限代码列表）
ROLE_PERMISSIONS_MAPPING = {
    # 系统管理员 - 所有权限
    "ADMIN": [p["perm_code"] for p in API_PERMISSIONS],
    # 总经理 - 查看所有，部分修改
    "GM": [
        "user:read",
        "role:read",
        "permission:read",
        "project:read",
        "project:update",
        "project:post_mortem:read",
        "project:post_mortem:write",
        "project:post_mortem:approve",
        "opportunity:read",
        "contract:read",
        "contract:update",
        "contract:approve",
        "contract:sign",
        "contract:export",
        "task:view",
        "finance:view",
        "finance:margin_waterfall:read",
        "finance:ai_evidence:read",
        "finance:ai_evidence:write",
        "finance:ai_evidence:review",
        "finance:ipo_workpaper:read",
        "finance:ipo_workpaper:write",
        "finance:ipo_workpaper:export",
        "rd_cost_isolation:attendance:read",
        "rd_cost_isolation:attendance:write",
        "rd_cost_isolation:attendance:approve_exception",
        "warehouse:view",
        "inventory:view",
        "outsourcing:read",
        "outsourcing:approve",
        "approval:view",
        "approval:create",
        "approval:approve",
        "approval:template:view",
        "approval:template:manage",
        "workbench:executive",
        "feishu:config",
        "finance_voucher:read",
        "finance_voucher:config",
        "finance_voucher:export",
        "finance:voucher_evidence:read",
        "finance:voucher_evidence:write",
        "finance:voucher_evidence:verify",
        "finance:erp_connector:read",
        "finance:erp_connector:write",
        "finance:erp_connector:sync",
        "finance:revenue_compliance:read",
        "finance:revenue_compliance:write",
        "finance:revenue_compliance:approve",
        "performance:loop:config",
        "performance:goal:read",
        "performance:goal:write",
        "performance:coaching:read",
        "performance:distribution:manage",
        "performance:interview:read",
        "performance:pip:manage",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:manage",
        "field_commissioning:sign",
        "production:assembly:read",
        "production:assembly:write",
        "production:shipment:read",
        "production:shipment:write",
        "production:shipment:approve_override",
        "standard_module:read",
        "standard_module:write",
        "standard_module:review",
        "standard_module:publish",
        "standard_module:analytics:read",
        "standard_module:incentive:manage",
        "presale_configurator:read",
        "presale_configurator:write",
        "standard_module:reuse_override",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:manage",
        "acceptance_loss:approve",
        "margin_alert:read",
        "margin_alert:config",
        "margin_alert:request",
        "margin_alert:approve",
        "quote_tier:read",
        "quote_tier:manage",
        "quote_tier:export",
        "quote_tier:export_internal",
        "presale:agreement:read",
        "presale:agreement:write",
        "presale:agreement:approve",
        "presale:contract_draft:read",
        "presale:contract_draft:write",
        "presale:contract_draft:approve",
        "capacity_load:read",
        "capacity_load:write",
        "capacity_load:request",
        "capacity_load:approve",
        "cashflow_risk:read",
        "cashflow_risk:calculate",
        "cashflow_risk:config",
        "cashflow_risk:collect",
        "cashflow_risk:special_ship_request",
        "cashflow_risk:special_ship_approve",
    ],
    # 项目经理 - 项目相关全权限
    "PM": [
        "presale:agreement:read",
        "presale:agreement:write",
        "presale:contract_draft:read",
        "presale:contract_draft:write",

        "project:read",
        "project:create",
        "project:update",
        "project:delete",
        "task:read",
        "task:create",
        "task:update",
        "task:delete",
        "task_center:read",
        "task_center:create",
        "task_center:update",
        "task_center:assign",
        "contract:view",
        "outsourcing:read",
        "outsourcing:create",
        "approval:view",
        "approval:create",
        "approval:approve",
        "approval:template:view",
        "workbench:pm",
        "performance:goal:read",
        "performance:coaching:read",
        "performance:coaching:write",
        "performance:interview:read",
        "performance:interview:write",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:sign",
        "production:assembly:read",
        "production:assembly:write",
        "production:shipment:read",
        "production:shipment:write",
        "standard_module:read",
        "standard_module:write",
        "standard_module:review",
        "standard_module:publish",
        "standard_module:analytics:read",
        "presale_configurator:read",
        "presale_configurator:write",
        "capacity_load:read",
        "capacity_load:write",
        "capacity_load:request",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:manage",
        "acceptance_loss:approve",
    ],
    "PMC": [
        "project:read",
        "project:update",
        "task:read",
        "task:update",
        "task_center:read",
        "workbench:pm",
        "capacity_load:read",
        "capacity_load:write",
        "capacity_load:request",
        "capacity_load:approve",
        "production:assembly:read",
        "production:assembly:write",
        "production:shipment:read",
        "production:shipment:write",
    ],
    "CHAIRMAN": [
        "project:read",
        "finance:view",
        "approval:view",
        "workbench:executive",
        "standard_module:read",
        "standard_module:write",
        "standard_module:review",
        "standard_module:publish",
        "standard_module:analytics:read",
        "standard_module:incentive:manage",
        "presale_configurator:read",
        "presale_configurator:write",
        "standard_module:reuse_override",
    ],
    "VP": [
        "project:read",
        "finance:view",
        "approval:view",
        "workbench:executive",
    ],
    "PMO_DIR": [
        "project:read",
        "cost:read",
        "cost:accounting:read",
        "budget:read",
        "budget:create",
        "budget:update",
        "budget:approve",
        "approval:view",
        "workbench:executive",
        "standard_module:read",
        "standard_module:write",
        "standard_module:review",
        "standard_module:publish",
        "standard_module:analytics:read",
        "standard_module:incentive:manage",
        "presale_configurator:read",
        "presale_configurator:write",
        "standard_module:reuse_override",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:manage",
        "acceptance_loss:approve",
    ],
    # 销售总监 - 销售相关全权限
    "SALES_DIR": [
        "opportunity:read",
        "opportunity:create",
        "opportunity:update",
        "opportunity:delete",
        "contract:read",
        "contract:create",
        "contract:update",
        "contract:approve",
        "contract:sign",
        "contract:export",
        "finance:view",
        "approval:view",
        "approval:create",
        "approval:approve",
        "approval:template:view",
        "margin_alert:read",
        "margin_alert:config",
        "margin_alert:request",
        "margin_alert:approve",
        "quote_tier:read",
        "quote_tier:manage",
        "quote_tier:export",
        "quote_tier:export_internal",
        "presale:agreement:read",
        "presale:agreement:write",
        "presale:agreement:approve",
        "presale:contract_draft:read",
        "presale:contract_draft:write",
        "presale:contract_draft:approve",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:approve",
    ],
    # 销售专员 - 销售相关基础权限
    "SALES": [
        "margin_alert:read",
        "margin_alert:request",
        "quote_tier:read",
        "quote_tier:manage",
        "quote_tier:export",
        "presale:agreement:read",
        "presale:agreement:write",
        "presale:contract_draft:read",
        "presale:contract_draft:write",
        "opportunity:read",
        "opportunity:create",
        "opportunity:update",
        "contract:view",
        "contract:export",
        "approval:view",
        "approval:create",
        "approval:approve",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:approve",
    ],
    # 工程师 - 项目和任务查看权限
    "ENGINEER": [
        "project:read",
        "task:read",
        "task:update",
        "approval:view",
        "approval:create",
        "approval:approve",
        "workbench:engineer",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:sign",
        "standard_module:read",
        "standard_module:write",
        "standard_module:analytics:read",
        "presale_configurator:read",
        "presale_configurator:write",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
    ],
    # 机械工程师
    "ME": [
        "project:read",
        "task:read",
        "task:update",
        "approval:view",
        "approval:create",
        "approval:approve",
        "workbench:engineer",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:sign",
        "production:assembly:read",
        "production:assembly:write",
        "production:shipment:read",
        "standard_module:read",
        "standard_module:write",
        "standard_module:analytics:read",
        "presale_configurator:read",
        "presale_configurator:write",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
    ],
    # 电气工程师
    "EE": [
        "project:read",
        "task:read",
        "task:update",
        "approval:view",
        "approval:create",
        "approval:approve",
        "workbench:engineer",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:sign",
        "production:assembly:read",
        "production:assembly:write",
        "production:shipment:read",
        "standard_module:read",
        "standard_module:write",
        "standard_module:analytics:read",
        "presale_configurator:read",
        "presale_configurator:write",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
    ],
    # 软件工程师
    "SW": [
        "project:read",
        "task:read",
        "task:update",
        "approval:view",
        "approval:create",
        "approval:approve",
        "workbench:engineer",
        "field_commissioning:read",
        "field_commissioning:create",
        "field_commissioning:update",
        "field_commissioning:sign",
        "standard_module:read",
        "standard_module:write",
        "standard_module:analytics:read",
        "presale_configurator:read",
        "presale_configurator:write",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
    ],
    # PMO总监兼容码 - 项目详情预算页只读成本入口
    "PMO_DIRECTOR": [
        "cost:read",
        "cost:accounting:read",
        "budget:read",
        "budget:create",
        "budget:update",
        "budget:approve",
        "project:read",
        "approval:view",
        "workbench:executive",
        "standard_module:read",
        "standard_module:write",
        "standard_module:review",
        "standard_module:publish",
        "standard_module:analytics:read",
        "standard_module:incentive:manage",
        "presale_configurator:read",
        "presale_configurator:write",
        "standard_module:reuse_override",
        "acceptance_loss:read",
        "acceptance_loss:create",
        "acceptance_loss:update",
        "acceptance_loss:manage",
        "acceptance_loss:approve",
    ],
    # 人事经理 - HR 工作台 + 绩效闭环
    "HR_MGR": [
        "hr:read",
        "hr:create",
        "hr:update",
        "hr:approve",
        "hr:read_sensitive",
        "performance:loop:config",
        "performance:goal:read",
        "performance:goal:write",
        "performance:coaching:read",
        "performance:coaching:write",
        "performance:distribution:manage",
        "performance:interview:read",
        "performance:interview:write",
        "performance:pip:manage",
    ],
    # 财务/奖金管理员 - 奖金发放与成本核算入口
    "FI": [
        "finance:read",
        "finance:create",
        "finance:update",
        "finance:view",
        "finance:ai_evidence:read",
        "finance:ai_evidence:write",
        "finance:ai_evidence:review",
        "finance:ipo_workpaper:read",
        "finance:ipo_workpaper:write",
        "finance:ipo_workpaper:export",
        "finance:inventory_compliance:read",
        "finance:inventory_compliance:write",
        "bonus:read",
        "cost:read",
        "cost:accounting:read",
        "budget:read",
        "project:read",
        "feishu:config",
        "finance_voucher:read",
        "finance_voucher:config",
        "finance_voucher:export",
        "finance:erp_connector:read",
        "finance:erp_connector:write",
        "finance:erp_connector:sync",
        "finance:revenue_compliance:read",
        "finance:revenue_compliance:write",
    ],
    "FINANCE": [
        "finance:read",
        "finance:create",
        "finance:update",
        "finance:delete",
        "finance:view",
        "finance:margin_waterfall:read",
        "finance:ai_evidence:read",
        "finance:ai_evidence:write",
        "finance:ai_evidence:review",
        "finance:ipo_workpaper:read",
        "finance:ipo_workpaper:write",
        "finance:ipo_workpaper:export",
        "finance:inventory_compliance:read",
        "finance:inventory_compliance:write",
        "rd_cost_isolation:attendance:read",
        "rd_cost_isolation:attendance:write",
        "project:post_mortem:read",
        "bonus:read",
        "bonus:distribute",
        "bonus:pay",
        "bonus:manage",
        "cost:read",
        "project:read",
        "feishu:config",
        "finance_voucher:read",
        "finance_voucher:config",
        "finance_voucher:export",
        "finance:voucher_evidence:read",
        "finance:voucher_evidence:write",
        "finance:voucher_evidence:verify",
        "finance:erp_connector:read",
        "finance:erp_connector:write",
        "finance:erp_connector:sync",
        "finance:revenue_compliance:read",
        "finance:revenue_compliance:write",
        "finance:revenue_compliance:approve",
        "cashflow_risk:read",
        "cashflow_risk:calculate",
        "cashflow_risk:collect",
        "cashflow_risk:special_ship_request",
        "production:shipment:read",
        "production:shipment:approve_override",
    ],
    "FINANCE_MANAGER": [
        "finance:read",
        "finance:create",
        "finance:update",
        "finance:delete",
        "finance:margin_waterfall:read",
        "finance:ai_evidence:read",
        "finance:ai_evidence:write",
        "finance:ai_evidence:review",
        "finance:ipo_workpaper:read",
        "finance:ipo_workpaper:write",
        "finance:ipo_workpaper:export",
        "finance:inventory_compliance:read",
        "finance:inventory_compliance:write",
        "rd_cost_isolation:attendance:read",
        "rd_cost_isolation:attendance:write",
        "rd_cost_isolation:attendance:approve_exception",
        "project:post_mortem:read",
        "project:post_mortem:write",
        "project:post_mortem:approve",
        "finance:view",
        "bonus:read",
        "bonus:distribute",
        "bonus:pay",
        "bonus:manage",
        "cost:read",
        "project:read",
        "feishu:config",
        "finance_voucher:read",
        "finance_voucher:config",
        "finance_voucher:export",
        "finance:voucher_evidence:read",
        "finance:voucher_evidence:write",
        "finance:voucher_evidence:verify",
        "finance:erp_connector:read",
        "finance:erp_connector:write",
        "finance:erp_connector:sync",
        "finance:revenue_compliance:read",
        "finance:revenue_compliance:write",
        "finance:revenue_compliance:approve",
        "cashflow_risk:read",
        "cashflow_risk:calculate",
        "cashflow_risk:config",
        "cashflow_risk:collect",
        "cashflow_risk:special_ship_request",
        "cashflow_risk:special_ship_approve",
        "production:shipment:read",
        "production:shipment:approve_override",
    ],
    # 采购专员 - 采购执行入口
    "PU": [
        "project:read",
        "outsourcing:read",
        "outsourcing:create",
        "approval:view",
        "approval:create",
        "inventory:view",
    ],
}


def init_api_permissions_data(db: Session) -> dict:
    """
    初始化API权限数据（内嵌版本）

    功能：
    1. 创建API权限记录（幂等）
    2. 为角色分配权限（幂等）

    Args:
        db: 数据库会话

    Returns:
        dict: 初始化结果统计
    """
    result = {
        "permissions_created": 0,
        "permissions_existing": 0,
        "role_mappings_created": 0,
        "role_mappings_existing": 0,
        "errors": [],
    }

    try:
        # 1. 创建API权限
        logger.info("开始初始化API权限...")

        permission_map = {}  # perm_code -> permission_id

        for perm_data in API_PERMISSIONS:
            normalized_perm_code = canonicalize_permission_code(perm_data["perm_code"])
            # 检查是否已存在
            existing = _get_existing_permission(db, normalized_perm_code)

            if existing:
                existing.perm_code = normalized_perm_code
                existing.perm_name = perm_data["perm_name"]
                existing.module = perm_data["module"]
                existing.action = perm_data["action"]
                existing.permission_type = "API"
                existing.is_active = True
                existing.is_system = True
                result["permissions_existing"] += 1
                permission_map[normalized_perm_code] = existing.id
                logger.debug(f"权限 {normalized_perm_code} 已存在")
            else:
                # 创建新权限
                new_perm = ApiPermission(
                    perm_code=normalized_perm_code,
                    perm_name=perm_data["perm_name"],
                    module=perm_data["module"],
                    action=perm_data["action"],
                    permission_type="API",
                    is_active=True,
                    is_system=True,
                )
                db.add(new_perm)
                db.flush()  # 获取ID

                permission_map[normalized_perm_code] = new_perm.id
                result["permissions_created"] += 1
                logger.info(f"创建权限: {normalized_perm_code} - {perm_data['perm_name']}")

        db.commit()
        logger.info(
            f"API权限初始化完成: 新建{result['permissions_created']}个，已存在{result['permissions_existing']}个"
        )

        # 2. 为角色分配权限
        logger.info("开始为角色分配权限...")

        for role_code, perm_codes in ROLE_PERMISSIONS_MAPPING.items():
            # 查找角色
            role = db.query(Role).filter(Role.role_code == role_code).first()
            if not role:
                logger.warning(f"角色 {role_code} 不存在，跳过权限分配")
                continue

            assigned_permission_ids = set()
            for perm_code in perm_codes:
                perm_code = canonicalize_permission_code(perm_code)
                if perm_code not in permission_map:
                    logger.warning(f"权限 {perm_code} 不存在，跳过")
                    continue

                permission_id = permission_map[perm_code]
                # finance:view 与 finance:read 会规范成同一权限，未 flush 时二次插入会撞唯一约束。
                if permission_id in assigned_permission_ids:
                    result["role_mappings_existing"] += 1
                    continue

                # 检查映射是否已存在
                existing_mapping = (
                    db.query(RoleApiPermission)
                    .filter(
                        RoleApiPermission.role_id == role.id,
                        RoleApiPermission.permission_id == permission_id,
                    )
                    .first()
                )

                if existing_mapping:
                    result["role_mappings_existing"] += 1
                else:
                    # 创建映射
                    new_mapping = RoleApiPermission(role_id=role.id, permission_id=permission_id)
                    db.add(new_mapping)
                    db.flush()
                    result["role_mappings_created"] += 1
                assigned_permission_ids.add(permission_id)

        db.commit()
        logger.info(
            f"角色权限分配完成: 新建{result['role_mappings_created']}条，已存在{result['role_mappings_existing']}条"
        )

        return result

    except Exception as e:
        db.rollback()
        error_msg = f"API权限初始化失败: {str(e)}"
        logger.error(error_msg)
        result["errors"].append(error_msg)
        return result


def ensure_admin_permissions(db: Session) -> bool:
    """
    确保ADMIN角色拥有所有权限

    可以单独调用此函数来修复管理员权限问题

    Args:
        db: 数据库会话

    Returns:
        bool: 是否成功
    """
    try:
        # 查找ADMIN角色
        admin_role = db.query(Role).filter(Role.role_code == "ADMIN").first()
        if not admin_role:
            logger.warning("ADMIN角色不存在，跳过管理员权限兜底同步")
            return False

        # 获取所有API权限
        all_permissions = db.query(ApiPermission).all()

        # 确保每个权限都分配给ADMIN
        added = 0
        for perm in all_permissions:
            existing = (
                db.query(RoleApiPermission)
                .filter(
                    RoleApiPermission.role_id == admin_role.id,
                    RoleApiPermission.permission_id == perm.id,
                )
                .first()
            )

            if not existing:
                db.add(RoleApiPermission(role_id=admin_role.id, permission_id=perm.id))
                added += 1

        if added > 0:
            db.commit()
            logger.info(f"为ADMIN角色添加了 {added} 个缺失的权限")
        else:
            logger.info("ADMIN角色已拥有所有权限")

        return True

    except Exception as e:
        db.rollback()
        logger.error(f"确保ADMIN权限失败: {e}")
        return False


if __name__ == "__main__":
    """独立运行测试"""
    from app.models.base import SessionLocal

    print("=" * 60)
    print("API权限数据初始化工具")
    print("=" * 60)

    db = SessionLocal()
    try:
        result = init_api_permissions_data(db)

        print("\n初始化结果:")
        print(
            f"  权限记录: 新建 {result['permissions_created']} 个，已存在 {result['permissions_existing']} 个"
        )
        print(
            f"  角色映射: 新建 {result['role_mappings_created']} 条，已存在 {result['role_mappings_existing']} 条"
        )

        if result["errors"]:
            print(f"\n错误: {', '.join(result['errors'])}")
        else:
            print("\n✓ 初始化成功！")

        # 确保ADMIN权限完整
        print("\n确保ADMIN角色权限...")
        if ensure_admin_permissions(db):
            print("✓ ADMIN权限检查完成")

    finally:
        db.close()

    print("=" * 60)
