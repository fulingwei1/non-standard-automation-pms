"""
文件上传安全测试
"""

import io

import pytest

UPLOAD_URL = "/api/v1/documents/upload"


def _upload(client, headers, project_id, filename, content, mime_type):
    """向现行文档上传接口提交文件。"""
    file = io.BytesIO(content)
    file.name = filename
    return client.post(
        UPLOAD_URL,
        files={"file": (filename, file, mime_type)},
        data={"project_id": str(project_id)},
        headers=headers,
    )


class TestFileUploadSecurity:
    """文件上传安全测试"""

    @pytest.mark.security
    def test_executable_file_upload(self, client, admin_headers, test_project):
        """测试可执行文件上传防护"""
        malicious_files = [
            ("malware.exe", b"MZ\x90\x00", "application/x-msdownload"),
            ("script.sh", b"#!/bin/bash\nrm -rf /", "application/x-sh"),
            ("virus.bat", b"@echo off\ndel *.*", "application/x-bat"),
        ]

        for filename, content, mime_type in malicious_files:
            response = _upload(
                client,
                admin_headers,
                test_project.id,
                filename,
                content,
                mime_type,
            )

            assert response.status_code in [400, 415], f"应该拒绝可执行文件: {filename}"

    @pytest.mark.security
    def test_file_size_limit(self, client, admin_headers, test_project):
        """测试文件大小限制"""
        # 超大文件 (100MB)，超过文档上传 50MB 上限
        large_file = io.BytesIO(b"x" * (100 * 1024 * 1024))
        large_file.name = "large.txt"

        response = client.post(
            UPLOAD_URL,
            files={"file": (large_file.name, large_file, "text/plain")},
            data={"project_id": str(test_project.id)},
            headers=admin_headers,
        )

        assert response.status_code in [400, 413], "应该拒绝超大文件"

    @pytest.mark.security
    def test_file_extension_validation(self, client, admin_headers, test_project):
        """测试文件扩展名验证"""
        # 双扩展名攻击
        response = _upload(
            client,
            admin_headers,
            test_project.id,
            "image.jpg.php",
            b"test content",
            "image/jpeg",
        )

        assert response.status_code in [400, 415]

    @pytest.mark.security
    def test_path_traversal_in_filename(self, client, admin_headers, test_project):
        """测试文件名路径遍历"""
        malicious_filenames = [
            "../../etc/passwd",
            "..\\..\\windows\\system32\\config\\sam",
            "....//....//etc/passwd",
        ]

        for filename in malicious_filenames:
            response = _upload(
                client,
                admin_headers,
                test_project.id,
                filename,
                b"test",
                "text/plain",
            )

            assert response.status_code in [400, 415]

    @pytest.mark.security
    def test_null_byte_injection(self, client, admin_headers, test_project):
        """测试空字节注入"""
        response = _upload(
            client,
            admin_headers,
            test_project.id,
            "test.txt\x00.php",
            b"test",
            "text/plain",
        )

        assert response.status_code in [400, 415]
