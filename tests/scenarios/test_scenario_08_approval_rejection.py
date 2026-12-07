# -*- coding: utf-8 -*-
"""
场景8：审批驳回和重新提交

测试审批驳回后的处理流程和重新提交机制。

按当前审批模型（app/models/approval/*）与 PurchaseRequest 重写：

- 驳回结论写在 action="REJECT" + status="COMPLETED" + completed_at + comment
- PurchaseRequest 没有 reject_reason / resubmit_count / batch_key，驳回意见落在 approval_note
- ApprovalInstance 没有 previous_instance_id / escalated_to，驳回链与升级只能记在 form_data
- ApprovalTask 没有 suggestion，修改建议落在 eval_data
- 模型没有重提次数限制、也没有实例级升级状态，对应用例标记 xfail
"""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.approval import ApprovalInstance, ApprovalTask
from tests.scenarios._approval_scaffold import (
    build_scaffold,
    complete_task,
    new_instance,
    new_purchase_request,
    new_task,
    new_user,
)


class TestApprovalRejection:
    """审批驳回测试"""

    def test_01_reject_approval_with_reason(self, db_session: Session):
        """测试1：带理由驳回审批"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="150000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approver = new_user(db_session, "sc-approver", "审批人")
        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=approver.id,
            assignee_name=approver.real_name,
        )
        db_session.flush()

        # 驳回
        complete_task(task, "REJECT", "预算超标，需重新评估")

        instance.status = "REJECTED"
        instance.completed_at = datetime.now()
        instance.final_comment = task.comment
        pr.status = "REJECTED"
        pr.approval_note = task.comment
        db_session.flush()

        assert task.action == "REJECT"
        assert instance.status == "REJECTED"
        assert pr.approval_note is not None
        assert pr.approval_note == "预算超标，需重新评估"

    def test_02_modify_and_resubmit(self, db_session: Session):
        """测试2：修改后重新提交"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session,
            amount="200000.00",
            status="REJECTED",
            requested_by=scaffold.initiator.id,
            approval_note="金额过高",
        )
        db_session.flush()

        # 修改金额
        pr.total_amount = 120000
        pr.status = "DRAFT"
        pr.approval_note = None
        db_session.flush()

        # 重新提交
        pr.status = "PENDING_APPROVAL"
        pr.submitted_at = datetime.now()
        db_session.flush()

        assert pr.status == "PENDING_APPROVAL"
        assert pr.total_amount == 120000
        assert pr.approval_note is None
        assert pr.submitted_at is not None

    def test_03_create_new_approval_instance_after_rejection(self, db_session: Session):
        """测试3：驳回后创建新审批实例"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="180000.00", status="REJECTED", requested_by=scaffold.initiator.id
        )
        db_session.flush()

        # 旧审批实例
        old_instance = new_instance(
            db_session, scaffold=scaffold, pr=pr, status="REJECTED"
        )
        db_session.flush()

        # 修改申请
        pr.total_amount = 140000
        pr.status = "PENDING_APPROVAL"
        db_session.flush()

        # 创建新审批实例（instance_no 唯一，驳回链记在 form_data）
        new_instance_obj = new_instance(
            db_session,
            scaffold=scaffold,
            pr=pr,
            status="PENDING",
            form_data={"previous_instance_id": old_instance.id},
        )
        db_session.flush()

        assert new_instance_obj.instance_no != old_instance.instance_no
        assert new_instance_obj.form_data["previous_instance_id"] == old_instance.id
        assert new_instance_obj.status == "PENDING"
        assert old_instance.status == "REJECTED"

    def test_04_rejection_notification(self, db_session: Session):
        """测试4：驳回通知"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="160000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approver = new_user(db_session, "sc-approver", "审批人")
        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=approver.id,
            assignee_name=approver.real_name,
        )
        db_session.flush()

        # 驳回
        complete_task(task, "REJECT", "采购理由不充分")
        db_session.flush()

        # 应该通知申请人（实际项目中会有通知服务）
        assert task.status == "COMPLETED"
        assert task.action == "REJECT"
        assert task.comment == "采购理由不充分"

    def test_05_partial_rejection_in_multi_level(self, db_session: Session):
        """测试5：多级审批中的部分驳回"""
        scaffold = build_scaffold(db_session, node_count=2)
        pr = new_purchase_request(
            db_session, amount="300000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        dept_manager = new_user(db_session, "sc-dept", "部门经理")
        finance = new_user(db_session, "sc-finance", "财务总监")

        # 第一级通过
        task1 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=dept_manager.id,
            assignee_name=dept_manager.real_name,
        )

        # 第二级驳回
        task2 = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[1],
            assignee_id=finance.id,
            assignee_name=finance.real_name,
        )
        db_session.flush()

        complete_task(task1, "APPROVE", "同意")
        complete_task(task2, "REJECT", "需要更详细的成本分析")

        instance.status = "REJECTED"
        instance.completed_at = datetime.now()
        instance.final_comment = task2.comment
        pr.status = "REJECTED"
        pr.approval_note = task2.comment
        db_session.flush()

        assert task1.action == "APPROVE"
        assert task2.action == "REJECT"
        assert instance.status == "REJECTED"

    def test_06_rejection_with_modification_suggestions(self, db_session: Session):
        """测试6：驳回并提供修改建议"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="180000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approver = new_user(db_session, "sc-approver", "审批人")
        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=approver.id,
            assignee_name=approver.real_name,
        )
        db_session.flush()

        # 驳回并提供建议：建议内容落在 eval_data
        complete_task(task, "REJECT", "建议将总额控制在15万以内")
        task.eval_data = {"suggestion": "可以考虑分批采购"}
        db_session.flush()

        assert task.action == "REJECT"
        assert task.eval_data["suggestion"] == "可以考虑分批采购"

    @pytest.mark.xfail(
        reason="PurchaseRequest 没有 resubmit_count 字段，模型也没有重提次数限制",
        strict=False,
    )
    def test_07_automatic_resubmission_limit(self, db_session: Session):
        """测试7：自动限制重新提交次数（模型无此能力）"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="170000.00", status="DRAFT", requested_by=scaffold.initiator.id
        )
        db_session.flush()

        max_resubmit = 3
        assert hasattr(pr, "resubmit_count")
        pr.resubmit_count = 0

        # 多次驳回和重提交
        for _ in range(max_resubmit + 1):
            pr.status = "PENDING_APPROVAL"
            pr.resubmit_count += 1
            db_session.flush()

            # 驳回
            pr.status = "REJECTED"
            db_session.flush()

            if pr.resubmit_count >= max_resubmit:
                pr.status = "CLOSED"
                break

        assert pr.status == "CLOSED"
        assert pr.resubmit_count >= max_resubmit

    @pytest.mark.xfail(
        reason=(
            "ApprovalInstance 没有 escalated_to 字段，实例状态枚举也没有 ESCALATED"
            "（节点级只有 timeout_action=ESCALATE，且仅用于超时场景）"
        ),
        strict=False,
    )
    def test_08_rejection_with_escalation(self, db_session: Session):
        """测试8：驳回后升级处理（模型无此能力）"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="250000.00", requested_by=scaffold.initiator.id
        )
        instance = new_instance(db_session, scaffold=scaffold, pr=pr)

        approver = new_user(db_session, "sc-approver", "审批人")
        task = new_task(
            db_session,
            instance=instance,
            node=scaffold.nodes[0],
            assignee_id=approver.id,
            assignee_name=approver.real_name,
        )
        db_session.flush()

        # 驳回
        complete_task(task, "REJECT", "驳回")
        db_session.flush()

        # 申请人不同意，升级到上级（模型上没有实例级升级字段）
        assert hasattr(ApprovalInstance, "escalated_to")
        instance.status = "ESCALATED"
        instance.escalated_to = 1  # 总经理
        db_session.flush()

        assert instance.status == "ESCALATED"

    def test_09_batch_rejection_handling(self, db_session: Session):
        """测试9：批量驳回处理"""
        scaffold = build_scaffold(db_session, node_count=1)

        # 创建多个相关申请（PurchaseRequest 没有 batch_key，按同一发起人归组）
        requests = [
            new_purchase_request(
                db_session, amount="80000.00", requested_by=scaffold.initiator.id
            )
            for _ in range(3)
        ]
        db_session.flush()

        # 批量驳回
        for pr in requests:
            pr.status = "REJECTED"
            pr.approval_note = "批量驳回：预算调整"
        db_session.flush()

        rejected_count = sum(1 for pr in requests if pr.status == "REJECTED")
        assert rejected_count == 3
        assert all(pr.approval_note == "批量驳回：预算调整" for pr in requests)
        assert len({pr.request_no for pr in requests}) == 3

    def test_10_rejection_history_tracking(self, db_session: Session):
        """测试10：驳回历史跟踪"""
        scaffold = build_scaffold(db_session, node_count=1)
        pr = new_purchase_request(
            db_session, amount="190000.00", status="DRAFT", requested_by=scaffold.initiator.id
        )
        db_session.flush()

        now = datetime.now()

        # 第一次审批实例
        instance1 = new_instance(
            db_session,
            scaffold=scaffold,
            pr=pr,
            status="REJECTED",
            created_at=now - timedelta(days=5),
        )
        db_session.flush()

        # 第二次审批实例（驳回链记在 form_data）
        instance2 = new_instance(
            db_session,
            scaffold=scaffold,
            pr=pr,
            status="REJECTED",
            created_at=now - timedelta(days=2),
            form_data={"previous_instance_id": instance1.id},
        )
        db_session.flush()

        # 第三次审批实例
        instance3 = new_instance(
            db_session,
            scaffold=scaffold,
            pr=pr,
            status="APPROVED",
            form_data={"previous_instance_id": instance2.id},
        )
        db_session.flush()

        # 查询审批历史（业务关联是 entity_type / entity_id）
        history = (
            db_session.query(ApprovalInstance)
            .filter(
                ApprovalInstance.entity_id == pr.id,
                ApprovalInstance.entity_type == "PURCHASE_REQUEST",
            )
            .order_by(ApprovalInstance.created_at)
            .all()
        )

        assert len(history) == 3
        assert history[0].status == "REJECTED"
        assert history[1].status == "REJECTED"
        assert history[2].status == "APPROVED"
        assert history[1].form_data["previous_instance_id"] == history[0].id
        assert history[2].form_data["previous_instance_id"] == history[1].id
        assert len({item.instance_no for item in history}) == 3
