# -*- coding: utf-8 -*-
"""business_cache单元测试"""
from app.services.cache.business_cache import BusinessCacheService


class TestBusinessCacheServiceInit:
    def test_init_without_db(self):
        service = BusinessCacheService()
        assert service.cache is not None
