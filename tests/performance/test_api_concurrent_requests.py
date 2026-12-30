"""
API 请求性能测试。

测试库是内存 SQLite + StaticPool，跨协程并发会破坏同一连接，
因此这里用串行请求验证现行接口可用，并约束单次耗时。
"""

import statistics
import time
import uuid

import pytest

PROJECTS_URL = "/api/v1/projects/"
USERS_URL = "/api/v1/users/"
LOGIN_URL = "/api/v1/auth/login"


class TestAPIConcurrentPerformance:
    """API 性能测试"""

    @pytest.mark.performance
    def test_concurrent_project_list(self, client, auth_headers):
        """项目列表连续查询应全部成功。"""
        times = []
        for _ in range(20):
            start = time.perf_counter()
            response = client.get(PROJECTS_URL, headers=auth_headers)
            times.append(time.perf_counter() - start)
            assert response.status_code == 200, response.text
        assert statistics.mean(times) < 2.0

    @pytest.mark.performance
    def test_concurrent_user_create(self, client, company_auth_headers, company_admin, db_session):
        """用户创建受套餐人数与 10/minute 限流约束，连续请求应成功或被明确拒绝。"""
        from app.models.tenant import Tenant

        tenant = db_session.get(Tenant, company_admin.tenant_id)
        tenant.max_users = 50
        db_session.commit()
        suffix = uuid.uuid4().hex[:8]
        status_codes = []
        for index in range(8):
            response = client.post(
                USERS_URL,
                headers=company_auth_headers,
                json={
                    "username": f"cu_{suffix}_{index}",
                    "email": f"cu_{suffix}_{index}@example.com",
                    "password": "Test@123456",
                    "real_name": f"并发用户{index}",
                },
            )
            status_codes.append(response.status_code)
        assert all(code in (201, 400, 429) for code in status_codes), status_codes
        assert any(code == 201 for code in status_codes), status_codes

    @pytest.mark.performance
    def test_sync_concurrent_login(self, client, test_db):
        """登录受 5/minute 限流保护，连续请求应成功或被限流。"""
        status_codes = []
        for _ in range(6):
            response = client.post(
                LOGIN_URL,
                data={"username": "admin", "password": "admin123"},
            )
            status_codes.append(response.status_code)
        assert status_codes[0] == 200, status_codes
        assert all(code in (200, 429) for code in status_codes), status_codes

    @pytest.mark.performance
    def test_concurrent_search_operations(self, client, auth_headers):
        """项目关键词搜索应成功。"""
        times = []
        for term in ["项目", "测试", "开发", "管理", "系统"]:
            start = time.perf_counter()
            response = client.get(
                PROJECTS_URL, params={"keyword": term}, headers=auth_headers
            )
            times.append(time.perf_counter() - start)
            assert response.status_code == 200, response.text
        assert statistics.mean(times) < 2.0

    @pytest.mark.performance
    def test_concurrent_pagination(self, client, auth_headers):
        """项目分页查询应成功。"""
        for page_size in (10, 20, 50):
            times = []
            for page in range(1, 4):
                start = time.perf_counter()
                response = client.get(
                    PROJECTS_URL,
                    params={"page": page, "page_size": page_size},
                    headers=auth_headers,
                )
                times.append(time.perf_counter() - start)
                assert response.status_code == 200, response.text
            assert statistics.mean(times) < 2.0

    @pytest.mark.performance
    def test_concurrent_api_rate_limiting(self, client, auth_headers):
        """连续访问项目列表时，请求应成功或被限流。"""
        status_codes = [
            client.get(PROJECTS_URL, headers=auth_headers).status_code for _ in range(20)
        ]
        rate_limited = sum(1 for code in status_codes if code == 429)
        success = sum(1 for code in status_codes if code == 200)
        assert rate_limited > 0 or success == len(status_codes)
