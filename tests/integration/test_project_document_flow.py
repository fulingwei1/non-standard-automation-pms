# -*- coding: utf-8 -*-
"""
项目管理集成测试 - 项目文档流转

生产契约（app/api/v1/endpoints/documents/，在 app/api/v1/api.py:587 挂载前缀 /api/v1/documents）：

已实现（本文件写真断言）：
- POST   /api/v1/documents/projects/{project_id}/documents   创建项目文档（统一响应，业务数据在 data）
- GET    /api/v1/documents/projects/{project_id}/documents   项目文档列表（ListResponse：items / total）
- GET    /api/v1/documents/{doc_id}                          文档详情（统一响应，业务数据在 data）
- PUT    /api/v1/documents/{doc_id}                          更新（response_model=ProjectDocumentResponse，裸对象）
- DELETE /api/v1/documents/{doc_id}                          删除（ResponseModel）
- GET    /api/v1/documents/{doc_id}/versions                 版本列表（裸数组，按 doc_no / doc_name 匹配）
- GET    /api/v1/documents/{doc_id}/download                 下载（文件不存在 404，路径越界 403）
- GET    /api/v1/documents/?project_id=&doc_type=            全局列表（分页响应）

未实现（生产无对应路由，实测 404）：文档审批、文档共享权限、文档归档、文档变更跟踪、
文档分类、版本上传（只有 GET versions，没有 POST versions）。这些场景标 xfail(strict=False)，
断言写的是期望契约，端点补齐后会自动 XPASS 提示摘标记。
"""

import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

_DES = f"DES-{uuid.uuid4().hex[:8]}"
_DEV = f"DEV-{uuid.uuid4().hex[:8]}"
_REQ = f"REQ-{uuid.uuid4().hex[:8]}"
_TEST = f"TEST-{uuid.uuid4().hex[:8]}"

# 文档模块挂载前缀（app/api/v1/api.py:587）
DOCUMENTS_BASE = "/api/v1/documents"


@pytest.fixture(scope="function")
def auth_headers(admin_auth_headers):
    """覆盖共用夹具的 auth_headers，改用超管 token。

    共用夹具登录的是 engineer_test，其 ENGINEER 角色只被授予
    engineer:read / engineer:create / cost:read（tests/conftest.py 的
    ENGINEER_PERMISSION_SPECS），没有 project:create —— 而 POST /api/v1/projects
    现在要求该权限码（app/api/v1/endpoints/projects/project_crud.py 的
    create_project）。超管在 check_permission（app/core/auth.py:860-872）里走
    is_superuser 快速放行；本文件测的是业务流程而不是权限边界，所以改用超管。
    """
    return admin_auth_headers


def _create_project(client: TestClient, headers, project_name: str, employee_id: int, **overrides) -> int:
    """建一个项目，返回 project_id。"""
    project_data = {
        "project_name": project_name,
        "project_code": f"PRJ-DOC-{uuid.uuid4().hex[:8]}",
        "project_type": "自动化改造",
        "customer_id": 1,
        "start_date": str(date.today()),
        "expected_end_date": str(date.today() + timedelta(days=180)),
        "contract_amount": 5000000.00,
        "project_manager_id": employee_id,
    }
    project_data.update(overrides)
    response = client.post("/api/v1/projects", json=project_data, headers=headers)
    assert response.status_code == 200
    return response.json()["id"]


def _doc_payload(doc_name: str, doc_type: str, version: str = "V1.0", file_size: int = 1024000, file_ext: str = "pdf", **extra):
    """构造 ProjectDocumentCreate 载荷。

    必填字段见 app/schemas/project/project_core.py:338（doc_type / doc_name / file_path /
    file_name）；uploaded_by 由生产用当前用户覆盖，不在载荷里传。file_path 不能以 /demo/
    开头——列表端点会用 notlike('/demo/%') 过滤掉演示数据。
    """
    payload = {
        "doc_name": doc_name,
        "doc_type": doc_type,
        "version": version,
        "file_path": f"tests/{uuid.uuid4().hex}.{file_ext}",
        "file_name": f"{doc_name}.{file_ext}",
        "file_size": file_size,
        "file_type": file_ext,
    }
    payload.update(extra)
    return payload


