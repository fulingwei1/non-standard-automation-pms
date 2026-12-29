# -*- coding: utf-8 -*-
"""Seed unified approval templates, flows, nodes, and routing rules."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.approval import (
    ApprovalFlowDefinition,
    ApprovalNodeDefinition,
    ApprovalRoutingRule,
    ApprovalTemplate,
)
from app.models.user import User
from app.models.tenant import Tenant, TenantStatus


def _node(
    node_code: str, node_name: str, node_order: int, approval_mode: str = "SINGLE"
) -> dict:
    return {
        "node_code": node_code,
        "node_name": node_name,
        "node_order": node_order,
        "approval_mode": approval_mode,
    }


APPROVAL_WORKFLOW_SEEDS: list[dict[str, Any]] = [
    {
        "template_code": "SALES_QUOTE_APPROVAL",
        "template_name": "销售报价审批",
        "category": "BUSINESS",
        "entity_type": "QUOTE",
        "description": "销售报价审批流程，按金额和毛利率路由。",
        "flows": [
            {
                "flow_name": "标准报价审批",
                "is_default": True,
                "nodes": [_node("QUOTE_SALES_MANAGER", "销售经理审批", 1)],
            },
            {
                "flow_name": "黄灯低毛利特批",
                "nodes": [
                    _node("QUOTE_YELLOW_MARGIN_SALES", "销售经理审批", 1),
                    _node("QUOTE_YELLOW_MARGIN_FINANCE", "财务复核", 2),
                ],
            },
            {
                "flow_name": "低毛利报价审批",
                "nodes": [
                    _node("QUOTE_LOW_MARGIN_SALES", "销售经理审批", 1),
                    _node("QUOTE_LOW_MARGIN_FINANCE", "财务复核", 2),
                    _node("QUOTE_LOW_MARGIN_GM", "总经理审批", 3),
                    _node("QUOTE_LOW_MARGIN_RISK", "风险复核", 4),
                    _node("QUOTE_LOW_MARGIN_LEGAL", "法务复核", 5),
                    _node("QUOTE_LOW_MARGIN_FINAL", "最终审批", 6),
                    _node("QUOTE_LOW_MARGIN_CC_REVIEW", "抄送确认", 7),
                ],
            },
        ],
        # 毛利率统一为百分数口径（0–100），与 QuoteVersion / 审批适配器一致。
        # 红灯优先（rule_order 更小）：< 红线阈值；黄灯：< 警告阈值；大额另路由。
        "routing_rules": [
            {
                "rule_name": "低毛利报价",
                "flow_name": "低毛利报价审批",
                "rule_order": 10,
                "conditions": {
                    "operator": "OR",
                    "items": [
                        {"field": "form_data.gross_margin", "op": "<", "value": 20},
                        {
                            "field": "form_data.entity.gross_margin",
                            "op": "<",
                            "value": 20,
                        },
                        {"field": "entity.gross_margin", "op": "<", "value": 20},
                    ],
                },
            },
            {
                "rule_name": "黄灯低毛利报价",
                "flow_name": "黄灯低毛利特批",
                "rule_order": 15,
                "conditions": {
                    "operator": "OR",
                    "items": [
                        {"field": "form_data.gross_margin", "op": "<", "value": 25},
                        {
                            "field": "form_data.entity.gross_margin",
                            "op": "<",
                            "value": 25,
                        },
                        {"field": "entity.gross_margin", "op": "<", "value": 25},
                    ],
                },
            },
            {
                "rule_name": "大额报价",
                "flow_name": "低毛利报价审批",
                "rule_order": 20,
                "conditions": {
                    "operator": "OR",
                    "items": [
                        {"field": "form_data.total_price", "op": ">=", "value": 500000},
                        {
                            "field": "form_data.entity.total_price",
                            "op": ">=",
                            "value": 500000,
                        },
                    ],
                },
            },
        ],
    },
    {
        "template_code": "SALES_CONTRACT_APPROVAL",
        "template_name": "销售合同审批",
        "category": "BUSINESS",
        "entity_type": "CONTRACT",
        "description": "销售合同审批流程。",
        "flows": [
            {
                "flow_name": "默认销售合同审批",
                "is_default": True,
                "nodes": [_node("CONTRACT_SALES_MANAGER", "销售经理审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_INVOICE",
        "template_name": "销售发票审批",
        "category": "FINANCE",
        "entity_type": "INVOICE",
        "description": "销售发票开票审批流程。",
        "flows": [
            {
                "flow_name": "默认销售发票审批",
                "is_default": True,
                "nodes": [_node("INVOICE_FINANCE_REVIEW", "财务复核", 1)],
            }
        ],
    },
    {
        "template_code": "ECN_STANDARD",
        "template_name": "ECN 标准审批",
        "category": "ENGINEERING",
        "entity_type": "ECN",
        "description": "工程变更审批流程，重大影响走强化审批。",
        "flows": [
            {
                "flow_name": "ECN 标准审批",
                "is_default": True,
                "nodes": [_node("ECN_ENGINEERING_REVIEW", "工程评审", 1)],
            },
            {
                "flow_name": "ECN 重大影响审批",
                "nodes": [
                    _node("ECN_MAJOR_ENGINEERING", "工程会签", 1, "AND_SIGN"),
                    _node("ECN_MAJOR_PURCHASE", "采购评估", 2),
                    _node("ECN_MAJOR_FINANCE", "财务评估", 3),
                    _node("ECN_MAJOR_GM", "总经理审批", 4),
                    _node("ECN_MAJOR_QUALITY", "质量评估", 5),
                    _node("ECN_MAJOR_SUPPLY", "供应链评估", 6),
                    _node("ECN_MAJOR_FINAL", "最终确认", 7),
                ],
            },
        ],
        "routing_rules": [
            {
                "rule_name": "重大 ECN 影响",
                "flow_name": "ECN 重大影响审批",
                "rule_order": 10,
                "conditions": {
                    "operator": "OR",
                    "items": [
                        {
                            "field": "form_data.cost_impact",
                            "op": ">=",
                            "value": 1000000,
                        },
                        {
                            "field": "form_data.schedule_impact_days",
                            "op": ">=",
                            "value": 30,
                        },
                    ],
                },
            }
        ],
    },
    {
        "template_code": "TIMESHEET_APPROVAL",
        "template_name": "工时审批",
        "category": "HR",
        "entity_type": "TIMESHEET",
        "description": "员工工时审批流程。",
        "flows": [
            {
                "flow_name": "默认工时审批",
                "is_default": True,
                "nodes": [_node("TIMESHEET_MANAGER_APPROVAL", "直属主管审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_PURCHASE",
        "template_name": "采购订单审批",
        "category": "PURCHASE",
        "entity_type": "PURCHASE_ORDER",
        "description": "采购订单审批流程。",
        "flows": [
            {
                "flow_name": "标准采购订单审批",
                "is_default": True,
                "nodes": [_node("PURCHASE_MANAGER_REVIEW", "采购经理审批", 1)],
            },
            {
                "flow_name": "大额采购订单审批",
                "nodes": [
                    _node("PURCHASE_HIGH_MANAGER", "采购经理审批", 1),
                    _node("PURCHASE_HIGH_FINANCE", "财务复核", 2),
                    _node("PURCHASE_HIGH_GM", "总经理审批", 3),
                    _node("PURCHASE_HIGH_RISK", "风险复核", 4),
                    _node("PURCHASE_HIGH_LEGAL", "法务复核", 5),
                    _node("PURCHASE_HIGH_FINAL", "最终确认", 6),
                ],
            },
        ],
    },
    {
        "template_code": "TPL_OUTSOURCING",
        "template_name": "外协订单审批",
        "category": "OUTSOURCING",
        "entity_type": "OUTSOURCING_ORDER",
        "description": "外协订单审批流程。",
        "flows": [
            {
                "flow_name": "默认外协订单审批",
                "is_default": True,
                "nodes": [_node("OUTSOURCING_MANAGER_REVIEW", "外协负责人审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_ACCEPTANCE",
        "template_name": "验收单审批",
        "category": "QUALITY",
        "entity_type": "ACCEPTANCE_ORDER",
        "description": "验收单审批流程。",
        "flows": [
            {
                "flow_name": "默认验收单审批",
                "is_default": True,
                "nodes": [_node("ACCEPTANCE_QA_REVIEW", "质量负责人审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_FAT_GATE_OVERRIDE",
        "template_name": "FAT发货特批放行",
        "category": "QUALITY",
        "entity_type": "FAT_GATE_OVERRIDE",
        "description": "FAT核心指标未通过时的发货特批/带条件放行审批。",
        "flows": [
            {
                "flow_name": "默认FAT特批放行审批",
                "is_default": True,
                "nodes": [_node("FAT_GATE_OVERRIDE_REVIEW", "项目总监/质量负责人审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_DELIVERY_ORDER",
        "template_name": "发货单审批",
        "category": "BUSINESS",
        "entity_type": "DELIVERY_ORDER",
        "description": "商务支持发货单审批流程。",
        "flows": [
            {
                "flow_name": "默认发货单审批",
                "is_default": True,
                "nodes": [_node("DELIVERY_ORDER_MANAGER_REVIEW", "发货负责人审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_PROJECT_BUDGET",
        "template_name": "项目预算审批",
        "category": "FINANCE",
        "entity_type": "PROJECT_BUDGET",
        "description": "项目预算提交与审批流程。",
        "flows": [
            {
                "flow_name": "默认项目预算审批",
                "is_default": True,
                "nodes": [_node("PROJECT_BUDGET_FINANCE_REVIEW", "财务负责人审批", 1)],
            }
        ],
    },
    {
        "template_code": "TPL_PROJECT",
        "template_name": "项目立项审批",
        "category": "PROJECT",
        "entity_type": "PROJECT",
        "description": "项目立项审批流程。",
        "flows": [
            {
                "flow_name": "默认项目立项审批",
                "is_default": True,
                "nodes": [_node("PROJECT_PM_APPROVAL", "项目经理审批", 1)],
            }
        ],
    },
    {
        "template_code": "CAPACITY_STAFFING_APPROVAL",
        "template_name": "产能借调与外包补位审批",
        "category": "HR",
        "entity_type": "CAPACITY_STAFFING",
        "description": "跨项目借调或外部技术外包补位审批，通过后回写资源分配。",
        "flows": [
            {
                "flow_name": "默认产能调配审批",
                "is_default": True,
                "nodes": [_node("CAPACITY_STAFFING_REVIEW", "产能调配审批", 1)],
            }
        ],
    },
    {
        "template_code": "PROJECT_STAGE_OVERRIDE",
        "template_name": "项目阶段门特批",
        "category": "PROJECT",
        "entity_type": "PROJECT",
        "description": "项目阶段门未满足时的特批审批流程。",
        "flows": [
            {
                "flow_name": "默认项目阶段门特批",
                "is_default": True,
                "nodes": [_node("STAGE_OVERRIDE_PM_REVIEW", "项目经理复核", 1)],
            }
        ],
    },
]


def _admin_user_id(db: Session) -> int | None:
    admin = db.query(User).filter(User.username == "admin").first()
    return admin.id if admin else None


def _approver_fields(admin_id: int | None) -> tuple[str, dict[str, Any]]:
    if admin_id:
        return "FIXED_USER", {"user_ids": [admin_id]}
    return "ROLE", {"role_codes": ["ADMIN"]}


def _upsert_template(
    db: Session, seed: dict[str, Any], admin_id: int | None
) -> ApprovalTemplate:
    template = (
        db.query(ApprovalTemplate)
        .filter(ApprovalTemplate.template_code == seed["template_code"])
        .first()
    )
    if not template:
        template = ApprovalTemplate(template_code=seed["template_code"])
        db.add(template)

    template.template_name = seed["template_name"]
    template.category = seed["category"]
    template.entity_type = seed["entity_type"]
    template.description = seed.get("description")
    template.form_schema = seed.get("form_schema")
    template.version = 1
    template.is_active = True
    template.is_published = True
    template.published_at = template.published_at or datetime.now()
    template.published_by = template.published_by or admin_id
    template.created_by = template.created_by or admin_id
    db.flush()
    return template


def _upsert_flow(
    db: Session,
    template: ApprovalTemplate,
    flow_seed: dict[str, Any],
    admin_id: int | None,
    tenant_id: int | None = None,
) -> ApprovalFlowDefinition:
    flow = (
        db.query(ApprovalFlowDefinition)
        .filter(
            ApprovalFlowDefinition.template_id == template.id,
            ApprovalFlowDefinition.flow_name == flow_seed["flow_name"],
            ApprovalFlowDefinition.tenant_id == tenant_id
            if tenant_id is not None
            else True,
        )
        .first()
    )
    if not flow:
        flow = ApprovalFlowDefinition(
            template_id=template.id,
            flow_name=flow_seed["flow_name"],
            tenant_id=tenant_id,
        )
        db.add(flow)

    flow.description = flow_seed.get("description")
    flow.is_default = bool(flow_seed.get("is_default", False))
    flow.version = 1
    flow.is_active = True
    flow.created_by = flow.created_by or admin_id
    db.flush()
    return flow


def _upsert_node(
    db: Session,
    flow: ApprovalFlowDefinition,
    node_seed: dict[str, Any],
    admin_id: int | None,
) -> ApprovalNodeDefinition:
    node = (
        db.query(ApprovalNodeDefinition)
        .filter(
            ApprovalNodeDefinition.flow_id == flow.id,
            ApprovalNodeDefinition.node_code == node_seed["node_code"],
        )
        .first()
    )
    if not node:
        node = ApprovalNodeDefinition(
            flow_id=flow.id, node_code=node_seed["node_code"], tenant_id=flow.tenant_id
        )
        db.add(node)

    approver_type, approver_config = _approver_fields(admin_id)
    if (
        flow.tenant_id is not None
        and not admin_id
        and node_seed["node_code"].startswith(("QUOTE_", "CONTRACT_", "TIMESHEET_"))
    ):
        # 若创建公司时管理员尚未落库，只从该公司的管理角色查找实际办理人。
        approver_config = {
            "role_codes": ["TENANT_ADMIN", "ADMIN"],
            "tenant_admin_if_empty": True,
        }
    node.node_name = node_seed["node_name"]
    node.node_order = node_seed["node_order"]
    node.node_type = node_seed.get("node_type", "APPROVAL")
    node.approval_mode = node_seed.get("approval_mode", "SINGLE")
    node.is_active = True
    node.approver_type = approver_type
    node.approver_config = approver_config
    node.notify_config = node.notify_config or {}
    db.flush()
    return node


def _upsert_routing_rule(
    db: Session,
    template: ApprovalTemplate,
    flow_by_name: dict[str, ApprovalFlowDefinition],
    rule_seed: dict[str, Any],
    admin_id: int | None,
) -> ApprovalRoutingRule:
    target = flow_by_name[rule_seed["flow_name"]]
    rule = (
        db.query(ApprovalRoutingRule)
        .filter(
            ApprovalRoutingRule.template_id == template.id,
            ApprovalRoutingRule.rule_name == rule_seed["rule_name"],
            ApprovalRoutingRule.tenant_id == target.tenant_id
            if target.tenant_id is not None
            else True,
        )
        .first()
    )
    if not rule:
        rule = ApprovalRoutingRule(
            template_id=template.id,
            rule_name=rule_seed["rule_name"],
            tenant_id=target.tenant_id,
        )
        db.add(rule)

    rule.flow_id = target.id
    rule.rule_order = rule_seed["rule_order"]
    rule.description = rule_seed.get("description")
    rule.conditions = rule_seed["conditions"]
    rule.is_active = True
    rule.created_by = rule.created_by or admin_id
    db.flush()
    return rule


SALES_TEMPLATE_CODES = frozenset({"SALES_QUOTE_APPROVAL", "SALES_CONTRACT_APPROVAL"})


def _install_children(db, template, seed, admin_id, counts, tenant_id=None):
    flows = {}
    for spec in seed["flows"]:
        flow = _upsert_flow(db, template, spec, admin_id, tenant_id)
        flows[flow.flow_name] = flow
        counts["flows"] += 1
        for node in spec["nodes"]:
            _upsert_node(db, flow, node, admin_id)
            counts["nodes"] += 1
    for rule in seed.get("routing_rules", []):
        _upsert_routing_rule(db, template, flows, rule, admin_id)
        counts["routing_rules"] += 1


def _local_admin(db, tenant_id):
    # 沿用默认审批人的选择方式，但不能将其他租户或平台管理员设为本公司审批人。
    row = (
        db.query(User.id)
        .filter(
            User.tenant_id == tenant_id,
            User.is_active.is_(True),
            (User.username == "admin") | User.is_tenant_admin.is_(True),
        )
        .order_by((User.username == "admin").desc(), User.id)
        .first()
    )
    return row[0] if row else None


def init_sales_approval_seeds(
    db: Session, *, tenant_id: int | None = None
) -> dict[str, int]:
    """按公司初始化销售审批，保留原有自定义流程。"""
    return _scoped_seeds(db,SALES_TEMPLATE_CODES,tenant_id)


def init_timesheet_approval_seeds(db:Session,*,tenant_id:int|None=None)->dict[str,int]:
    return _scoped_seeds(db,{"TIMESHEET_APPROVAL"},tenant_id)


def _scoped_seeds(db,codes,tenant_id):
    """模板编码全局唯一。审批流程、节点和路由按公司独立创建，不覆盖已有配置。"""
    from app.core.middleware.tenant_middleware import get_current_tenant_id

    current = get_current_tenant_id()
    if current is not None and tenant_id is not None and tenant_id != current:
        raise ValueError("不能跨公司初始化审批")
    scope = tenant_id if tenant_id is not None else current
    # TEN-03 的旧 SQLite 数据使用 active，新库使用 ACTIVE。仅兼容这两种启用值。
    active = TenantStatus.ACTIVE.value
    tenants = db.query(Tenant.id).filter(Tenant.status.in_((active, active.lower())))
    if scope is not None:
        tenants = tenants.filter(Tenant.id == scope)
    ids = [row[0] for row in tenants.order_by(Tenant.id)]
    counts = {"templates": 0, "flows": 0, "nodes": 0, "routing_rules": 0}
    for seed in APPROVAL_WORKFLOW_SEEDS:
        if seed["template_code"] not in codes:
            continue
        template = (
            db.query(ApprovalTemplate)
            .filter(ApprovalTemplate.template_code == seed["template_code"])
            .with_for_update()
            .first()
        )
        if template is None:
            # 启动时不依赖 HTTP 租户上下文。无公司时只准备可共享的模板头。
            template = _upsert_template(db, seed, None)
            counts["templates"] += 1
        elif (
            not template.is_active
            or not template.is_published
            or template.entity_type != seed["entity_type"]
            or template.template_name != seed["template_name"]
            or template.version != 1
        ):
            # 已停用、未发布、升级过或用户自建的模板由管理员维护。
            continue
        for tid in ids:
            if template.tenant_id not in (None, tid):
                continue
            existing = (
                db.query(ApprovalFlowDefinition.id)
                .filter(
                    ApprovalFlowDefinition.template_id == template.id,
                    ApprovalFlowDefinition.tenant_id == tid,
                )
                .first()
            )
            if existing:
                continue
            # 已有公司配置一律保留，包括原先停用的节点及自定义审批人。
            # 历史无归属的节点不能参与审批，也不能根据名称修改其所属公司。
            _install_children(db, template, seed, _local_admin(db, tid), counts, tid)
    return counts


def _repair_quote_margin_routing_units(db: Session) -> int:
    """
    修复历史种子把毛利率小数（0.1）与百分数混用的问题。

    统一为百分数口径：低于红线阈值（默认 20）走红灯特批流。
    """
    from app.core.config import settings

    threshold = float(settings.SALES_GROSS_MARGIN_THRESHOLD)
    warning = float(settings.SALES_GROSS_MARGIN_WARNING)
    repaired = 0
    template = (
        db.query(ApprovalTemplate)
        .filter(ApprovalTemplate.template_code == "SALES_QUOTE_APPROVAL")
        .first()
    )
    if not template:
        return 0

    rules = (
        db.query(ApprovalRoutingRule)
        .filter(ApprovalRoutingRule.template_id == template.id)
        .all()
    )
    for rule in rules:
        conditions = rule.conditions
        if not isinstance(conditions, dict):
            continue
        items = conditions.get("items")
        if not isinstance(items, list):
            continue
        changed = False
        new_items = []
        for item in items:
            if not isinstance(item, dict):
                new_items.append(item)
                continue
            field = str(item.get("field") or "")
            value = item.get("value")
            updated = dict(item)
            if "gross_margin" in field and value in (0.1, 0.10, "0.1"):
                updated["value"] = threshold
                changed = True
            elif (
                rule.rule_name == "黄灯低毛利报价"
                and "gross_margin" in field
                and value in (0.25, 0.2, "0.25", "0.2")
            ):
                updated["value"] = warning
                changed = True
            new_items.append(updated)
        if changed:
            rule.conditions = {**conditions, "items": new_items}
            repaired += 1
    if repaired:
        db.flush()
    return repaired


def init_approval_workflow_seeds(db: Session) -> dict[str, int]:
    """初始化系统审批。销售、工时模板按租户补齐，其他模板保持原有初始化方式。"""
    counts = init_sales_approval_seeds(db)
    for k, v in init_timesheet_approval_seeds(db).items():
        counts[k] += v
    admin_id = _admin_user_id(db)
    for seed in APPROVAL_WORKFLOW_SEEDS:
        if seed["template_code"] in SALES_TEMPLATE_CODES | {"TIMESHEET_APPROVAL"}:
            continue
        template = _upsert_template(db, seed, admin_id)
        counts["templates"] += 1
        _install_children(db, template, seed, admin_id, counts)
    counts["repaired_margin_rules"] = _repair_quote_margin_routing_units(db)
    return counts
