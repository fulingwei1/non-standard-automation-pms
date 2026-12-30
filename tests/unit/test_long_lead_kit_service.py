# -*- coding: utf-8 -*-
"""长交期齐套服务：催料日志、承诺变更、多租户隔离。"""

from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from app.models.long_lead_kit import LongLeadBottleneckItem, LongLeadPromiseHistory
from app.services.long_lead_kit.service import LongLeadKitService


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def open_bottleneck():
    item = MagicMock(spec=LongLeadBottleneckItem)
    item.id = 11
    item.project_id = 100
    item.material_id = 200
    item.supplier_id = 300
    item.promised_date = date(2026, 12, 10)
    item.eta = date(2026, 12, 10)
    item.alternative_plan = None
    return item


class TestExpediteAndPromise:
    def test_add_expedite_log_records_promise_history(self, mock_db, open_bottleneck):
        svc = LongLeadKitService(mock_db, tenant_id=1)
        user = SimpleNamespace(id=9, display_name="Buyer A", username="buyer_a")
        new_promise = date(2026, 12, 20)

        def _flush():
            for call in mock_db.add.call_args_list:
                obj = call.args[0]
                if type(obj).__name__ == "LongLeadExpediteLog":
                    obj.id = 501

        mock_db.flush.side_effect = _flush

        with patch(
            "app.services.long_lead_kit.expedite.get_bottleneck",
            return_value=open_bottleneck,
        ):
            log = svc.add_expedite_log(
                11,
                content="供应商改期",
                promised_date=new_promise,
                channel="电话",
                user=user,
                tenant_id=1,
            )

        assert log.tenant_id == 1
        assert log.content == "供应商改期"
        assert open_bottleneck.promised_date == new_promise
        assert open_bottleneck.eta == new_promise

        added_types = [type(c.args[0]).__name__ for c in mock_db.add.call_args_list]
        assert "LongLeadExpediteLog" in added_types
        assert "LongLeadPromiseHistory" in added_types

        history = next(
            c.args[0]
            for c in mock_db.add.call_args_list
            if type(c.args[0]).__name__ == "LongLeadPromiseHistory"
        )
        assert history.__class__.__name__ == "LongLeadPromiseHistory" or isinstance(
            history, LongLeadPromiseHistory
        )
        assert history.slip_days == 10
        assert history.previous_date == date(2026, 12, 10)
        assert history.new_date == new_promise
        mock_db.commit.assert_called()

    def test_tenant_filter_applied_on_bottleneck_query(self, mock_db):
        svc = LongLeadKitService(mock_db, tenant_id=7)
        query = MagicMock()
        mock_db.query.return_value = query
        query.filter.return_value = query
        query.first.return_value = None

        with pytest.raises(Exception):
            svc._get_bottleneck(99, tenant_id=7)

        assert query.filter.called


class TestConfigDefaults:
    def test_get_or_create_config_creates_defaults(self, mock_db):
        svc = LongLeadKitService(mock_db, tenant_id=3)
        query = MagicMock()
        mock_db.query.return_value = query
        query.filter.return_value = query
        query.first.return_value = None

        config = svc.get_or_create_config(3)
        assert config.lead_time_threshold_days == 30
        assert config.buffer_days == 5
        assert config.t14_warning_days == 14
        assert config.t7_critical_days == 7
        assert config.assembly_stage_code == "S5"
        assert config.tenant_id == 3
        mock_db.add.assert_called()
        mock_db.commit.assert_called()
