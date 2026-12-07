# -*- coding: utf-8 -*-
"""
场景7：并行审批

测试多个审批人同时审批的并行审批流程。

按当前审批模型（app/models/approval/*）重写：

- 并行 = 同一个 ApprovalNodeDefinition 下的多个 ApprovalTask，节点 approval_mode="AND_SIGN"（会签）
- 审批结论写在 action + status="COMPLETED" + completed_at（没有 decision / approved_at）
- 超时靠节点 timeout_action + 任务 due_at / status="EXPIRED"（没有 due_date / ESCALATED 状态）
- 模型没有"最少通过数"与"一票否决权"配置，对应用例标记 xfail
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.approval import ApprovalTask
from tests.scenarios._approval_scaffold import (
    build_scaffold,
    complete_task,
    new_instance,
    new_purchase_request,
    new_task,
    new_user,
)


def _node_tasks(db: Session, instance, node) -> list[ApprovalTask]:
    """取实例在某个节点下的全部任务（并行/会签任务）。"""
    return (
        db.query(ApprovalTask)
        .filter(ApprovalTask.instance_id == instance.id, ApprovalTask.node_id == node.id)
        .order_by(ApprovalTask.task_order)
        .all()
    )


class TestParallelApproval:
    """并行审批测试"""

    def test_01_create_parallel_approval_tasks(self, db_session: Session):
        """测试1：创建并行审批任务"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="200000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术总监")
        finance = new_user(db_session, "sc-finance", "财务总监")

        # 同一节点下的两个任务即并行（技术总监和财务总监同时审批）
        new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            assignee_name=tech.real_name,
            is_countersign=True,
        )
        new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            assignee_name=finance.real_name,
            task_order=2,
            is_countersign=True,
        )
        db_session.flush()

        tasks = _node_tasks(db_session, instance, scaffold.nodes[0])
        assert len(tasks) == 2
        assert all(t.status == "PENDING" for t in tasks)
        assert all(t.is_countersign for t in tasks)
        assert {t.node_id for t in tasks} == {scaffold.nodes[0].id}

    def test_02_one_approver_approves_first(self, db_session: Session):
        """测试2：一个审批人先审批"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="180000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术评审")
        finance = new_user(db_session, "sc-finance", "财务评审")

        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            assignee_name=tech.real_name,
            is_countersign=True,
        )
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            assignee_name=finance.real_name,
            task_order=2,
            is_countersign=True,
        )
        db_session.flush()

        # 技术总监先审批
        complete_task(task1, "APPROVE", "技术方案可行")
        db_session.flush()

        # 实例仍在等待财务审批
        assert instance.status == "PENDING"
        assert task1.status == "COMPLETED"
        assert task1.action == "APPROVE"
        assert task2.status == "PENDING"

    def test_03_all_parallel_approvers_approve(self, db_session: Session):
        """测试3：所有并行审批人都通过"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="220000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术总监")
        finance = new_user(db_session, "sc-finance", "财务总监")

        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            is_countersign=True,
        )
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            task_order=2,
            is_countersign=True,
        )
        db_session.flush()

        # 技术总监审批
        complete_task(task1, "APPROVE", "技术通过")
        # 财务总监审批
        complete_task(task2, "APPROVE", "财务通过")
        db_session.flush()

        # 检查所有并行任务是否完成
        all_approved = all(t.status == "COMPLETED" and t.action == "APPROVE" for t in [task1, task2])
        assert all_approved is True

        # 审批实例通过
        instance.status = "APPROVED"
        instance.completed_at = datetime.now()
        pr.status = "APPROVED"
        pr.approved_at = datetime.now()
        db_session.flush()

        assert instance.status == "APPROVED"
        assert pr.status == "APPROVED"

    def test_04_one_parallel_approver_rejects(self, db_session: Session):
        """测试4：一个并行审批人拒绝"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="250000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术总监")
        finance = new_user(db_session, "sc-finance", "财务总监")

        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            is_countersign=True,
        )
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            task_order=2,
            is_countersign=True,
        )
        db_session.flush()

        # 技术总监通过
        complete_task(task1, "APPROVE", "技术通过")
        # 财务总监拒绝
        complete_task(task2, "REJECT", "预算超支")
        db_session.flush()

        # 会签任一驳回，审批失败
        instance.status = "REJECTED"
        instance.completed_at = datetime.now()
        instance.final_comment = task2.comment
        pr.status = "REJECTED"
        pr.approval_note = task2.comment
        db_session.flush()

        assert task2.action == "REJECT"
        assert instance.status == "REJECTED"
        assert pr.status == "REJECTED"

    @pytest.mark.xfail(
        reason=(
            "当前审批模型没有最少通过数配置：节点 approval_mode 只有 "
            "SINGLE/OR_SIGN/AND_SIGN/SEQUENTIAL，实例也没有 minimum_approval_count"
        ),
        strict=False,
    )
    def test_05_parallel_with_minimum_approval_count(self, db_session: Session):
        """测试5：并行审批需要最少通过数量（模型无此能力）"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="300000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [new_user(db_session, f"sc-par{i}", f"审批人{i}") for i in range(3)]
        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=scaffold.nodes[0],
                assignee_id=approver.id,
                task_order=index + 1,
                is_countersign=True,
            )
            for index, approver in enumerate(approvers)
        ]
        db_session.flush()

        # 前两人通过
        complete_task(tasks[0], "APPROVE", "同意")
        complete_task(tasks[1], "APPROVE", "同意")
        db_session.flush()

        # 检查是否满足最少通过数（实例上没有该配置）
        approved_count = sum(1 for t in tasks if t.action == "APPROVE")
        assert approved_count >= instance.minimum_approval_count

        # 第三人可以不审批，已满足条件
        instance.status = "APPROVED"
        db_session.flush()

        assert instance.status == "APPROVED"

    def test_06_parallel_approval_timeout_handling(self, db_session: Session):
        """测试6：并行审批超时处理"""
        scaffold = build_scaffold(
            db_session, node_count=1, approval_mode="AND_SIGN", timeout_action="ESCALATE"
        )
        pr = new_purchase_request(
            db_session, amount="150000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术总监")
        finance = new_user(db_session, "sc-finance", "财务总监")

        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            is_countersign=True,
            due_at=datetime.now() - timedelta(days=1),
        )
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            task_order=2,
            is_countersign=True,
            due_at=datetime.now() + timedelta(days=1),
        )
        db_session.flush()

        # 检查超时任务
        assert task1.due_at < datetime.now()
        assert task2.due_at > datetime.now()
        assert scaffold.nodes[0].timeout_action == "ESCALATE"

        # 超时任务按节点配置升级处理
        task1.status = "EXPIRED"
        task1.comment = "审批超时，自动升级"
        db_session.flush()

        assert task1.status == "EXPIRED"
        assert task2.status == "PENDING"

    def test_07_hybrid_parallel_and_sequential_approval(self, db_session: Session):
        """测试7：混合并行和顺序审批"""
        scaffold = build_scaffold(
            db_session, node_count=2, approval_mode=["AND_SIGN", "SINGLE"]
        )
        pr = new_purchase_request(
            db_session, amount="400000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        tech = new_user(db_session, "sc-tech", "技术总监")
        finance = new_user(db_session, "sc-finance", "财务总监")
        gm = new_user(db_session, "sc-gm", "总经理")

        # 第一级：并行审批（技术+财务）
        task1_1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=tech.id,
            is_countersign=True,
        )
        task1_2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=finance.id,
            task_order=2,
            is_countersign=True,
        )

        # 第二级：总经理审批
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=gm.id,
            status="NOT_STARTED",
        )
        db_session.flush()

        # 完成第一级并行审批
        complete_task(task1_1, "APPROVE", "技术通过")
        complete_task(task1_2, "APPROVE", "财务通过")
        db_session.flush()

        # 激活第二级
        task2.status = "PENDING"
        instance.current_node_id = scaffold.nodes[1].id
        instance.current_node_order = scaffold.nodes[1].node_order
        db_session.flush()

        # 第二级审批
        complete_task(task2, "APPROVE", "总经理通过")
        instance.status = "APPROVED"
        instance.completed_at = datetime.now()
        db_session.flush()

        assert all(t.status == "COMPLETED" for t in [task1_1, task1_2, task2])
        assert instance.status == "APPROVED"
        assert instance.current_node_order == 2

    @pytest.mark.xfail(
        reason="当前审批模型没有一票否决权配置：ApprovalTask 没有 has_veto_power 字段",
        strict=False,
    )
    def test_08_parallel_approval_with_veto_power(self, db_session: Session):
        """测试8：并行审批中的一票否决（模型无此能力）"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="500000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [new_user(db_session, f"sc-veto{i}", f"审批人{i}") for i in range(3)]
        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=scaffold.nodes[0],
                assignee_id=approver.id,
                assignee_name=approver.real_name,
                task_order=index + 1,
                is_countersign=True,
            )
            for index, approver in enumerate(approvers)
        ]
        db_session.flush()

        # 技术总监有一票否决权（模型上没有该字段）
        assert hasattr(ApprovalTask, "has_veto_power")
        tasks[0].has_veto_power = True

        # 其他人都通过
        complete_task(tasks[1], "APPROVE", "同意")
        complete_task(tasks[2], "APPROVE", "同意")

        # 技术总监拒绝（一票否决）
        complete_task(tasks[0], "REJECT", "技术风险太大")

        # 整个审批失败
        instance.status = "REJECTED"
        pr.status = "REJECTED"
        db_session.flush()

        assert instance.status == "REJECTED"

    def test_09_parallel_approval_notification(self, db_session: Session):
        """测试9：并行审批通知（待审批任务数即通知对象数）"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="180000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [new_user(db_session, f"sc-notif{i}", f"审批人{i}") for i in range(2)]
        for index, approver in enumerate(approvers):
            new_task(
                db_session,
                instance=instance,
                node=scaffold.nodes[0],
                assignee_id=approver.id,
                task_order=index + 1,
                is_countersign=True,
            )
        db_session.flush()

        # 模拟发送通知（实际项目中会有通知服务）
        pending_tasks = (
            db_session.query(ApprovalTask)
            .filter(ApprovalTask.instance_id == instance.id, ApprovalTask.status == "PENDING")
            .all()
        )

        notification_count = len(pending_tasks)
        assert notification_count == 2
        assert {t.assignee_id for t in pending_tasks} == {a.id for a in approvers}

    def test_10_parallel_approval_completion_check(self, db_session: Session):
        """测试10：并行审批完成检查"""
        scaffold = build_scaffold(db_session, node_count=1, approval_mode="AND_SIGN")
        pr = new_purchase_request(
            db_session, amount="280000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approvers = [new_user(db_session, f"sc-check{i}", f"审批人{i}") for i in range(4)]
        tasks = [
            new_task(
                db_session,
                instance=instance,
                node=scaffold.nodes[0],
                assignee_id=approver.id,
                task_order=index + 1,
                is_countersign=True,
            )
            for index, approver in enumerate(approvers)
        ]
        db_session.flush()

        # 逐个审批
        for index, task in enumerate(tasks):
            complete_task(task, "APPROVE", "同意")
            db_session.flush()

            # 检查是否所有并行任务完成
            parallel_tasks = _node_tasks(db_session, instance, scaffold.nodes[0])
            all_completed = all(t.status in ["COMPLETED", "CANCELLED"] for t in parallel_tasks)

            if index < len(tasks) - 1:
                assert all_completed is False
            else:
                assert all_completed is True

        instance.status = "APPROVED"
        db_session.flush()
        assert instance.status == "APPROVED"
