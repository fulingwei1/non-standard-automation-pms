"""
API响应时间性能测试
"""

import statistics
import time

import pytest


class TestAPIResponseTime:
    """API响应时间测试"""

    @pytest.mark.performance
    def test_list_apis_response_time(self, client, auth_headers):
        """列表API响应时间"""
        endpoints = ["/api/projects", "/api/users", "/api/tasks", "/api/reports"]

        for endpoint in endpoints:
            times = []
            for _ in range(20):
                start = time.perf_counter()
                response = client.get(endpoint, headers=auth_headers)
                elapsed = time.perf_counter() - start
                times.append(elapsed)

            avg_time = statistics.mean(times)
            p95 = statistics.quantiles(times, n=20)[18]

            print(f"\n{endpoint}:")
            print(f"  平均: {avg_time*1000:.2f}ms")
            print(f"  P95: {p95*1000:.2f}ms")

            assert avg_time < 1.0, f"{endpoint}应<1000ms"
            assert p95 < 2.0, f"{endpoint} P95应<2000ms"

    @pytest.mark.performance
    def test_detail_apis_response_time(self, client, auth_headers):
        """详情API响应时间"""
        endpoints = ["/api/projects/1", "/api/users/1", "/api/tasks/1"]

        for endpoint in endpoints:
            times = []
            for _ in range(10):
                start = time.perf_counter()
                response = client.get(endpoint, headers=auth_headers)
                elapsed = time.perf_counter() - start
                times.append(elapsed)

            avg_time = statistics.mean(times)
            assert avg_time < 1.0, f"{endpoint}应<1000ms"

    @pytest.mark.performance
    def test_create_apis_response_time(self, client, auth_headers):
        """创建API响应时间"""
        times = []

        for i in range(10):
            start = time.perf_counter()
            response = client.post(
                "/api/projects",
                json={"name": f"Perf Test Project {i}", "code": f"PTP{i:04d}"},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start
            times.append(elapsed)

        avg_time = statistics.mean(times)
        assert avg_time < 1.5, "创建API应<1500ms"
