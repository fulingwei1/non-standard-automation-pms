# -*- coding: utf-8 -*-
"""
场景6：多级审批流程

测试需要经过多个审批节点的复杂审批流程。

按当前审批模型（app/models/approval/*）重写，原用例假设的字段大多已不存在：

- ApprovalInstance 必填 template_id / flow_id / instance_no（唯一），业务关联是 entity_type / entity_id
- 审批结论写在 action + status="COMPLETED" + completed_at（没有 decision / approved_at）
- 多级顺序由 ApprovalNodeDefinition.node_order 表达；task_order 只是节点内任务序号（如会签）
- 会签用节点 approval_mode="AND_SIGN" + 任务 is_countersign
- 委托用 assignee_type="DELEGATED" + original_assignee_id
- 超时升级用节点 timeout_action="ESCALATE" + 任务 due_at / status="EXPIRED"
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.models.approval import (
    ApprovalCountersignResult,
    ApprovalNodeDefinition,
    ApprovalTask,
)
from tests.scenarios._approval_scaffold import (
    build_scaffold,
    complete_task,
    new_instance,
    new_purchase_request,
    new_task,
    new_user,
)


def _tasks_by_level(db: Session, instance) -> list[ApprovalTask]:
    """按节点顺序（多级）取实例下的任务。"""
    return (
        db.query(ApprovalTask)
        .join(ApprovalNodeDefinition, ApprovalTask.node_id == ApprovalNodeDefinition.id)
        .filter(ApprovalTask.instance_id == instance.id)
        .order_by(ApprovalNodeDefinition.node_order, ApprovalTask.task_order)
        .all()
    )


class TestMultiLevelApproval:
    """多级审批流程测试"""

    def test_01_create_multi_level_approval_instance(self, db_session: Session):
        """测试1：创建多级审批实例"""
        scaffold = build_scaffold(db_session, node_count=3)
        pr = new_purchase_request(
            db_session, amount="100000.00", requested_by=scaffold.initiator.id
        )

        instance = new_instance(db_session, scaffold=scaffold, pr=pr)
        db_session.flush()

        assert instance.id is not None
        assert instance.status == "PENDING"
        assert instance.entity_type == "PURCHASE_REQUEST"
        assert instance.entity_id == pr.id
        assert instance.template_id == scaffold.template.id
        assert instance.flow_id == scaffold.flow.id
        assert instance.current_node_order == 1

    def test_02_create_approval_tasks_chain(self, db_session: Session):
        """测试2：创建审批任务链"""
        scaffold = build_scaffold(db_session, node_count=3)
        pr = new_purchase_request(
            db_session, amount="150000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        dept_manager = new_user(db_session, "sc-dept", "部门经理")
        finance = new_user(db_session, "sc-finance", "财务总监")
        gm = new_user(db_session, "sc-gm", "总经理")

        # 第一级：部门经理
        new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
            status="PENDING",
        )
        # 第二级：财务总监
        new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=finance.id,
            assignee_name=finance.real_name,
            status="NOT_STARTED",
        )
        # 第三级：总经理
        new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[2],
            assignee_id=gm.id,
            assignee_name=gm.real_name,
            status="NOT_STARTED",
        )
        db_session.flush()

        tasks = _tasks_by_level(db_session, instance)

        assert len(tasks) == 3
        assert [t.node_id for t in tasks] == [n.id for n in scaffold.nodes]
        assert tasks[0].status == "PENDING"
        assert tasks[1].status == "NOT_STARTED"
        assert tasks[2].status == "NOT_STARTED"

    def test_03_first_level_approval(self, db_session: Session):
        """测试3：第一级审批通过"""
        scaffold = build_scaffold(db_session, node_count=2)
        pr = new_purchase_request(
            db_session, amount="120000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        dept_manager = new_user(db_session, "sc-dept", "部门经理审批")
        finance = new_user(db_session, "sc-finance", "财务总监审批")

        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
        )
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=finance.id,
            assignee_name=finance.real_name,
            status="NOT_STARTED",
        )
        db_session.flush()

        # 第一级审批通过
        complete_task(task1, "APPROVE", "同意采购")

        # 激活下一级审批
        task2.status = "PENDING"
        db_session.flush()

        assert task1.status == "COMPLETED"
        assert task1.action == "APPROVE"
        assert task1.completed_at is not None
        assert task2.status == "PENDING"

    def test_04_sequential_approval_completion(self, db_session: Session):
        """测试4：顺序审批完成"""
        scaffold = build_scaffold(db_session, node_count=3)
        pr = new_purchase_request(
            db_session, amount="180000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [
            new_user(db_session, "sc-dept", "部门经理"),
            new_user(db_session, "sc-finance", "财务总监"),
            new_user(db_session, "sc-gm", "总经理"),
        ]
        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=node,
                assignee_id=approver.id,
                assignee_name=approver.real_name,
                status="PENDING" if index == 0 else "NOT_STARTED",
            )
            for index, (node, approver) in enumerate(zip(scaffold.nodes, approvers))
        ]
        db_session.flush()

        # 逐级审批：每完成一级就激活下一级
        for index, task in enumerate(tasks):
            complete_task(task, "APPROVE", f"第{index + 1}级通过")
            if index + 1 < len(tasks):
                tasks[index + 1].status = "PENDING"
            db_session.flush()

        # 审批完成
        instance.status = "APPROVED"
        instance.completed_at = datetime.now()
        instance.final_approver_id = approvers[-1].id
        instance.final_comment = "三级审批全部通过"
        pr.status = "APPROVED"
        pr.approved_by = approvers[-1].id
        pr.approved_at = datetime.now()
        db_session.flush()

        assert all(t.status == "COMPLETED" and t.action == "APPROVE" for t in tasks)
        assert instance.status == "APPROVED"
        assert instance.final_approver_id == approvers[-1].id
        assert pr.status == "APPROVED"

    def test_05_approval_rejection_at_middle_level(self, db_session: Session):
        """测试5：中间级别审批驳回"""
        scaffold = build_scaffold(db_session, node_count=3)
        pr = new_purchase_request(
            db_session, amount="200000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [
            new_user(db_session, "sc-dept", "部门经理"),
            new_user(db_session, "sc-finance", "财务总监"),
            new_user(db_session, "sc-gm", "总经理"),
        ]
        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=node,
                assignee_id=approver.id,
                assignee_name=approver.real_name,
                status=status,
            )
            for node, approver, status in zip(
                scaffold.nodes, approvers, ["COMPLETED", "PENDING", "NOT_STARTED"]
            )
        ]
        complete_task(tasks[0], "APPROVE", "同意")
        db_session.flush()

        # 第二级审批驳回
        complete_task(tasks[1], "REJECT", "预算超支，需重新评估")

        # 终止后续审批
        tasks[2].status = "CANCELLED"

        # 审批实例驳回
        instance.status = "REJECTED"
        instance.completed_at = datetime.now()
        instance.final_comment = tasks[1].comment
        pr.status = "REJECTED"
        pr.approval_note = tasks[1].comment
        db_session.flush()

        assert tasks[1].status == "COMPLETED"
        assert tasks[1].action == "REJECT"
        assert tasks[2].status == "CANCELLED"
        assert instance.status == "REJECTED"
        assert pr.approval_note == "预算超支，需重新评估"

    def test_06_approval_with_countersignature(self, db_session: Session):
        """测试6：会签审批（同级多人）"""
        scaffold = build_scaffold(db_session, node_count=2, approval_mode=["SINGLE", "AND_SIGN"])
        pr = new_purchase_request(
            db_session, amount="250000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        dept_manager = new_user(db_session, "sc-dept", "部门经理")
        finance = new_user(db_session, "sc-finance", "财务总监")
        tech = new_user(db_session, "sc-tech", "技术总监")

        # 第一级：部门经理（单人）
        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
        )

        # 第二级：技术总监和财务总监会签
        task2a = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=finance.id,
            assignee_name="财务总监会签",
            is_countersign=True,
            countersign_weight=1,
        )
        task2b = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=tech.id,
            assignee_name="技术总监会签",
            task_order=2,
            is_countersign=True,
            countersign_weight=1,
        )
        db_session.flush()

        # 第一级通过
        complete_task(task1, "APPROVE", "同意")
        # 财务总监同意
        complete_task(task2a, "APPROVE", "财务同意")
        # 技术总监同意
        complete_task(task2b, "APPROVE", "技术同意")
        db_session.flush()

        # 会签结果统计
        result = ApprovalCountersignResult(
            instance_id=instance.id,
            node_id=scaffold.nodes[1].id,
            total_count=2,
            approved_count=2,
            rejected_count=0,
            pending_count=0,
            final_result="PASSED",
        )
        db_session.add(result)
        db_session.flush()

        countersign_tasks = (
            db_session.query(ApprovalTask)
            .filter(
                ApprovalTask.instance_id == instance.id,
                ApprovalTask.node_id == scaffold.nodes[1].id,
            )
            .all()
        )

        assert len(countersign_tasks) == 2
        assert all(t.is_countersign for t in countersign_tasks)
        assert all(t.status == "COMPLETED" and t.action == "APPROVE" for t in countersign_tasks)
        assert result.final_result == "PASSED"
        assert result.approved_count == result.total_count

    def test_07_approval_delegation(self, db_session: Session):
        """测试7：审批委托"""
        scaffold = build_scaffold(db_session, node_count=1, can_delegate=True)
        pr = new_purchase_request(
            db_session, amount="90000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        original = new_user(db_session, "sc-dept", "部门经理")
        delegate = new_user(db_session, "sc-delegate", "委托代理人")

        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=original.id,
            assignee_name=original.real_name,
        )
        db_session.flush()

        # 委托给其他人：assignee_type + original_assignee_id 记录委托关系
        task.assignee_type = "DELEGATED"
        task.original_assignee_id = original.id
        task.assignee_id = delegate.id
        task.assignee_name = delegate.real_name
        task.comment = "出差期间委托代理审批"
        db_session.flush()

        # 代理人审批
        complete_task(task, "APPROVE", "代理审批通过")
        db_session.flush()

        assert task.assignee_type == "DELEGATED"
        assert task.original_assignee_id == original.id
        assert task.assignee_id == delegate.id
        assert task.status == "COMPLETED"
        assert task.action == "APPROVE"

    def test_08_approval_with_conditional_routing(self, db_session: Session):
        """测试8：条件路由审批（小额单级、大额多级）"""
        # 金额小于10万，只需部门经理审批
        small_scaffold = build_scaffold(db_session, node_count=1)
        pr_small = new_purchase_request(
            db_session, amount="80000.00", requested_by=small_scaffold.initiator.id
        )
        instance_small = new_instance(db_session, scaffold=small_scaffold, pr=pr_small)
        dept_manager = new_user(db_session, "sc-dept", "部门经理")

        task_small = new_task(
            db_session,
            instance=instance_small,
            node=small_scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
        )
        complete_task(task_small, "APPROVE", "同意")
        instance_small.status = "APPROVED"
        instance_small.completed_at = datetime.now()
        pr_small.status = "APPROVED"
        db_session.flush()

        # 金额大于等于10万，需要多级审批
        large_scaffold = build_scaffold(db_session, node_count=3)
        pr_large = new_purchase_request(
            db_session, amount="150000.00", requested_by=large_scaffold.initiator.id
        )
        instance_large = new_instance(db_session, scaffold=large_scaffold, pr=pr_large)
        for index, node in enumerate(large_scaffold.nodes):
            new_task(
                db_session,
                instance=instance_large,
                node=node,
                assignee_id=dept_manager.id,
                assignee_name=dept_manager.real_name,
                status="PENDING" if index == 0 else "NOT_STARTED",
            )
        db_session.flush()

        assert len(_tasks_by_level(db_session, instance_small)) == 1
        assert len(_tasks_by_level(db_session, instance_large)) == 3
        assert instance_small.status == "APPROVED"
        assert instance_large.status == "PENDING"

    def test_09_approval_time_tracking(self, db_session: Session):
        """测试9：审批时间跟踪"""
        now = datetime.now()
        scaffold = build_scaffold(db_session, node_count=3)
        pr = new_purchase_request(
            db_session, amount="100000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(
            db_session, scaffold=scaffold, pr=pr, created_at=now - timedelta(days=5)
        )

        approver = new_user(db_session, "sc-approver", "审批人")
        starts = [now - timedelta(days=5), now - timedelta(days=4), now - timedelta(days=2)]
        ends = [now - timedelta(days=4), now - timedelta(days=2), now]

        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=node,
                assignee_id=approver.id,
                assignee_name=approver.real_name,
                created_at=start,
            )
            for node, start in zip(scaffold.nodes, starts)
        ]
        for task, end in zip(tasks, ends):
            complete_task(task, "APPROVE", at=end)

        instance.status = "APPROVED"
        instance.completed_at = ends[-1]
        db_session.flush()

        durations = [(task.completed_at - task.created_at).days for task in tasks]
        total_duration = (instance.completed_at - instance.created_at).days

        assert durations == [1, 2, 2]
        assert total_duration == 5

    def test_10_approval_with_auto_escalation(self, db_session: Session):
        """测试10：审批超时自动升级"""
        scaffold = build_scaffold(
            db_session, node_count=1, timeout_action="ESCALATE", timeout_hours=24
        )
        pr = new_purchase_request(
            db_session, amount="120000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        dept_manager = new_user(db_session, "sc-dept", "部门经理")
        gm = new_user(db_session, "sc-gm", "总经理")

        # 审批任务超时（节点配置 timeout_action=ESCALATE）
        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
            created_at=datetime.now() - timedelta(days=3),
            due_at=datetime.now() - timedelta(days=1),
        )
        db_session.flush()

        assert task.due_at < datetime.now()
        assert scaffold.nodes[0].timeout_action == "ESCALATE"

        # 超时任务标记为已超时，并升级给上级
        task.status = "EXPIRED"
        task.comment = "审批超时，自动升级"
        escalated = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=gm.id,
            assignee_name=gm.real_name,
            task_order=2,
            assignee_type="TRANSFERRED",
            original_assignee_id=dept_manager.id,
        )
        db_session.flush()

        # 上级审批
        complete_task(escalated, "APPROVE", "上级审批通过")
        instance.status = "APPROVED"
        instance.completed_at = datetime.now()
        instance.final_approver_id = gm.id
        db_session.flush()

        assert task.status == "EXPIRED"
        assert escalated.assignee_type == "TRANSFERRED"
        assert escalated.original_assignee_id == dept_manager.id
        assert escalated.action == "APPROVE"
        assert instance.status == "APPROVED"
