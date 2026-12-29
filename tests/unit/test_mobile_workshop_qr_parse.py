# -*- coding: utf-8 -*-
"""二维码多格式解析纯逻辑测试"""
from unittest.mock import MagicMock

import pytest

from app.services.mobile_workshop.qr_service import MobileWorkshopQRService


@pytest.mark.unit
class TestQRParseRaw:
    def setup_method(self):
        self.service = MobileWorkshopQRService(db=MagicMock(), tenant_id=None)
        # Avoid DB lookups for heuristic branches
        self.service._find_work_order = MagicMock(return_value=None)
        self.service._find_workstation = MagicMock(return_value=None)
        self.service._find_material = MagicMock(return_value=None)

    def test_prefix_formats(self):
        assert self.service._parse_raw("WO:WO-001") == ("WO", "WO-001", {})
        assert self.service._parse_raw("WS：ST-01")[0:2] == ("WS", "ST-01")
        assert self.service._parse_raw("MAT: M-9")[0:2] == ("MAT", "M-9")

    def test_json_formats(self):
        scan_type, code, extra = self.service._parse_raw(
            '{"type":"work_order","work_order_no":"WO-9"}'
        )
        assert scan_type == "WO"
        assert code == "WO-9"
        assert extra["work_order_no"] == "WO-9"

        scan_type, code, _ = self.service._parse_raw(
            '{"type":"WS","workstation_code":"ST-2"}'
        )
        assert scan_type == "WS"
        assert code == "ST-2"

    def test_empty_raises(self):
        from fastapi import HTTPException

        with pytest.raises(HTTPException):
            self.service._parse_raw("   ")

    def test_tenant_filter_applies_when_tenant_set(self):
        from app.models.production.work_order import WorkOrder

        service = MobileWorkshopQRService(db=MagicMock(), tenant_id=7)
        query = MagicMock()
        filtered = service._tenant_filter(query, WorkOrder)
        query.filter.assert_called_once()
        assert filtered is query.filter.return_value
