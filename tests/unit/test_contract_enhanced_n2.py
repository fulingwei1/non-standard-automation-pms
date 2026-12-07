# -*- coding: utf-8 -*-
"""
合同增强服务 N2 深度覆盖测试
覆盖: approve_contract, reject_contract, 状态流转, void_contract,
      get_pending_approvals, 条款/附件管理, get_contract_stats,
      金额重新计算
"""
from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest

from app.services.sales.contract_enhanced import ContractEnhancedService

# ======================= approve_contract =======================


class TestApproveContract:
    """approve_contract 旧审批记录入口已下线：一律抛 ValueError，且不读写数据库。"""

    @pytest.mark.parametrize(
        "approval_status",
        [None, "pending", "approved", "rejected"],
        ids=["not_found", "pending", "approved", "rejected"],
    )
    def test_retired_entry_rejects_any_approval_state(self, approval_status):
        """无论旧审批记录是否存在、处于何状态，入口都直接拒绝。"""
        db = MagicMock()
        approval = None
        if approval_status is not None:
            approval = MagicMock()
            approval.approval_status = approval_status
        db.query.return_value.filter.return_value.first.return_value = approval

        with pytest.raises(ValueError, match="旧合同审批记录入口已下线"):
            ContractEnhancedService.approve_contract(db, 1, 1, user_id=5, opinion="OK")

        db.query.assert_not_called()
        db.commit.assert_not_called()
        if approval is not None:
            assert approval.approval_status == approval_status

    def test_error_message_points_to_unified_task_id(self):
        """异常文案必须引导到统一审批任务ID入口。"""
        db = MagicMock()
        with pytest.raises(ValueError) as exc_info:
            ContractEnhancedService.approve_contract(db, 1, 1, user_id=1)
        assert "统一审批任务ID" in str(exc_info.value)

    def test_retired_entry_does_not_mutate_approval(self):
        """已下线：不得改写审批记录。"""
        db = MagicMock()
        approval = MagicMock()
        approval.approval_status = "pending"
        db.query.return_value.filter.return_value.first.return_value = approval

        with pytest.raises(ValueError, match="已下线"):
            ContractEnhancedService.approve_contract(db, 1, 1, user_id=5, opinion="OK")

        assert approval.approval_status == "pending"
        assert approval.approver_id != 5
        assert approval.approval_opinion != "OK"
        db.commit.assert_not_called()

    def test_retired_entry_does_not_change_contract_status(self):
        """已下线：不得把合同推进到已审批状态。"""
        db = MagicMock()
        contract = MagicMock()
        contract.status = "approving"
        db.query.return_value.filter.return_value.first.return_value = contract

        with pytest.raises(ValueError, match="已下线"):
            ContractEnhancedService.approve_contract(db, 1, 1, user_id=1)

        assert contract.status == "approving"
        db.commit.assert_not_called()


# ======================= reject_contract =======================


class TestRejectContract:
    """reject_contract 旧审批记录入口已下线：一律抛 ValueError，且不读写数据库。"""

    @pytest.mark.parametrize(
        "approval_status",
        [None, "pending", "approved", "rejected"],
        ids=["not_found", "pending", "approved", "rejected"],
    )
    def test_retired_entry_rejects_any_approval_state(self, approval_status):
        """无论旧审批记录是否存在、处于何状态，入口都直接拒绝。"""
        db = MagicMock()
        approval = None
        if approval_status is not None:
            approval = MagicMock()
            approval.approval_status = approval_status
        db.query.return_value.filter.return_value.first.return_value = approval

        with pytest.raises(ValueError, match="旧合同审批记录入口已下线"):
            ContractEnhancedService.reject_contract(db, 1, 1, user_id=2, opinion="不合规")

        db.query.assert_not_called()
        db.commit.assert_not_called()
        if approval is not None:
            assert approval.approval_status == approval_status

    def test_retired_entry_rejects_processed_approval(self):
        """已处理过的审批记录同样走停用入口。"""
        db = MagicMock()
        approval = MagicMock()
        approval.approval_status = "rejected"
        db.query.return_value.filter.return_value.first.return_value = approval

        with pytest.raises(ValueError, match="已下线"):
            ContractEnhancedService.reject_contract(db, 1, 1, user_id=1, opinion="no")

        assert approval.approval_status == "rejected"
        db.commit.assert_not_called()

    def test_retired_entry_does_not_revert_contract_to_draft(self):
        """已下线：不得把合同退回草稿。"""
        db = MagicMock()
        approval = MagicMock()
        approval.approval_status = "pending"
        contract = MagicMock()
        contract.status = "approving"
        db.query.return_value.filter.return_value.first.return_value = contract

        with pytest.raises(ValueError, match="已下线"):
            ContractEnhancedService.reject_contract(db, 1, 1, user_id=2, opinion="不合规")

        assert approval.approval_status == "pending"
        assert approval.approver_id != 2
        assert contract.status == "approving"
        db.commit.assert_not_called()


# ======================= mark_as_signed =======================


