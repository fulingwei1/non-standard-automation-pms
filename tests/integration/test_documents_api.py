# -*- coding: utf-8 -*-
"""
Integration tests for Documents API
Covers: app/api/v1/endpoints/documents/（在 app/api/v1/api.py:587 挂载前缀 /api/v1/documents）

生产契约：

已实现（本文件写真断言）：
- GET    /api/v1/documents/                    列表（分页响应 items/total/page/page_size/pages；
                                              支持 project_id / machine_id / doc_type / doc_category / status 过滤；
                                              固定按 created_at 倒序）
- POST   /api/v1/documents/                    创建（ProjectDocumentCreate；project_id 必须存在，否则 404；
                                              统一响应，业务数据在 data）
- GET    /api/v1/documents/{doc_id}            详情（统一响应，业务数据在 data）
- PUT    /api/v1/documents/{doc_id}            更新（response_model=ProjectDocumentResponse，裸对象）
- DELETE /api/v1/documents/{doc_id}            删除（ResponseModel）
- GET    /api/v1/documents/{doc_id}/versions   版本列表（裸数组，按 doc_no / doc_name 在同项目内匹配）

未实现（标 xfail(strict=False)，断言写的是期望契约，端点补齐后自动 XPASS）：
- doc_no 唯一性校验（模型无唯一约束，create_document 也不校验）
- 关键词搜索（?search= 被忽略）
- 排序（?order_by= / ?order= 被忽略）
- doc_type 枚举校验（doc_type 是自由字符串）
"""

import uuid
from datetime import date, timedelta

import pytest


def _headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


def _create_project(client, headers, project_name="文档API测试项目") -> int:
    """建一个项目，返回 project_id（admin_token 是超管，有 project:create）。"""
    project_data = {
        "project_name": project_name,
        "project_code": f"PRJ-DOCAPI-{uuid.uuid4().hex[:8]}",
        "project_type": "自动化改造",
        "customer_id": 1,
        "start_date": str(date.today()),
        "expected_end_date": str(date.today() + timedelta(days=180)),
        "contract_amount": 1000000.00,
    }
    response = client.post("/api/v1/projects", json=project_data, headers=headers)
    assert response.status_code == 200
    return response.json()["id"]


def _doc_payload(
    project_id,
    doc_name,
    doc_type="TECHNICAL",
    doc_category=None,
    doc_no=None,
    version="1.0",
    file_ext="pdf",
    **extra,
):
    """构造 ProjectDocumentCreate 载荷。

    必填字段见 app/schemas/project/project_core.py:338（doc_type / doc_name / file_path /
    file_name）；uploaded_by 由生产用当前用户覆盖，不在载荷里传。file_path 不能以 /demo/
    开头——列表端点会用 notlike('/demo/%') 过滤掉演示数据。
    """
    payload = {
        "project_id": project_id,
        "doc_type": doc_type,
        "doc_name": doc_name,
        "version": version,
        "file_path": f"tests/{uuid.uuid4().hex}.{file_ext}",
        "file_name": f"{doc_name}.{file_ext}",
        "file_size": 1024,
        "file_type": file_ext,
        "description": "测试文档描述",
    }
    if doc_category is not None:
        payload["doc_category"] = doc_category
    if doc_no is not None:
        payload["doc_no"] = doc_no
    payload.update(extra)
    return payload


def _create_document(client, headers, **kwargs) -> dict:
    """建一条文档记录，返回统一响应里的 data。"""
    response = client.post("/api/v1/documents/", json=_doc_payload(**kwargs), headers=headers)
    assert response.status_code == 200
    return response.json()["data"]


