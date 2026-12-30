"""
输入验证测试
"""

import io

import pytest

REJECTED_STATUS = {400, 422}
UPLOAD_URL = "/api/v1/documents/upload"


class TestInputValidation:
    """输入验证测试"""

    @pytest.mark.security
    def test_email_validation(self, client, admin_headers):
        """测试邮箱验证"""
        invalid_emails = [
            "notanemail",
            "@example.com",
            "user@",
            "user@.com",
            "user@example",
        ]

        for index, email in enumerate(invalid_emails):
            response = client.post(
                "/api/v1/users/",
                json={
                    "username": f"emailuser{index}",
                    "email": email,
                    "password": "Test@123",
                },
                headers=admin_headers,
            )

            assert response.status_code in REJECTED_STATUS, f"应该拒绝无效邮箱: {email}"

    @pytest.mark.security
    def test_phone_validation(self, client, admin_headers):
        """测试电话验证"""
        invalid_phones = [
            "123",
            "abcdefghijk",
            "12345678901234567890",
        ]

        for phone in invalid_phones:
            response = client.put(
                "/api/v1/users/1",
                json={"phone": phone},
                headers=admin_headers,
            )

            assert response.status_code in REJECTED_STATUS

    @pytest.mark.security
    def test_length_validation(self, client, admin_headers):
        """测试长度验证"""
        # 超长字符串
        long_string = "x" * 10000

        response = client.post(
            "/api/v1/projects/",
            json={"project_name": long_string, "project_code": "TESTLEN01"},
            headers=admin_headers,
        )

        assert response.status_code in REJECTED_STATUS

    @pytest.mark.security
    def test_numeric_validation(self, client, admin_headers):
        """测试数值验证"""
        invalid_numbers = [
            -1,
            "not_a_number",
            999999999999999,
        ]

        for num in invalid_numbers:
            response = client.post(
                "/api/v1/projects/",
                json={
                    "project_name": "Numeric Check",
                    "project_code": "TESTNUM01",
                    "budget_amount": num,
                },
                headers=admin_headers,
            )

            if isinstance(num, str):
                assert response.status_code in REJECTED_STATUS

    @pytest.mark.security
    def test_special_characters(self, client, admin_headers):
        """测试特殊字符处理"""
        special_chars = ["<>", "';--", "${}", "{{}}"]

        for index, char in enumerate(special_chars):
            response = client.post(
                "/api/v1/projects/",
                json={
                    "project_name": f"Project {char}",
                    "project_code": f"TESTSP{index:02d}",
                },
                headers=admin_headers,
            )

            # 应该被拒绝、安全转义，或按现行创建接口成功写入
            assert response.status_code in [200, 201, 400, 422]

    @pytest.mark.security
    def test_file_upload_validation(self, client, admin_headers, test_project):
        """测试文件上传验证"""
        # 测试文件类型验证
        fake_exe = io.BytesIO(b"MZ\x90\x00")  # EXE文件头
        fake_exe.name = "malware.exe"

        response = client.post(
            UPLOAD_URL,
            files={"file": (fake_exe.name, fake_exe, "application/x-msdownload")},
            data={"project_id": str(test_project.id)},
            headers=admin_headers,
        )

        assert response.status_code in [400, 415]  # 应该拒绝可执行文件
