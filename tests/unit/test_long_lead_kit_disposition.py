# -*- coding: utf-8 -*-
"""缺料处置闭环：替代料 / 加急审批回写。"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models.long_lead_kit import LongLeadDisposition
from app.services.long_lead_kit.disposition import decide_disposition


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.mark.unit
def test_approve_expedite_updates_eta_and_cost(mock_db):
    disp = MagicMock(spec=LongLeadDisposition)
    disp.id = 7
    disp.status = "PENDING"
    disp.disposition_type = "EXPEDITE"
    disp.bottleneck_item_id = 11
    disp.bom_item_id = 22
    disp.new_eta = date(2026, 12, 18)
    disp.expedite_fee = 1500
    disp.expedite_method = "空运"
    disp.tenant_id = 1
    disp.project_id = 100
    disp.disposition_no = "LDEXP202612300001"
    disp.reason = "视觉相机加急"
    disp.requested_by = 3
    disp.approved_by = None
    disp.project_cost_id = None
    disp.alternative_plan_id = None

    bn = MagicMock()
    bn.eta = date(2026, 12, 30)
    bn.promised_date = date(2026, 12, 30)
    bom = MagicMock()
    bom.expected_arrival_date = date(2026, 12, 30)

    def _query(model):
        q = MagicMock()
        name = getattr(model, "__name__", str(model))
        if "LongLeadDisposition" in name or model is LongLeadDisposition:
            q.filter.return_value = q
            q.first.return_value = disp
        elif "LongLeadBottleneckItem" in name:
            q.filter.return_value = q
            q.first.return_value = bn
        elif "BomItem" in name:
            q.filter.return_value = q
            q.first.return_value = bom
        else:
            q.filter.return_value = q
            q.first.return_value = None
        return q

    mock_db.query.side_effect = _query

    def _flush():
        # assign id to ProjectCost when flushed
        for call in mock_db.add.call_args_list:
            obj = call.args[0]
            if type(obj).__name__ == "ProjectCost":
                obj.id = 9001

    mock_db.flush.side_effect = _flush

    with patch(
        "app.services.long_lead_kit.disposition.get_disposition",
        return_value=disp,
    ):
        result = decide_disposition(
            mock_db, 7, approve=True, comment="同意加急", user_id=9, tenant_id=1
        )

    assert result.status == "APPLIED"
    assert bn.eta == date(2026, 12, 18)
    assert bom.expected_arrival_date == date(2026, 12, 18)
    assert disp.project_cost_id == 9001
    mock_db.commit.assert_called()


@pytest.mark.unit
def test_reject_disposition(mock_db):
    disp = MagicMock(spec=LongLeadDisposition)
    disp.status = "PENDING"
    disp.disposition_type = "SUBSTITUTE"
    disp.alternative_plan_id = 5

    plan = MagicMock()
    plan.status = "PROPOSED"

    with patch(
        "app.services.long_lead_kit.disposition.get_disposition",
        return_value=disp,
    ):
        q = MagicMock()
        q.filter.return_value = q
        q.first.return_value = plan
        mock_db.query.return_value = q
        result = decide_disposition(
            mock_db, 1, approve=False, comment="技术不通过", user_id=2, tenant_id=1
        )

    assert result.status == "REJECTED"
    assert plan.status == "REJECTED"