class TestDocumentsAPI:
    """文档管理API集成测试"""

    def test_list_documents(self, client, admin_token):
        """测试获取文档列表"""
        response = client.get("/api/v1/documents/", headers=_headers(admin_token))
        assert response.status_code == 200
        data = response.json()
        # 分页响应（app/core/schemas/response.py:paginated_response）
        for key in ("items", "total", "page", "page_size", "pages"):
            assert key in data
        assert isinstance(data["items"], list)

    def test_list_documents_with_pagination(self, client, admin_token):
        """测试分页参数"""
        response = client.get(
            "/api/v1/documents/?page=1&page_size=10", headers=_headers(admin_token)
        )
        assert response.status_code == 200
        data = response.json()
        assert data["page"] == 1
        assert data["page_size"] == 10
        assert len(data["items"]) <= 10

    def test_list_documents_with_filters(self, client, admin_token):
        """测试按文档类型过滤（真实参数是 doc_type，不是 document_type）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        technical = _create_document(
            client, headers, project_id=project_id, doc_name="技术文档", doc_type="TECHNICAL"
        )
        other = _create_document(
            client, headers, project_id=project_id, doc_name="其他类型文档", doc_type="OTHER"
        )

        response = client.get(
            "/api/v1/documents/",
            params={"project_id": project_id, "doc_type": "TECHNICAL"},
            headers=headers,
        )
        assert response.status_code == 200
        items = response.json()["items"]
        assert items, "按 doc_type 过滤应命中刚建的文档"
        assert all(item["doc_type"] == "TECHNICAL" for item in items)
        listed_ids = {item["id"] for item in items}
        assert technical["id"] in listed_ids
        assert other["id"] not in listed_ids

    def test_list_documents_by_category(self, client, admin_token):
        """测试按分类筛选（真实参数是 doc_category，不是 category）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        manual = _create_document(
            client,
            headers,
            project_id=project_id,
            doc_name="手册文档",
            doc_type="TECHNICAL",
            doc_category="MANUAL",
        )
        other = _create_document(
            client,
            headers,
            project_id=project_id,
            doc_name="图纸文档",
            doc_type="TECHNICAL",
            doc_category="DRAWING",
        )

        response = client.get(
            "/api/v1/documents/",
            params={"project_id": project_id, "doc_category": "MANUAL"},
            headers=headers,
        )
        assert response.status_code == 200
        items = response.json()["items"]
        assert items, "按 doc_category 过滤应命中刚建的文档"
        assert all(item["doc_category"] == "MANUAL" for item in items)
        listed_ids = {item["id"] for item in items}
        assert manual["id"] in listed_ids
        assert other["id"] not in listed_ids

    def test_get_document_detail(self, client, admin_token):
        """测试获取文档详情"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        document = _create_document(
            client, headers, project_id=project_id, doc_name="详情测试文档"
        )

        response = client.get(f"/api/v1/documents/{document['id']}", headers=headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["id"] == document["id"]
        assert data["doc_name"] == document["doc_name"]

    def test_get_document_not_found(self, client, admin_token):
        """测试获取不存在的文档"""
        response = client.get("/api/v1/documents/999999", headers=_headers(admin_token))
        assert response.status_code == 404

    def test_create_document(self, client, admin_token):
        """测试创建文档"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        payload = _doc_payload(
            project_id=project_id,
            doc_name="API测试文档",
            doc_type="TECHNICAL",
            doc_category="MANUAL",
            doc_no=f"DOC-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}",
            version="1.0",
        )

        response = client.post("/api/v1/documents/", json=payload, headers=headers)
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["doc_name"] == payload["doc_name"]
        assert data["doc_type"] == payload["doc_type"]
        assert data["doc_category"] == payload["doc_category"]
        assert data["doc_no"] == payload["doc_no"]
        assert data["project_id"] == project_id
        assert "id" in data

    def test_create_document_without_project_id(self, client, admin_token):
        """测试不传 project_id（生产按「项目不存在」返回 404）"""
        headers = _headers(admin_token)
        payload = _doc_payload(project_id=None, doc_name="无项目文档")
        payload.pop("project_id")

        response = client.post("/api/v1/documents/", json=payload, headers=headers)
        assert response.status_code == 404
        assert "项目不存在" in response.text

    @pytest.mark.xfail(
        strict=False,
        reason="ProjectDocument.doc_no 无唯一约束，create_document 也不做唯一性校验（实测重复两次都 200）",
    )
    def test_create_document_duplicate_code(self, client, admin_token):
        """测试创建重复编码文档（未实现）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        doc_no = f"DOC-DUP-{uuid.uuid4().hex[:8]}"
        payload = _doc_payload(
            project_id=project_id, doc_name="重复编码文档", doc_no=doc_no
        )

        first = client.post("/api/v1/documents/", json=payload, headers=headers)
        assert first.status_code == 200

        second = client.post("/api/v1/documents/", json=payload, headers=headers)
        assert second.status_code in [400, 409]

    def test_update_document(self, client, admin_token):
        """测试更新文档"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        document = _create_document(
            client, headers, project_id=project_id, doc_name="待更新文档", version="1.0"
        )

        response = client.put(
            f"/api/v1/documents/{document['id']}",
            json={"doc_name": "更新后的文档名称", "version": "2.0"},
            headers=headers,
        )
        assert response.status_code == 200
        updated = response.json()  # response_model=ProjectDocumentResponse，裸对象
        assert updated["doc_name"] == "更新后的文档名称"
        assert updated["version"] == "2.0"

        response = client.get(f"/api/v1/documents/{document['id']}", headers=headers)
        assert response.status_code == 200
        assert response.json()["data"]["doc_name"] == "更新后的文档名称"

    def test_update_document_not_found(self, client, admin_token):
        """测试更新不存在的文档"""
        response = client.put(
            "/api/v1/documents/999999",
            json={"doc_name": "不存在的文档"},
            headers=_headers(admin_token),
        )
        assert response.status_code == 404

    def test_delete_document(self, client, admin_token):
        """测试删除文档"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        document = _create_document(
            client, headers, project_id=project_id, doc_name="待删除文档"
        )

        response = client.delete(f"/api/v1/documents/{document['id']}", headers=headers)
        assert response.status_code == 200

        response = client.get(f"/api/v1/documents/{document['id']}", headers=headers)
        assert response.status_code == 404

    def test_delete_document_not_found(self, client, admin_token):
        """测试删除不存在的文档"""
        response = client.delete("/api/v1/documents/999999", headers=_headers(admin_token))
        assert response.status_code == 404

    def test_version_history(self, client, admin_token):
        """测试获取文档版本历史"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        doc_no = f"DOC-VER-{uuid.uuid4().hex[:8]}"
        v1 = _create_document(
            client,
            headers,
            project_id=project_id,
            doc_name="版本文档",
            doc_no=doc_no,
            version="1.0",
        )
        v2 = _create_document(
            client,
            headers,
            project_id=project_id,
            doc_name="版本文档",
            doc_no=doc_no,
            version="2.0",
        )

        response = client.get(f"/api/v1/documents/{v1['id']}/versions", headers=headers)
        assert response.status_code == 200
        versions = response.json()  # 裸数组
        assert isinstance(versions, list)
        assert {v1["id"], v2["id"]} <= {item["id"] for item in versions}


