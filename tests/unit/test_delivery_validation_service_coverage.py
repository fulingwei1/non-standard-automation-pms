# -*- coding: utf-8 -*-
"""delivery_validation_service单元测试"""
from app.services.delivery_validation_service import DeliveryValidationService

class TestDeliveryValidationServiceInit:
    def test_init_with_db(self):
        service = DeliveryValidationService()
        assert service is not None
