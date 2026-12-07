# -*- coding: utf-8 -*-
"""场景测试共用的审批对象脚手架。

当前审批模型（`app/models/approval/*`）的硬约束：

- `ApprovalInstance` 必填 `instance_no`（唯一）、`template_id`、`flow_id`、`initiator_id`；
  业务关联用 `entity_type` / `entity_id`（不是 `business_type` / `business_id`）。
- `ApprovalTask` 必填 `instance_id`、`node_id`、`assignee_id`；任务序号是 `task_order`
  （同一节点内多个任务，如会签），多级顺序由 `ApprovalNodeDefinition.node_order` 表达。
- 审批结论写在 `action`（APPROVE / REJECT / RETURN）+ `status="COMPLETED"` + `completed_at`，
  没有 `decision` / `approved_at` 字段。
- 多级 / 并行 / 会签靠节点定义表达：`approval_mode` 取 SINGLE / OR_SIGN / AND_SIGN / SEQUENTIAL。
- 超时升级只有节点级 `timeout_action="ESCALATE"`，任务侧只有 `due_at` 与 `status="EXPIRED"`，
  没有 `due_date` / `escalated_to` / `escalation_note`。
- 委托 / 转审用 `assignee_type`（NORMAL / DELEGATED / TRANSFERRED）+ `original_assignee_id`。

所有唯一键（`request_no` / `instance_no` / `template_code` / `username`）都带随机后缀：
`db_session` fixture 只回滚未提交的更改，用例里 `commit()` 过的数据会留到会话结束，
跨用例、跨文件重号会撞唯一约束。

因此场景用例一律只用 `flush()`、不 `commit()`：数据留在当前事务里可查询，
用例结束随 fixture 回滚，既不会撞唯一约束，也不会污染同会话的其它测试。
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.approval import (
    ApprovalFlowDefinition,
    ApprovalInstance,
    ApprovalNodeDefinition,
    ApprovalTask,
    ApprovalTemplate,
)
from app.models.purchase import PurchaseRequest
from app.models.user import User


def _suffix() -> str:
    return uuid.uuid4().hex[:8].upper()


def new_user(db: Session, prefix: str, real_name: str) -> User:
    """创建唯一用户名的用户。"""
    user = User(
        username=f"{prefix}-{_suffix()}",
        password_hash="test",
        real_name=real_name,
        department="系统",
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user


def build_scaffold(
    db: Session,
    *,
    node_count: int = 1,
    approval_mode: "str | list[str]" = "SINGLE",
    timeout_action: Optional[str] = None,
    timeout_hours: Optional[int] = None,
    can_delegate: bool = True,
) -> SimpleNamespace:
    """建模板 + 流程 + N 个审批节点，返回 initiator / template / flow / nodes。"""
    suffix = _suffix()
    initiator = new_user(db, "sc-initiator", "发起人")

    template = ApprovalTemplate(
        template_code=f"SC-{suffix}",
        template_name="场景测试模板",
        category="TEST",
        entity_type="PURCHASE_REQUEST",
        is_active=True,
        is_published=True,
        created_by=initiator.id,
    )
    db.add(template)
    db.flush()

    flow = ApprovalFlowDefinition(
        template_id=template.id,
        flow_name="场景测试流程",
        is_default=True,
        is_active=True,
        created_by=initiator.id,
    )
    db.add(flow)
    db.flush()

    modes = approval_mode if isinstance(approval_mode, list) else [approval_mode] * node_count

    nodes = []
    for order in range(1, node_count + 1):
        node = ApprovalNodeDefinition(
            flow_id=flow.id,
            node_code=f"SC-{suffix}-N{order}",
            node_name=f"第{order}级审批",
            node_order=order,
            node_type="APPROVAL",
            approval_mode=modes[order - 1],
            approver_type="FIXED_USER",
            approver_config={"user_ids": []},
            can_delegate=can_delegate,
            is_active=True,
            timeout_action=timeout_action,
            timeout_hours=timeout_hours,
        )
        db.add(node)
        db.flush()
        nodes.append(node)

    return SimpleNamespace(
        initiator=initiator, template=template, flow=flow, nodes=nodes, suffix=suffix
    )


def new_purchase_request(
    db: Session,
    *,
    amount: str,
    status: str = "PENDING_APPROVAL",
    requested_by: Optional[int] = None,
    **extra: Any,
) -> PurchaseRequest:
    """创建采购申请（request_no 唯一）。"""
    pr = PurchaseRequest(
        request_no=f"PR-{_suffix()}",
        requested_by=requested_by,
        total_amount=Decimal(amount),
        status=status,
        created_by=requested_by,
        **extra,
    )
    db.add(pr)
    db.flush()
    return pr


def new_instance(
    db: Session,
    *,
    scaffold: SimpleNamespace,
    pr: PurchaseRequest,
    status: str = "PENDING",
    node: Optional[ApprovalNodeDefinition] = None,
    form_data: Optional[dict] = None,
    **extra: Any,
) -> ApprovalInstance:
    """创建审批实例（instance_no 唯一），默认停在第一个节点。"""
    current = node or scaffold.nodes[0]
    instance = ApprovalInstance(
        instance_no=f"AP-{_suffix()}",
        template_id=scaffold.template.id,
        flow_id=scaffold.flow.id,
        entity_type="PURCHASE_REQUEST",
        entity_id=pr.id,
        initiator_id=scaffold.initiator.id,
        status=status,
        current_node_id=current.id,
        current_node_order=current.node_order,
        form_data=form_data if form_data is not None else {},
        title=f"采购审批 {pr.request_no}",
        **extra,
    )
    db.add(instance)
    db.flush()
    return instance


def new_task(
    db: Session,
    *,
    instance: ApprovalInstance,
    node: ApprovalNodeDefinition,
    assignee_id: int,
    assignee_name: Optional[str] = None,
    status: str = "PENDING",
    task_order: int = 1,
    assignee_type: str = "NORMAL",
    **extra: Any,
) -> ApprovalTask:
    """创建审批任务。"""
    task = ApprovalTask(
        instance_id=instance.id,
        node_id=node.id,
        task_type="APPROVAL",
        task_order=task_order,
        assignee_id=assignee_id,
        assignee_name=assignee_name,
        assignee_type=assignee_type,
        status=status,
        **extra,
    )
    db.add(task)
    db.flush()
    return task


def complete_task(
    task: ApprovalTask,
    action: str,
    comment: Optional[str] = None,
    at: Optional[datetime] = None,
) -> None:
    """按当前契约落审批结论：status=COMPLETED + action + completed_at。"""
    task.status = "COMPLETED"
    task.action = action
    if comment is not None:
        task.comment = comment
    task.completed_at = at or datetime.now()