class TestDocumentsAPIAuth:
    """文档API认证测试"""

    def test_list_documents_without_token(self, client):
        """测试无token访问"""
        response = client.get("/api/v1/documents/")
        assert response.status_code == 401

    def test_get_document_without_token(self, client):
        """测试无token获取详情"""
        response = client.get("/api/v1/documents/1")
        assert response.status_code == 401

    def test_create_document_without_token(self, client):
        """测试无token创建"""
        response = client.post("/api/v1/documents/", json={"doc_name": "测试"})
        assert response.status_code == 401

    def test_update_document_without_token(self, client):
        """测试无token更新"""
        response = client.put("/api/v1/documents/1", json={"doc_name": "测试"})
        assert response.status_code == 401

    def test_delete_document_without_token(self, client):
        """测试无token删除"""
        response = client.delete("/api/v1/documents/1")
        assert response.status_code == 401


class TestDocumentsAPIValidation:
    """文档API验证测试"""

    def test_create_document_validation_error(self, client, admin_token):
        """测试创建文档验证错误（缺必填字段）"""
        response = client.post(
            "/api/v1/documents/", json={}, headers=_headers(admin_token)
        )
        assert response.status_code == 422

    @pytest.mark.xfail(
        strict=False,
        reason="doc_type 是自由字符串（String(50)），生产不做枚举校验，实测非法类型也返回 200",
    )
    def test_invalid_document_type(self, client, admin_token):
        """测试无效文档类型（未实现）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        payload = _doc_payload(
            project_id=project_id, doc_name="测试文档", doc_type="INVALID_TYPE"
        )

        response = client.post("/api/v1/documents/", json=payload, headers=headers)
        assert response.status_code == 422

    @pytest.mark.xfail(
        strict=False,
        reason="列表端点没有关键词搜索参数，?search= 被忽略（实测返回全量）",
    )
    def test_search_documents(self, client, admin_token):
        """测试搜索文档（未实现）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        hit = _create_document(
            client, headers, project_id=project_id, doc_name="搜索命中文档"
        )
        miss = _create_document(
            client, headers, project_id=project_id, doc_name="无关文档"
        )

        response = client.get(
            "/api/v1/documents/",
            params={"project_id": project_id, "search": "搜索命中"},
            headers=headers,
        )
        assert response.status_code == 200
        items = response.json()["items"]
        assert {item["id"] for item in items} == {hit["id"]}
        assert miss["id"] not in {item["id"] for item in items}


class TestDocumentsAPISorting:
    """文档API排序测试"""

    def test_list_documents_default_order_created_at_desc(self, client, admin_token):
        """测试列表默认按创建时间倒序（已实现：固定 desc(created_at)）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        _create_document(client, headers, project_id=project_id, doc_name="先建文档")
        _create_document(client, headers, project_id=project_id, doc_name="后建文档")

        response = client.get(
            "/api/v1/documents/", params={"project_id": project_id}, headers=headers
        )
        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) >= 2
        created_at = [item["created_at"] for item in items]
        assert created_at == sorted(created_at, reverse=True)

    @pytest.mark.xfail(
        strict=False,
        reason="列表端点没有排序参数，?order_by= / ?order= 被忽略（实测仍按 created_at 倒序）",
    )
    def test_sort_by_document_name_asc(self, client, admin_token):
        """测试按文档名称升序排序（未实现）"""
        headers = _headers(admin_token)
        project_id = _create_project(client, headers)
        # 先建 A 再建 B：默认按 created_at 倒序会返回 [B, A]，与期望的升序相反
        _create_document(client, headers, project_id=project_id, doc_name="A文档")
        _create_document(client, headers, project_id=project_id, doc_name="B文档")

        response = client.get(
            "/api/v1/documents/",
            params={"project_id": project_id, "order_by": "doc_name", "order": "asc"},
            headers=headers,
        )
        assert response.status_code == 200
        names = [item["doc_name"] for item in response.json()["items"]]
        assert names == sorted(names)
