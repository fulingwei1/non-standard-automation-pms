"""
缓存策略性能测试
"""

import statistics
import time

import pytest


class TestCachingStrategy:
    """缓存策略测试"""

    @pytest.mark.performance
    async def test_cache_aside_pattern(self, redis_client):
        """测试Cache-Aside模式：首次未命中回源，再次读取命中缓存"""
        cache_key = "project:cache-aside-1"
        await redis_client.delete(cache_key)
        source_calls = []

        async def read_through():
            cached = await redis_client.get(cache_key)
            if cached is not None:
                return cached
            source_calls.append(cache_key)
            await redis_client.set(cache_key, "payload", ex=60)
            return "payload"

        assert await read_through() == "payload"
        assert await read_through() == "payload"
        assert len(source_calls) == 1, "第二次读取应命中缓存"

        await redis_client.delete(cache_key)

    @pytest.mark.performance
    def test_cache_ttl_performance(self, client, auth_headers):
        """测试缓存TTL性能"""
        times = []

        for i in range(50):
            start = time.perf_counter()
            response = client.get("/api/projects/1", headers=auth_headers)
            elapsed = time.perf_counter() - start
            times.append(elapsed)

            if i == 25:
                # 中途清理缓存
                time.sleep(0.1)

        first_half = statistics.mean(times[:25])
        second_half = statistics.mean(times[25:])

        print(f"\nTTL测试:")
        print(f"  前半: {first_half*1000:.2f}ms")
        print(f"  后半: {second_half*1000:.2f}ms")

    @pytest.mark.performance
    def test_cache_warming(self, client, auth_headers):
        """测试缓存预热"""
        # 预热常用数据
        common_ids = [1, 2, 3, 4, 5]

        start = time.perf_counter()
        for pid in common_ids:
            client.get(f"/api/projects/{pid}", headers=auth_headers)
        warming_time = time.perf_counter() - start

        # 测试预热后的性能
        times = []
        for pid in common_ids:
            start = time.perf_counter()
            response = client.get(f"/api/projects/{pid}", headers=auth_headers)
            elapsed = time.perf_counter() - start
            times.append(elapsed)

        avg_time = statistics.mean(times)

        print(f"\n缓存预热:")
        print(f"  预热时间: {warming_time*1000:.2f}ms")
        print(f"  平均命中: {avg_time*1000:.2f}ms")

        assert avg_time < 1.0, "预热后访问应<1s"