def _create_document(client: TestClient, headers, project_id: int, **kwargs) -> int:
    """在指定项目下建一条文档记录，返回 doc_id。"""
    response = client.post(
        f"{DOCUMENTS_BASE}/projects/{project_id}/documents",
        json=_doc_payload(**kwargs),
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    # 统一响应格式：业务数据在 data 里
    assert body["data"]["doc_name"] == kwargs["doc_name"]
    assert body["data"]["project_id"] == project_id
    return body["data"]["id"]


@pytest.mark.integration
class TestProjectDocumentFlow:
    """项目文档流转集成测试"""

    def test_document_creation_and_upload(self, client: TestClient, auth_headers, test_employee):
        """测试：文档创建与上传（已实现）"""
        project_id = _create_project(client, auth_headers, "智能制造项目", test_employee.id)

        documents = [
            ("项目方案书", "方案设计", "V1.0", 1024000, "pdf"),
            ("需求规格说明书", "需求文档", "V1.0", 512000, "docx"),
            ("技术方案", "技术文档", "V1.0", 2048000, "pdf"),
        ]
        doc_ids = [
            _create_document(
                client,
                auth_headers,
                project_id,
                doc_name=name,
                doc_type=doc_type,
                version=version,
                file_size=file_size,
                file_ext=file_ext,
            )
            for name, doc_type, version, file_size, file_ext in documents
        ]

        # 项目文档列表：ListResponse（items / total），不是裸数组
        response = client.get(
            f"{DOCUMENTS_BASE}/projects/{project_id}/documents", headers=auth_headers
        )
        assert response.status_code == 200
        body = response.json()
        assert "items" in body
        listed_ids = {item["id"] for item in body["items"]}
        assert set(doc_ids) <= listed_ids

        # 文档详情：统一响应，业务数据在 data
        response = client.get(f"{DOCUMENTS_BASE}/{doc_ids[0]}", headers=auth_headers)
        assert response.status_code == 200
        assert response.json()["data"]["id"] == doc_ids[0]

    def test_document_version_management(self, client: TestClient, auth_headers, test_employee):
        """测试：文档版本历史（已实现：GET /documents/{doc_id}/versions）"""
        project_id = _create_project(client, auth_headers, "ERP升级项目", test_employee.id)
        doc_no = f"DOC-VER-{uuid.uuid4().hex[:8]}"

        # 版本列表按 doc_no（没有则按 doc_name）在同一项目内匹配
        v1 = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="系统设计文档",
            doc_type="设计文档",
            version="V1.0",
            file_size=1536000,
            doc_no=doc_no,
        )
        v2 = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="系统设计文档",
            doc_type="设计文档",
            version="V1.1",
            file_size=1636000,
            doc_no=doc_no,
        )

        response = client.get(f"{DOCUMENTS_BASE}/{v1}/versions", headers=auth_headers)
        assert response.status_code == 200
        versions = response.json()  # 裸数组
        assert isinstance(versions, list)
        assert {v1, v2} <= {item["id"] for item in versions}
        assert {"V1.0", "V1.1"} <= {item["version"] for item in versions}

    @pytest.mark.xfail(
        strict=False,
        reason="生产只有 GET /api/v1/documents/{doc_id}/versions，没有 POST 版本上传端点（实测 404）",
    )
    def test_document_version_upload(self, client: TestClient, auth_headers, test_employee):
        """测试：上传新版本（未实现）"""
        project_id = _create_project(client, auth_headers, "版本上传项目", test_employee.id)
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="系统设计文档",
            doc_type="设计文档",
            version="V1.0",
            doc_no=f"DOC-VER-{uuid.uuid4().hex[:8]}",
        )

        response = client.post(
            f"{DOCUMENTS_BASE}/{doc_id}/versions",
            json={
                "version": "V2.0",
                "upload_date": str(date.today()),
                "change_log": "更新至V2.0版本",
                "file_size": 1636000,
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(strict=False, reason="生产无文档审批端点（实测 404）")
    def test_document_approval_flow(self, client: TestClient, auth_headers, test_employee):
        """测试：文档审批流程（未实现）"""
        project_id = _create_project(client, auth_headers, "生产线自动化", test_employee.id)
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="设计变更单",
            doc_type="变更文档",
            version="V1.0",
            file_size=512000,
        )

        approval_data = {
            "document_id": doc_id,
            "approvers": [test_employee.id + 1, test_employee.id + 2],
            "approval_type": "sequential",  # 顺序审批
            "due_date": str(date.today() + timedelta(days=3)),
        }
        response = client.post(
            f"{DOCUMENTS_BASE}/{doc_id}/approvals", json=approval_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        approval_body = response.json()
        approval_id = approval_body.get("id") or approval_body.get("data", {}).get("id")
        response = client.post(
            f"{DOCUMENTS_BASE}/{doc_id}/approvals/{approval_id}/actions",
            json={
                "action": "approve",
                "comments": "设计方案合理，同意变更",
                "approval_date": str(date.today()),
            },
            headers=auth_headers,
        )
        assert response.status_code in [200, 201]

    @pytest.mark.xfail(strict=False, reason="生产无文档权限/共享端点（实测 404）")
    def test_document_sharing_and_permissions(self, client: TestClient, auth_headers, test_employee):
        """测试：文档共享与权限（未实现）"""
        project_id = _create_project(client, auth_headers, "数字化转型项目", test_employee.id)
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="商业机密文档",
            doc_type="商务文档",
            version="V1.0",
            file_size=2048000,
        )

        permission_data = {
            "document_id": doc_id,
            "permissions": [
                {"employee_id": test_employee.id, "permission": "owner"},
                {"employee_id": test_employee.id + 1, "permission": "read_write"},
                {"employee_id": test_employee.id + 2, "permission": "read_only"},
            ],
        }
        response = client.post(
            f"{DOCUMENTS_BASE}/{doc_id}/permissions", json=permission_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        response = client.get(f"{DOCUMENTS_BASE}/{doc_id}/permissions", headers=auth_headers)
        assert response.status_code == 200

    def test_document_search_and_download(self, client: TestClient, auth_headers, test_employee):
        """测试：文档检索与下载（已实现：全局列表过滤 + 下载端点）"""
        project_id = _create_project(client, auth_headers, "仓储管理系统", test_employee.id)
        _create_document(
            client, auth_headers, project_id, doc_name="需求文档", doc_type="需求"
        )
        design_id = _create_document(
            client, auth_headers, project_id, doc_name="设计文档", doc_type="设计"
        )
        _create_document(
            client, auth_headers, project_id, doc_name="测试文档", doc_type="测试"
        )

        # 全局列表按 project_id + doc_type 过滤（分页响应）
        response = client.get(
            f"{DOCUMENTS_BASE}/",
            params={"project_id": project_id, "doc_type": "设计"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        body = response.json()
        assert "items" in body
        assert body["items"], "按 doc_type 过滤应至少命中一条"
        for item in body["items"]:
            assert item["project_id"] == project_id
            assert item["doc_type"] == "设计"
        assert design_id in {item["id"] for item in body["items"]}

        # 下载：记录存在但磁盘上没有对应文件 → 404「文件不存在」
        response = client.get(f"{DOCUMENTS_BASE}/{design_id}/download", headers=auth_headers)
        assert response.status_code == 404
        assert "文件不存在" in response.text

    @pytest.mark.xfail(strict=False, reason="生产无文档归档端点（实测 404）")
    def test_document_archive_management(self, client: TestClient, auth_headers, test_employee):
        """测试：文档归档管理（未实现）"""
        project_id = _create_project(
            client,
            auth_headers,
            "产品开发项目",
            test_employee.id,
            start_date=str(date.today() - timedelta(days=365)),
            expected_end_date=str(date.today() - timedelta(days=5)),
            status="completed",
        )
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="项目总结报告",
            doc_type="总结报告",
            version="V1.0",
            file_size=5120000,
        )

        archive_data = {
            "archive_date": str(date.today()),
            "archive_reason": "项目已完成，文档归档保存",
            "archive_location": "项目档案库/2024年/产品开发",
            "retention_period": 10,  # 保存10年
        }
        response = client.post(
            f"{DOCUMENTS_BASE}/{doc_id}/archive", json=archive_data, headers=auth_headers
        )
        assert response.status_code in [200, 201]

        response = client.get(
            f"{DOCUMENTS_BASE}/archived", params={"project_id": project_id}, headers=auth_headers
        )
        assert response.status_code == 200

    @pytest.mark.xfail(strict=False, reason="生产无文档变更跟踪端点（实测 404）")
    def test_document_change_tracking(self, client: TestClient, auth_headers, test_employee):
        """测试：文档变更跟踪（未实现）"""
        project_id = _create_project(client, auth_headers, "质量体系认证", test_employee.id)
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="质量手册",
            doc_type="体系文件",
            version="V1.0",
            file_size=3072000,
        )

        changes = [
            {
                "change_type": "content_update",
                "changed_by": test_employee.id,
                "change_date": str(date.today() + timedelta(days=7)),
                "change_description": "更新第3章节内容",
                "old_version": "V1.0",
                "new_version": "V1.1",
            },
            {
                "change_type": "review",
                "changed_by": test_employee.id + 1,
                "change_date": str(date.today() + timedelta(days=14)),
                "change_description": "技术评审通过",
                "reviewer_comments": "内容完整，格式规范",
            },
            {
                "change_type": "approval",
                "changed_by": test_employee.id + 2,
                "change_date": str(date.today() + timedelta(days=21)),
                "change_description": "管理层批准发布",
                "approval_status": "approved",
            },
        ]

        for change in changes:
            response = client.post(
                f"{DOCUMENTS_BASE}/{doc_id}/changes", json=change, headers=auth_headers
            )
            assert response.status_code in [200, 201]

        response = client.get(f"{DOCUMENTS_BASE}/{doc_id}/changes", headers=auth_headers)
        assert response.status_code == 200

    @pytest.mark.xfail(strict=False, reason="生产无文档分类端点（实测 404）")
    def test_document_category_management(self, client: TestClient, auth_headers, test_employee):
        """测试：文档分类管理（未实现）"""
        project_id = _create_project(client, auth_headers, "知识管理系统", test_employee.id)

        categories = [
            {"category_name": "需求文档", "category_code": _REQ, "parent_id": None},
            {"category_name": "设计文档", "category_code": _DES, "parent_id": None},
            {"category_name": "开发文档", "category_code": _DEV, "parent_id": None},
            {"category_name": "测试文档", "category_code": _TEST, "parent_id": None},
        ]

        category_ids = {}
        for category in categories:
            response = client.post(
                f"{DOCUMENTS_BASE}/projects/{project_id}/document-categories",
                json=category,
                headers=auth_headers,
            )
            assert response.status_code in [200, 201]
            body = response.json()
            category_ids[category["category_code"]] = body.get("id") or body.get("data", {}).get("id")

        for doc_name, category_code in [
            ("用户需求说明书", _REQ),
            ("概要设计文档", _DES),
            ("详细设计文档", _DES),
            ("测试计划", _TEST),
        ]:
            _create_document(
                client,
                auth_headers,
                project_id,
                doc_name=doc_name,
                doc_type=category_code,
                version="V1.0",
                doc_category=category_code,
            )

        for category_code in category_ids:
            response = client.get(
                f"{DOCUMENTS_BASE}/projects/{project_id}/documents",
                params={"category": category_code},
                headers=auth_headers,
            )
            assert response.status_code == 200
            assert response.json()["items"], f"分类 {category_code} 下应有文档"

    def test_document_update_and_delete(self, client: TestClient, auth_headers, test_employee):
        """测试：文档更新与删除（已实现）"""
        project_id = _create_project(client, auth_headers, "文档更新删除项目", test_employee.id)
        doc_id = _create_document(
            client,
            auth_headers,
            project_id,
            doc_name="待更新文档",
            doc_type="技术文档",
            version="V1.0",
        )

        # PUT 的 response_model 是 ProjectDocumentResponse，响应体是裸对象
        response = client.put(
            f"{DOCUMENTS_BASE}/{doc_id}",
            json={"doc_name": "更新后的文档名称", "version": "V2.0"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        updated = response.json()
        assert updated["doc_name"] == "更新后的文档名称"
        assert updated["version"] == "V2.0"

        response = client.delete(f"{DOCUMENTS_BASE}/{doc_id}", headers=auth_headers)
        assert response.status_code == 200

        response = client.get(f"{DOCUMENTS_BASE}/{doc_id}", headers=auth_headers)
        assert response.status_code == 404
