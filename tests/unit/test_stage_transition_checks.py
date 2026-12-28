# -*- coding: utf-8 -*-
"""Tests for stage_transition_checks"""
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest


class TestStageTransitionChecks:

    def test_get_stage_status_mapping(self):
        from app.services.stage_transition_checks import get_stage_status_mapping

        m = get_stage_status_mapping()
        assert m["S4"] == "ST09"
        assert m["S9"] == "ST30"
        assert len(m) == 5

    def test_s3_to_s4_no_contract_info(self):
        from app.services.stage_transition_checks import check_s3_to_s4_transition

        db = MagicMock()
        project = MagicMock()
        project.contract_no = None
        project.contract_date = None
        project.contract_amount = None
        ok, target, missing = check_s3_to_s4_transition(db, project)
        assert ok is False
        assert "合同信息不完整" in missing[0]

    def test_s3_to_s4_contract_signed(self):
        from app.services.stage_transition_checks import check_s3_to_s4_transition

        db = MagicMock()
        project = MagicMock()
        project.contract_no = "C001"
        project.contract_date = "2024-01-01"
        project.contract_amount = 100000
        contract = MagicMock()
        contract.status = "SIGNED"
        db.query.return_value.filter.return_value.first.return_value = contract
        ok, target, missing = check_s3_to_s4_transition(db, project)
        assert ok is True
        assert target == "S4"

    def test_s3_to_s4_contract_not_signed(self):
        from app.services.stage_transition_checks import check_s3_to_s4_transition

        db = MagicMock()
        project = MagicMock()
        project.contract_no = "C001"
        project.contract_date = "2024-01-01"
        project.contract_amount = 100000
        contract = MagicMock()
        contract.status = "DRAFT"
        db.query.return_value.filter.return_value.first.return_value = contract
        ok, target, missing = check_s3_to_s4_transition(db, project)
        assert ok is False

    def test_s4_to_s5_has_bom(self):
        from app.services.stage_transition_checks import check_s4_to_s5_transition

        db = MagicMock()
        db.query.return_value.filter.return_value.count.return_value = 2
        ok, target, missing = check_s4_to_s5_transition(db, 1)
        assert ok is True
        assert target == "S5"

    def test_s4_to_s5_no_bom(self):
        from app.services.stage_transition_checks import check_s4_to_s5_transition

        db = MagicMock()
        db.query.return_value.filter.return_value.count.return_value = 0
        ok, target, missing = check_s4_to_s5_transition(db, 1)
        assert ok is False

    @patch("app.api.v1.endpoints.projects.gate_checks.check_gate_s5_to_s6")
    def test_s5_to_s6_passed(self, mock_gate):
        from app.services.stage_transition_checks import check_s5_to_s6_transition

        db, project = MagicMock(), MagicMock()
        mock_gate.return_value = (True, [])
        ok, target, missing = check_s5_to_s6_transition(db, project)
        mock_gate.assert_called_once_with(db, project)
        assert ok is True
        assert target == "S6"
        assert missing == []

    def test_s7_to_s8_fat_passed(self):
        from app.services.stage_transition_checks import check_s7_to_s8_transition

        db = MagicMock()
        db.query.return_value.filter.return_value.count.return_value = 1
        ok, target, missing = check_s7_to_s8_transition(db, 1)
        assert ok is True
        assert target == "S8"

    def test_s8_to_s9_no_final(self):
        from app.services.stage_transition_checks import check_s8_to_s9_transition

        db = MagicMock()
        project = MagicMock(id=1, stage="S8", contract_amount=100000)
        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.count.return_value = 0
        ok, target, missing = check_s8_to_s9_transition(db, project)
        assert ok is False
        assert target is None
        assert any("终验收" in item for item in missing)

    def test_s8_to_s9_payment_sufficient(self):
        from app.models.acceptance import AcceptanceOrder
        from app.models.project import ProjectPaymentPlan
        from app.services.stage_transition_checks import check_s8_to_s9_transition

        db = MagicMock()
        project = MagicMock(id=1, stage="S8", contract_amount=100000)
        plan = MagicMock(actual_amount=90000, planned_amount=100000, status="PAID")
        def query(model):
            rows = {AcceptanceOrder: [MagicMock()], ProjectPaymentPlan: [plan]}
            result = MagicMock()
            result.filter.return_value.all.return_value = rows.get(model, [])
            return result
        db.query.side_effect = query
        ok, target, missing = check_s8_to_s9_transition(db, project)
        assert ok is True
        assert target == "S9"
        assert missing == []

    @patch("app.api.v1.endpoints.projects.utils.check_gate")
    def test_execute_stage_transition_success(self, mock_gate):
        from app.services.stage_transition_checks import execute_stage_transition

        mock_gate.return_value = (True, [])
        db = MagicMock()
        project = MagicMock()
        project.stage = "S3"
        ok, result = execute_stage_transition(db, project, "S4", "合同签订")
        assert ok is True
        assert result["auto_advanced"] is True
        assert project.stage == "S4"

    @patch("app.api.v1.endpoints.projects.utils.check_gate")
    def test_execute_stage_transition_gate_fail(self, mock_gate):
        from app.services.stage_transition_checks import execute_stage_transition

        mock_gate.return_value = (False, ["缺失项"])
        db = MagicMock()
        project = MagicMock()
        project.stage = "S3"
        ok, result = execute_stage_transition(db, project, "S4", "合同签订")
        assert ok is False
