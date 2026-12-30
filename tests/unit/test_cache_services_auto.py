# -*- coding: utf-8 -*-
"""Auto-generated tests for cache modules"""
from unittest.mock import MagicMock, patch


class TestBusinessCache:
    """Tests for business cache"""

    def test_cache_init(self):
        """Test BusinessCacheService initialization"""
        from app.services.cache.business_cache import BusinessCacheService

        cache = BusinessCacheService()
        assert cache is not None
        assert cache.cache is not None

    def test_get_cached_value(self):
        """Test project list cache miss"""
        from app.services.cache.business_cache import BusinessCacheService

        with patch("app.services.cache.business_cache.get_cache") as mock_get_cache:
            mock_cache = MagicMock()
            mock_cache.get.return_value = None
            mock_get_cache.return_value = mock_cache
            cache = BusinessCacheService()
            result = cache.get_project_list(skip=0, limit=10)
            assert result is None

    def test_set_cached_value(self):
        """Test project list cache write"""
        from app.services.cache.business_cache import BusinessCacheService

        with patch("app.services.cache.business_cache.get_cache") as mock_get_cache:
            mock_cache = MagicMock()
            mock_get_cache.return_value = mock_cache
            cache = BusinessCacheService()
            cache.set_project_list([MagicMock()], skip=0, limit=10)
            mock_cache.set.assert_called_once()

    def test_delete_cached_value(self):
        """Test project cache invalidation"""
        from app.services.cache.business_cache import BusinessCacheService

        with patch("app.services.cache.business_cache.get_cache") as mock_get_cache:
            mock_cache = MagicMock()
            mock_get_cache.return_value = mock_cache
            cache = BusinessCacheService()
            cache.invalidate_project_cache(1)
            assert mock_cache.delete.call_count == 3
            mock_cache.clear_pattern.assert_called_once()


class TestRedisCache:
    """Tests for Redis cache"""

    def test_redis_cache_init(self):
        """Test RedisCache initialization"""
        from app.services.cache.redis_cache import RedisCache

        cache = RedisCache()
        assert cache is not None
        assert hasattr(cache, "client")

    def test_redis_get(self):
        """Test RedisCache get method"""
        from app.services.cache.redis_cache import RedisCache

        cache = RedisCache()
        cache.client = None
        assert cache.get("missing-key") is None


class TestCacheInit:
    """Tests for cache module init"""

    def test_cache_module_import(self):
        """Test cache module can be imported"""
        from app.services.cache import CacheService

        assert CacheService is not None
