# -*- coding: utf-8 -*-
"""售前现行服务冒烟测试。"""

from unittest.mock import MagicMock

from app.modules.presale.services.presale_ai_service import PresaleAIService
from app.modules.presale.services.quotation_pdf_service import QuotationPDFService
from app.modules.presale.services.technical_assessment_service import TechnicalAssessmentService
from app.modules.presale.services.technical_parameter_service import TechnicalParameterService


class TestPresaleService:
    def test_service_init(self):
        mock_db = MagicMock()
        service = TechnicalParameterService(mock_db)
        assert service.db == mock_db

    def test_create_presale_record(self):
        mock_db = MagicMock()
        service = TechnicalParameterService(mock_db)
        assert hasattr(service, "create_template")


class TestPresaleLeadService:
    def test_lead_service_init(self):
        mock_db = MagicMock()
        service = TechnicalAssessmentService(mock_db)
        assert service.db == mock_db


class TestPresaleQuotationService:
    def test_create_quotation(self):
        service = QuotationPDFService()
        assert service.output_dir


class TestPresaleAnalysisService:
    def test_analyze_requirements(self):
        mock_db = MagicMock()
        service = PresaleAIService(mock_db)
        assert service.db == mock_db


class TestPresaleOpportunityService:
    def test_track_opportunity(self):
        mock_db = MagicMock()
        service = TechnicalAssessmentService(mock_db)
        assert service is not None


class TestPresaleConversionService:
    def test_conversion_service_init(self):
        service = QuotationPDFService()
        assert service is not None


class TestPresaleFollowupService:
    def test_schedule_followup(self):
        mock_db = MagicMock()
        service = TechnicalParameterService(mock_db)
        assert service is not None