class TestMarkAsSigned:
    def test_raises_when_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="合同不存在"):
            ContractEnhancedService.mark_as_signed(db, 999)

    def test_raises_when_not_approved(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "draft"
        db.query.return_value.filter.return_value.first.return_value = c
        with pytest.raises(ValueError, match="只能标记已审批的合同为已签署"):
            ContractEnhancedService.mark_as_signed(db, 1)

    def test_sets_status_to_signed(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "approved"
        db.query.return_value.filter.return_value.first.return_value = c
        ContractEnhancedService.mark_as_signed(db, 1)
        assert c.status == "SIGNED"
        db.commit.assert_called_once()


# ======================= mark_as_executing =======================


class TestMarkAsExecuting:
    def test_raises_when_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="合同不存在"):
            ContractEnhancedService.mark_as_executing(db, 999)

    def test_raises_when_not_signed(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "approved"
        db.query.return_value.filter.return_value.first.return_value = c
        with pytest.raises(ValueError, match="只能标记已签署的合同为执行中"):
            ContractEnhancedService.mark_as_executing(db, 1)

    def test_sets_status_to_executing(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "signed"
        db.query.return_value.filter.return_value.first.return_value = c
        ContractEnhancedService.mark_as_executing(db, 1)
        assert c.status == "EXECUTING"


# ======================= mark_as_completed =======================


class TestMarkAsCompleted:
    def test_raises_when_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="合同不存在"):
            ContractEnhancedService.mark_as_completed(db, 999)

    def test_raises_when_not_executing(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "signed"
        db.query.return_value.filter.return_value.first.return_value = c
        with pytest.raises(ValueError, match="只能标记执行中的合同为已完成"):
            ContractEnhancedService.mark_as_completed(db, 1)

    def test_sets_status_to_completed(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "executing"
        db.query.return_value.filter.return_value.first.return_value = c
        ContractEnhancedService.mark_as_completed(db, 1)
        assert c.status == "COMPLETED"


# ======================= void_contract =======================


class TestVoidContract:
    def test_raises_when_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(ValueError, match="合同不存在"):
            ContractEnhancedService.void_contract(db, 999)

    def test_raises_when_already_completed(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "completed"
        db.query.return_value.filter.return_value.first.return_value = c
        with pytest.raises(ValueError, match="已完成的合同不能作废"):
            ContractEnhancedService.void_contract(db, 1)

    def test_voids_draft_contract(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "draft"
        db.query.return_value.filter.return_value.first.return_value = c
        ContractEnhancedService.void_contract(db, 1)
        assert c.status == "CANCELLED"
        db.commit.assert_called_once()

    def test_voids_executing_contract(self):
        db = MagicMock()
        c = MagicMock()
        c.status = "executing"
        db.query.return_value.filter.return_value.first.return_value = c
        ContractEnhancedService.void_contract(db, 1)
        assert c.status == "CANCELLED"


# ======================= get_pending_approvals =======================


class TestGetPendingApprovals:
    """待办列表已委托统一审批服务，取 (items, total) 中的 items。"""

    @patch("app.services.sales.contract_enhanced.UnifiedContractApprovalService")
    def test_returns_pending_approvals(self, mock_service_cls):
        db = MagicMock()
        items = [{"task_id": 1}, {"task_id": 2}]
        mock_service_cls.return_value.get_pending_tasks.return_value = (items, 2)

        result = ContractEnhancedService.get_pending_approvals(db, user_id=7)

        assert result == items
        mock_service_cls.assert_called_once_with(db)
        mock_service_cls.return_value.get_pending_tasks.assert_called_once_with(user_id=7)

    @patch("app.services.sales.contract_enhanced.UnifiedContractApprovalService")
    def test_returns_empty_list_when_none(self, mock_service_cls):
        db = MagicMock()
        mock_service_cls.return_value.get_pending_tasks.return_value = ([], 0)

        result = ContractEnhancedService.get_pending_approvals(db, user_id=1)

        assert result == []


# ======================= 条款管理 =======================


class TestContractTerms:
    @patch("app.services.sales.contract_enhanced.ContractTermService")
    def test_add_term_creates_term(self, mock_term_service_cls):
        """新增条款委托给 ContractTermService，包装层只负责审计与提交。"""
        db = MagicMock()
        term_data = MagicMock()
        term = MagicMock()
        mock_term_service_cls.return_value.add_term.return_value = term

        result = ContractEnhancedService.add_term(db, contract_id=1, term_data=term_data)

        mock_term_service_cls.assert_called_once_with(db)
        mock_term_service_cls.return_value.add_term.assert_called_once_with(1, term_data)
        assert result is term
        db.commit.assert_called_once()

    def test_get_terms_returns_list(self):
        db = MagicMock()
        terms = [MagicMock(), MagicMock()]
        db.query.return_value.filter.return_value.all.return_value = terms
        result = ContractEnhancedService.get_terms(db, 1)
        assert result == terms

    @patch("app.services.sales.contract_enhanced.ContractTermService")
    def test_update_term_delegates_to_term_service(self, mock_term_service_cls):
        """条款内容由 ContractTermService 写入，包装层只提交一次。"""
        db = MagicMock()
        term = MagicMock()
        mock_term_service_cls.return_value.update_term.return_value = term

        result = ContractEnhancedService.update_term(db, 1, "新条款内容")

        mock_term_service_cls.return_value.update_term.assert_called_once_with(1, "新条款内容")
        assert result is term
        db.commit.assert_called_once()

    @patch("app.services.sales.contract_enhanced.ContractTermService")
    def test_update_term_skips_commit_when_service_returns_none(self, mock_term_service_cls):
        """子服务找不到条款时不提交。"""
        db = MagicMock()
        mock_term_service_cls.return_value.update_term.return_value = None

        result = ContractEnhancedService.update_term(db, 1, "新条款内容")

        assert result is None
        db.commit.assert_not_called()

    def test_update_term_returns_none_when_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        result = ContractEnhancedService.update_term(db, 99, "...")
        assert result is None

    @patch("app.services.sales.contract_enhanced.ContractTermService")
    def test_delete_term_success(self, mock_term_service_cls):
        """删除条款委托给 ContractTermService，包装层不再直接调用 delete_obj。"""
        db = MagicMock()
        mock_term_service_cls.return_value.delete_term.return_value = True

        result = ContractEnhancedService.delete_term(db, 1)

        assert result is True
        mock_term_service_cls.return_value.delete_term.assert_called_once_with(1)
        db.commit.assert_called_once()

    @patch("app.services.sales.contract_enhanced.ContractTermService")
    def test_delete_term_skips_commit_when_service_returns_false(self, mock_term_service_cls):
        """子服务未删除成功时不提交。"""
        db = MagicMock()
        mock_term_service_cls.return_value.delete_term.return_value = False

        result = ContractEnhancedService.delete_term(db, 1)

        assert result is False
        db.commit.assert_not_called()

    def test_delete_term_not_found_returns_false(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        result = ContractEnhancedService.delete_term(db, 99)
        assert result is False


# ======================= 附件管理 =======================


class TestContractAttachments:
    @patch("app.services.sales.contract_enhanced.ContractAttachmentService")
    def test_add_attachment_creates_attachment(self, mock_attachment_service_cls):
        """上传附件委托给 ContractAttachmentService，并透传上传人。"""
        db = MagicMock()
        att_data = MagicMock()
        attachment = MagicMock()
        mock_attachment_service_cls.return_value.add_attachment.return_value = attachment

        result = ContractEnhancedService.add_attachment(db, 1, att_data, user_id=5)

        mock_attachment_service_cls.assert_called_once_with(db)
        mock_attachment_service_cls.return_value.add_attachment.assert_called_once_with(
            1, att_data, 5
        )
        assert result is attachment
        db.commit.assert_called_once()

    def test_get_attachments_returns_list(self):
        db = MagicMock()
        atts = [MagicMock()]
        db.query.return_value.filter.return_value.all.return_value = atts
        result = ContractEnhancedService.get_attachments(db, 1)
        assert result == atts

    @patch("app.services.sales.contract_enhanced.delete_obj")
    def test_delete_attachment_success(self, mock_delete):
        db = MagicMock()
        att = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = att
        result = ContractEnhancedService.delete_attachment(db, 1)
        assert result is True

    def test_delete_attachment_not_found(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        result = ContractEnhancedService.delete_attachment(db, 99)
        assert result is False


# ======================= get_contract_stats =======================


class TestGetContractStats:
    def test_returns_stats_structure(self):
        db = MagicMock()
        # All count queries return 0 or specific values
        q = MagicMock()
        q.filter.return_value.scalar.return_value = 5
        q.scalar.return_value = 10
        db.query.return_value = q

        result = ContractEnhancedService.get_contract_stats(db)
        assert result is not None
        assert hasattr(result, "total_count")
        assert hasattr(result, "total_amount")

    def test_handles_none_amounts_gracefully(self):
        """DB返回 None 时使用默认值"""
        db = MagicMock()
        q = MagicMock()
        q.scalar.return_value = None
        q.filter.return_value.scalar.return_value = None
        db.query.return_value = q

        result = ContractEnhancedService.get_contract_stats(db)
        assert result.total_amount == Decimal(0)
        assert result.total_count == 0


# ======================= 金额计算 (update_contract) =======================


class TestContractAmountCalculation:
    def test_unreceived_amount_recalculated_on_amount_update(self):
        """更新 total_amount 后 unreceived_amount 重算"""
        db = MagicMock()
        c = MagicMock()
        c.status = "draft"
        c.total_amount = Decimal("100000")
        c.received_amount = Decimal("20000")
        db.query.return_value.filter.return_value.first.return_value = c

        contract_data = MagicMock()
        contract_data.model_dump.return_value = {"total_amount": Decimal("200000")}
        contract_data.total_amount = Decimal("200000")
        contract_data.received_amount = None

        # Execute update – this will set c.total_amount = 200000
        # Then recalc: unreceived = 200000 - 20000 = 180000
        for field, value in {"total_amount": Decimal("200000")}.items():
            setattr(c, field, value)

        ContractEnhancedService.update_contract(db, 1, contract_data)
        assert c.unreceived_amount == c.total_amount - c.received_amount
