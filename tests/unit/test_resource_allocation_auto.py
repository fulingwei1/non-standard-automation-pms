# -*- coding: utf-8 -*-
"""Auto-generated tests for resource_allocation modules"""
from datetime import date
from unittest.mock import MagicMock
import importlib


class TestResourceAllocationModule:
    """Tests for resource_allocation module"""

    def test_module_import(self):
        """Test resource_allocation module can be imported"""
        mod = importlib.import_module("app.services.resource_allocation_service")
        assert hasattr(mod, "ResourceAllocationService")
        assert hasattr(mod, "allocate_resources")

    def test_service_init(self):
        """Test ResourceAllocationService current classmethod entry"""
        from app.services.resource_allocation_service import ResourceAllocationService

        workdays = ResourceAllocationService._calculate_workdays(
            date(2026, 3, 2), date(2026, 3, 6)
        )
        assert workdays >= 1
        overlap = ResourceAllocationService._calculate_overlap_days(
            date(2026, 3, 1),
            date(2026, 3, 5),
            date(2026, 3, 4),
            date(2026, 3, 8),
        )
        assert overlap == 2


class TestResourceOptimization:
    """Tests for resource optimization"""

    def test_optimization_import(self):
        """Test workstation availability helper used by allocation"""
        from app.services.resource_allocation_service.workstation import (
            check_workstation_availability,
        )

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        available, reason = check_workstation_availability(
            mock_db, 1, date(2026, 3, 1), date(2026, 3, 2)
        )
        assert available is False
        assert reason == "工位不存在"
