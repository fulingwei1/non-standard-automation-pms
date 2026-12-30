"""
暴力破解防护测试
"""

from uuid import uuid4

import pytest


class TestBruteForceProtection:
    """暴力破解防护测试"""

    @pytest.mark.security
    def test_login_brute_force(self, client):
        """连续错误登录应触发账户锁定或限流，不能无限 401。"""
        username = f"brute_{uuid4().hex[:10]}"
        wrong_password = "wrongpassword"
        saw_protection = False
        unauthorized = 0

        for _ in range(20):
            response = client.post(
                "/api/v1/auth/login",
                data={"username": username, "password": wrong_password},
            )
            if response.status_code in (423, 429):
                saw_protection = True
                break
            if response.status_code == 401:
                unauthorized += 1

        assert saw_protection or unauthorized < 20, "应该有暴力破解防护（锁定或限流）"

    @pytest.mark.security
    def test_password_reset_brute_force(self, client):
        """公开自助重置接口已下线；未认证重置必须被拒绝，不能被刷成功。"""
        statuses = []
        for i in range(15):
            response = client.put(f"/api/v1/users/{i + 1}/reset-password")
            statuses.append(response.status_code)

        assert statuses, "应发出重置请求"
        assert all(code in (401, 403, 405, 429) for code in statuses)
        assert 200 not in statuses

    @pytest.mark.security
    def test_account_enumeration(self, client):
        """测试账号枚举防护"""
        response1 = client.post(
            "/api/v1/auth/login",
            data={"username": "admin", "password": "wrong"},
        )
        response2 = client.post(
            "/api/v1/auth/login",
            data={"username": "nonexistent_user_12345", "password": "wrong"},
        )

        assert response1.status_code in (401, 423, 429)
        assert response2.status_code in (401, 423, 429)
        if response1.status_code == 401 and response2.status_code == 401:
            assert abs(len(response1.text) - len(response2.text)) < 100

    @pytest.mark.security
    def test_rate_limiting_per_ip(self):
        """现行全局限流为每分钟 300 次；登录专项为每分钟 10 次。"""
        from app.core.middleware.rate_limiting import InMemoryRateLimiter

        limiter = InMemoryRateLimiter()
        for _ in range(300):
            assert limiter.is_allowed("global:203.0.113.10", 300, 60) is True
        assert limiter.is_allowed("global:203.0.113.10", 300, 60) is False

        for _ in range(10):
            assert limiter.is_allowed("login:203.0.113.10", 10, 60) is True
        assert limiter.is_allowed("login:203.0.113.10", 10, 60) is False
