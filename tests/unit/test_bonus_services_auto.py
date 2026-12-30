# -*- coding: utf-8 -*-
"""Auto-generated tests for bonus modules"""
import pytest
from datetime import date
from unittest.mock import MagicMock
from fastapi import HTTPException


class TestAcceptanceBonusService:
    """Tests for app.services.bonus.acceptance_bonus_service"""

    def test_service_init(self):
        """Test acceptance bonus trigger initialization"""
        from app.services.bonus.acceptance import AcceptanceBonusTrigger

        mock_db = MagicMock()
        service = AcceptanceBonusTrigger(mock_db)
        assert service.db == mock_db


class TestBonusAllocationParser:
    """Tests for app.services.bonus.bonus_allocation_parser"""

    def test_parse_allocation(self):
        """Test current parser module entry points"""
        from app.services.bonus.bonus_allocation_parser import (
            parse_allocation_sheet,
            parse_date,
            validate_file_type,
        )

        assert callable(parse_allocation_sheet)
        assert parse_date("2025-01-02") == date(2025, 1, 2)
        validate_file_type("bonus.xlsx")

    def test_parse_allocation_data(self):
        """Test parsing helpers and file-type validation"""
        from app.services.bonus.bonus_allocation_parser import parse_date, validate_file_type

        assert parse_date("2025-06-15") == date(2025, 6, 15)
        with pytest.raises(HTTPException) as exc_info:
            validate_file_type("bonus.csv")
        assert exc_info.value.status_code == 400


class TestBonusDistributionService:
    """Tests for app.services.bonus.bonus_distribution_service"""

    def test_service_init(self):
        """Test distribution validation helpers exist"""
        from app.services.bonus.bonus_distribution_service import (
            check_distribution_exists,
            validate_sheet_for_distribution,
        )

        assert callable(validate_sheet_for_distribution)
        assert callable(check_distribution_exists)

    def test_calculate_distribution(self):
        """Test sheet validation rejects already distributed sheets"""
        from app.services.bonus.bonus_distribution_service import (
            validate_sheet_for_distribution,
        )

        sheet = MagicMock()
        sheet.status = "DISTRIBUTED"
        ok, message = validate_sheet_for_distribution(sheet)
        assert ok is False
        assert "已发放" in message


class TestAssemblyKitOptimizer:
    """Tests for app.services.assembly_kit_optimizer"""

    def test_optimizer_init(self):
        """Test AssemblyKitOptimizer initialization"""
        from app.services.assembly_kit_optimizer import AssemblyKitOptimizer
        optimizer = AssemblyKitOptimizer()
        assert optimizer is not None


class TestAssemblyAttrRecommender:
    """Tests for app.services.assembly_attr_recommender"""

    def test_recommender_init(self):
        """Test AssemblyAttrRecommender initialization"""
        from app.services.assembly_attr_recommender import AssemblyAttrRecommender
        recommender = AssemblyAttrRecommender()
        assert recommender is not None


class TestAssemblyKitServiceEnhanced:
    """Tests for app.services.assembly_kit_service_enhanced"""

    def test_service_init(self):
        """Test AssemblyKitServiceEnhanced initialization"""
        from app.services.assembly_kit_service_enhanced import AssemblyKitServiceEnhanced
        mock_db = MagicMock()
        service = AssemblyKitServiceEnhanced(mock_db)
        assert service.db == mock_db
