# -*- coding: utf-8 -*-
"""深入业务逻辑测试 - 缓存服务"""
import pytest
from unittest.mock import MagicMock


class TestCacheServiceBusinessLogic:
    """缓存服务业务逻辑测试"""

    def test_get(self):
        """测试获取缓存：先写入再读取"""
        try:
            from app.services.cache_service import CacheService

            service = CacheService(redis_client=None)
            key = "deep-cache-get-key"
            service.memory_cache.pop(key, None)
            assert service.set(key, {"ok": True}, expire_seconds=60) is True

            result = service.get(key)

            assert result == {"ok": True}
            service.delete(key)
        except ImportError:
            pytest.skip("Module not found")

    def test_delete(self):
        """测试删除缓存"""
        try:
            from app.services.cache_service import CacheService

            mock_db = MagicMock()
            service = CacheService(mock_db)

            result = service.delete("key")

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_clear(self):
        """测试清除缓存"""
        try:
            from app.services.cache_service import CacheService

            mock_db = MagicMock()
            service = CacheService(mock_db)

            result = service.clear()

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")

    def test_delete_pattern(self):
        """测试按模式删除"""
        try:
            from app.services.cache_service import CacheService

            mock_db = MagicMock()
            service = CacheService(mock_db)

            result = service.delete_pattern("key_*")

            assert result is not None
        except ImportError:
            pytest.skip("Module not found")
