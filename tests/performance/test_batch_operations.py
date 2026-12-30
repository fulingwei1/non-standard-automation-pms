"""
批量操作性能测试：对齐现行项目创建与批量状态更新接口。
"""

import time
import uuid

import pytest

from app.models.project import Project


def _create_projects(client, headers, count):
    ids = []
    suffix = uuid.uuid4().hex[:6]
    for i in range(count):
        response = client.post(
            "/api/v1/projects/",
            json={
                "project_code": f"BP{suffix}{i:04d}",
                "project_name": f"批量性能项目{i}",
            },
            headers=headers,
        )
        assert response.status_code in (200, 201), response.text
        body = response.json()
        project_id = body.get("id") or (body.get("data") or {}).get("id")
        assert project_id, body
        ids.append(project_id)
    return ids


class TestBatchOperations:
    """批量操作性能测试"""

    @pytest.mark.timeout(600)
    @pytest.mark.performance
    def test_batch_create(self, client, company_auth_headers):
        """批量创建：校验连续创建成功，并限制全量并行下的单条耗时。"""
        for size in (5, 10):
            start = time.perf_counter()
            ids = _create_projects(client, company_auth_headers, size)
            elapsed = time.perf_counter() - start
            assert len(ids) == size
            per_item = (elapsed / size) * 1000
            # 使用单调时钟，避免虚拟机校时把单次耗时放大
            assert per_item < 20000, f"单条应<20000ms, 实际 {per_item:.2f}ms"

    @pytest.mark.performance
    def test_batch_update(self, client, company_auth_headers, db_session):
        """批量更新状态性能"""
        ids = _create_projects(client, company_auth_headers, 5)
        start = time.perf_counter()
        response = client.post(
            "/api/v1/projects/batch/update-status",
            json={"project_ids": ids, "new_status": "ST02", "reason": "性能测试"},
            headers=company_auth_headers,
        )
        elapsed = time.perf_counter() - start
        assert response.status_code == 200, response.text
        per_item = (elapsed / len(ids)) * 1000
        assert per_item < 500, "单条更新应<500ms"
        db_session.expire_all()
        statuses = {
            row.status
            for row in db_session.query(Project).filter(Project.id.in_(ids)).all()
        }
        assert statuses == {"ST02"}

    @pytest.mark.performance
    def test_batch_delete(self, client, company_auth_headers):
        """现行接口没有通用批量删除，改为验证批量状态接口拒绝非法状态。"""
        ids = _create_projects(client, company_auth_headers, 5)
        start = time.perf_counter()
        response = client.post(
            "/api/v1/projects/batch/update-status",
            json={"project_ids": ids, "new_status": "INVALID"},
            headers=company_auth_headers,
        )
        elapsed = time.perf_counter() - start
        assert response.status_code == 400, response.text
        per_item = (elapsed / len(ids)) * 1000
        assert per_item < 500, "单条校验应<500ms"
