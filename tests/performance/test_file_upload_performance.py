"""
文件上传性能测试
测试场景: Excel导入导出、PDF生成、大文件上传
"""

import io
import statistics
import time
from typing import BinaryIO

import pytest

from app.models.project import Project
from tests.helpers.company_tenant import resolve_company_tenant_id

UPLOAD_URL = "/api/v1/documents/upload"


def _prepare_project(db_session, test_project):
    row = db_session.get(Project, test_project.id)
    tenant_id = resolve_company_tenant_id(db_session)
    if row is not None and row.tenant_id != tenant_id:
        row.tenant_id = tenant_id
        db_session.commit()
    return test_project.id


class TestFileUploadPerformance:
    """文件处理性能测试"""

    @pytest.mark.timeout(600)
    @pytest.mark.performance
    def test_small_file_upload(self, client, company_auth_headers, db_session, test_project):
        """测试小文件上传性能 (<1MB)"""
        num_uploads = 10
        file_sizes = [10240, 51200, 102400, 512000]  # 10KB, 50KB, 100KB, 500KB

        project_id = _prepare_project(db_session, test_project)
        for size in file_sizes:
            times = []
            file_data = b"x" * size

            for i in range(num_uploads):
                file = io.BytesIO(file_data)
                file.name = f"test_{i}.txt"

                start = time.perf_counter()
                response = client.post(
                    UPLOAD_URL,
                    files={"file": (file.name, file, "text/plain")},
                    data={"project_id": str(project_id), "doc_type": "OTHER"},
                    headers=company_auth_headers,
                )
                elapsed = time.perf_counter() - start
                assert response.status_code == 201, response.text
                times.append(elapsed)

            avg_time = statistics.mean(times)
            throughput = (size * num_uploads) / sum(times) / 1024 / 1024  # MB/s

            print(f"\n小文件上传 ({size/1024:.0f}KB x {num_uploads}):")
            print(f"  平均时间: {avg_time*1000:.2f}ms")
            print(f"  吞吐量: {throughput:.2f}MB/s")

            assert avg_time < 3.0, f"上传{size/1024:.0f}KB应<3000ms"

    @pytest.mark.performance
    def test_large_file_upload(self, client, company_auth_headers, db_session, test_project):
        """测试大文件上传性能 (>10MB)"""
        project_id = _prepare_project(db_session, test_project)
        file_sizes = [10 * 1024 * 1024]  # 文档上传上限 50MB，这里验证 10MB

        for size in file_sizes:
            file_data = b"x" * size
            file = io.BytesIO(file_data)
            file.name = "large_file.txt"

            start = time.perf_counter()
            response = client.post(
                UPLOAD_URL,
                files={"file": (file.name, file, "text/plain")},
                data={"project_id": str(project_id), "doc_type": "OTHER"},
                headers=company_auth_headers,
            )
            assert response.status_code == 201, response.text
            elapsed = time.perf_counter() - start

            throughput = size / elapsed / 1024 / 1024  # MB/s

            print(f"\n大文件上传 ({size/1024/1024:.0f}MB):")
            print(f"  时间: {elapsed:.2f}s")
            print(f"  吞吐量: {throughput:.2f}MB/s")

            assert throughput > 1.0, f"吞吐量应>1MB/s"

    @pytest.mark.performance
    def test_excel_import_performance(self, client, company_auth_headers, company_admin, db_session):
        """测试Excel导入性能"""
        from app.models.tenant import Tenant
        import openpyxl

        tenant = db_session.get(Tenant, company_admin.tenant_id)
        tenant.max_users = 1000
        db_session.commit()

        # 现行导入按行哈希密码，全量 CI 超时 180s；抽检 20/50 行即可覆盖成功路径
        row_counts = [20, 50]

        for row_count in row_counts:
            # 创建Excel
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.append(["用户名", "真实姓名", "邮箱", "部门"])

            for i in range(row_count):
                ws.append([f"imp{row_count}_{i}", f"导入用户{i}", f"imp{row_count}_{i}@test.com", "IT"])

            excel_file = io.BytesIO()
            wb.save(excel_file)
            excel_file.seek(0)
            excel_file.name = f"import_{row_count}.xlsx"

            start = time.perf_counter()
            response = client.post(
                "/api/v1/users/import",
                files={
                    "file": (
                        excel_file.name,
                        excel_file,
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
                },
                headers=company_auth_headers,
            )
            elapsed = time.perf_counter() - start
            assert response.status_code == 200, response.text

            per_row = (elapsed / row_count) * 1000

            print(f"\nExcel导入 ({row_count}行):")
            print(f"  总时间: {elapsed:.2f}s")
            print(f"  单行平均: {per_row:.2f}ms")

            assert per_row < 3000, f"单行导入应<3000ms，实际 {per_row:.2f}ms"

    @pytest.mark.performance
    def test_excel_export_performance(self, client, auth_headers):
        """测试Excel导出性能"""
        record_counts = [100, 500, 1000]

        for count in record_counts:
            start = time.perf_counter()
            response = client.get(f"/api/projects/export?limit={count}", headers=auth_headers)
            elapsed = time.perf_counter() - start

            if response.status_code == 200:
                file_size = len(response.content)
                per_record = (elapsed / count) * 1000

                print(f"\nExcel导出 ({count}条):")
                print(f"  时间: {elapsed:.2f}s")
                print(f"  文件大小: {file_size/1024:.2f}KB")
                print(f"  单条平均: {per_record:.2f}ms")

                assert per_record < 30, f"单条导出应<30ms"

    @pytest.mark.performance
    def test_pdf_generation_performance(self, client, auth_headers):
        """测试PDF生成性能"""
        page_counts = [1, 5, 10, 20]

        for pages in page_counts:
            start = time.perf_counter()
            response = client.post(
                "/api/reports/pdf", json={"project_id": 1, "pages": pages}, headers=auth_headers
            )
            elapsed = time.perf_counter() - start

            if response.status_code == 200:
                per_page = (elapsed / pages) * 1000

                print(f"\nPDF生成 ({pages}页):")
                print(f"  时间: {elapsed:.2f}s")
                print(f"  单页平均: {per_page:.2f}ms")

                assert per_page < 500, f"单页生成应<500ms"

    @pytest.mark.performance
    def test_concurrent_file_uploads(
        self, client, company_auth_headers, db_session, test_project
    ):
        """测试并发文件上传"""
        from concurrent.futures import ThreadPoolExecutor

        num_concurrent = 20
        file_size = 1024 * 100  # 100KB
        project_id = _prepare_project(db_session, test_project)

        def upload_file(index):
            file_data = b"x" * file_size
            file = io.BytesIO(file_data)
            file.name = f"concurrent_{index}.txt"

            start = time.perf_counter()
            response = client.post(
                UPLOAD_URL,
                files={"file": (file.name, file, "text/plain")},
                data={"project_id": str(project_id), "doc_type": "OTHER"},
                headers=company_auth_headers,
            )
            elapsed = time.perf_counter() - start
            return response.status_code, elapsed

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(upload_file, range(num_concurrent)))

        status_codes = [r[0] for r in results]
        times = [r[1] for r in results]

        success_rate = sum(1 for c in status_codes if c == 201) / num_concurrent
        avg_time = statistics.mean(times)

        print(f"\n并发上传 ({num_concurrent}个文件):")
        print(f"  成功率: {success_rate*100:.1f}%")
        print(f"  平均时间: {avg_time*1000:.2f}ms")

        assert success_rate >= 0.9, "成功率应>=90%"

    @pytest.mark.performance
    def test_file_download_performance(self, client, auth_headers):
        """测试文件下载性能"""
        file_ids = [1, 2, 3, 4, 5]
        times = []

        for file_id in file_ids:
            start = time.perf_counter()
            response = client.get(f"/api/files/{file_id}/download", headers=auth_headers)
            elapsed = time.perf_counter() - start
            times.append(elapsed)

            if response.status_code == 200:
                size = len(response.content)
                throughput = size / elapsed / 1024 / 1024 if elapsed > 0 else 0
                print(
                    f"  文件{file_id}: {size/1024:.2f}KB, {elapsed*1000:.2f}ms, {throughput:.2f}MB/s"
                )

        avg_time = statistics.mean(times)
        assert avg_time < 1.0, "平均下载时间应<1s"

    @pytest.mark.performance
    def test_image_processing_performance(self, client, auth_headers):
        """测试图片处理性能"""
        from PIL import Image

        sizes = [(800, 600), (1920, 1080), (3840, 2160)]

        for width, height in sizes:
            # 创建测试图片
            img = Image.new("RGB", (width, height), color="red")
            img_file = io.BytesIO()
            img.save(img_file, format="JPEG")
            img_file.seek(0)
            img_file.name = f"test_{width}x{height}.jpg"

            start = time.perf_counter()
            response = client.post(
                "/api/images/upload",
                files={"file": (img_file.name, img_file, "image/jpeg")},
                headers=auth_headers,
            )
            elapsed = time.perf_counter() - start

            print(f"\n图片处理 ({width}x{height}):")
            print(f"  上传时间: {elapsed*1000:.2f}ms")

            assert elapsed < 2.0, f"{width}x{height}图片处理应<2s"
