"""
API网关性能测试
"""

import statistics
import time

import pytest


class TestAPIGatewayPerformance:
    """API网关性能测试"""

    @pytest.mark.performance
    def test_gateway_routing_performance(self, client):
        """测试网关路由性能"""
        endpoints = ["/api/projects", "/api/users", "/api/reports", "/api/tasks"]

        times = {}
        for endpoint in endpoints:
            endpoint_times = []
            for _ in range(30):
                start = time.perf_counter()
                response = client.get(endpoint)
                elapsed = time.perf_counter() - start
                endpoint_times.append(elapsed)

            times[endpoint] = statistics.mean(endpoint_times)

        for endpoint, avg_time in times.items():
            print(f"{endpoint}: {avg_time*1000:.2f}ms")
            assert avg_time < 0.5, f"路由应<500ms"

    @pytest.mark.performance
    def test_gateway_load_balancing(self, client):
        """测试负载均衡性能"""
        num_requests = 100
        times = []
        statuses = set()
        client.get("/api/projects")  # 预热，排除首次请求开销

        for _ in range(num_requests):
            start = time.perf_counter()
            response = client.get("/api/projects")
            elapsed = time.perf_counter() - start
            times.append(elapsed)
            statuses.add(response.status_code)

        avg_time = statistics.mean(times)
        std_dev = statistics.stdev(times)

        print(f"\n负载均衡测试:")
        print(f"  平均: {avg_time*1000:.2f}ms")
        print(f"  标准差: {std_dev*1000:.2f}ms")

        # 连续请求的结果应保持一致
        assert len(statuses) == 1, statuses
        # 毫秒级请求受调度抖动影响大，给标准差留 50ms 的绝对下限
        assert std_dev < max(avg_time * 0.5, 0.05), "响应时间波动过大"
