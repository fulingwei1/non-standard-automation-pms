# -*- coding: utf-8 -*-
"""
Integration tests for Purchase Orders API
Covers: app/api/v1/endpoints/purchase/orders_refactored.py

生产现状（2026-12-14 核实）：

- 状态机（`app/services/purchase/order_state_machine.py`）：
  - `PUT /{order_id}` 只有 `DRAFT` 可更新，否则 400「只有草稿状态可更新」；
    只接受 `order_title` / `required_date` / `remark` 三个字段，**`status` 不可更新**；
  - `POST|PUT /{order_id}/submit` 只有 `DRAFT` 可提交，否则 400「只有草稿状态可提交」；
    无明细 → 400「采购订单没有明细」；成功返 `data=None`、message「采购订单提交成功」；
  - `POST|PUT /{order_id}/approve` 只有 `SUBMITTED` 可审批，否则 400「只有已提交的订单可审批」；
    权限限管理员或创建人直属上级（否则 403）；query 参数 `approved`（默认 True）与
    `approval_note`；`approved=false` 即拒绝，状态转 `REJECTED`；
  - `DELETE /{order_id}` 需 `purchase:order:delete`；非草稿**不删除**但返 200
    （`data={id, status, deleted: False}`、message「非草稿采购订单不删除」）；
    草稿返 `data={id, deleted: True}`、message「采购订单删除成功」；不存在 404。
- 创建：`POST /` 的 body 是 `Dict[str, Any]`（无 schema）。`supplier_id` 必填（缺 → 422
  「supplier_id 必填」）；供应商必须是 `Vendor.vendor_type == "MATERIAL"`（否则 404
  「供应商不存在」）；`items` 至少 1 条（带 `order_no` → 422，不带 → 400，
  文案都是「采购订单至少需要 1 条明细」）；`material_id` 不存在 → 422「第 N 行物料不存在」；
  **`order_no` 由服务端 `generate_order_no(db, "PO")` 生成，客户端传的被忽略**；
  税率默认 13%；成功返 **200**（不是 201）统一响应，message「采购订单创建成功」。
- 列表：`GET /` 用 `PaginationParams`（`page` / `page_size`），支持 `keyword`
  （匹配 `order_no` / `order_title`）、`supplier_id`、`status`、`start_date`、`end_date`；
  排序固定 `desc(created_at)`。**`order_no` / `project_id` / `order_by` / `order` /
  `skip` / `limit` 都不是声明参数，会被静默忽略**。响应是
  `{items, total, page, page_size, pages}`。
- **没有 `POST /{order_id}/reject` 端点**（路由表里不存在，实测 404），
  拒绝走 `POST /{order_id}/approve?approved=false`。

因此本文件：每个用例自己创建订单（不依赖固定 ID），按真实状态机断言；
未实现的 `/reject` 标 `xfail(strict=False)`。
"""

import uuid
from datetime import date
from math import ceil

import pytest


def _auth(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}


@pytest.fixture
def purchase_seed(db_session):
    """
    自建物料供应商与物料，避免依赖库里的固定 ID。

    创建端点要求供应商 `vendor_type == "MATERIAL"` 且 `material_id` 存在。
    """
    from app.models.material import Material
    from app.models.vendor import Vendor

    suffix = uuid.uuid4().hex[:8]
    vendor = Vendor(
        supplier_code=f"SUP-B30-{suffix}",
        supplier_name="第三十批测试供应商",
        vendor_type="MATERIAL",
    )
    material = Material(
        material_code=f"MAT-B30-{suffix}",
        material_name="第三十批测试物料",
        unit="件",
    )
    db_session.add_all([vendor, material])
    db_session.commit()
    db_session.refresh(vendor)
    db_session.refresh(material)
    return {"supplier_id": vendor.id, "material_id": material.id}


def _create_order(client, admin_token, seed, **overrides):
    """创建一条草稿采购订单，返回 `data`（断言 200）。"""
    payload = {
        "supplier_id": seed["supplier_id"],
        "items": [
            {"material_id": seed["material_id"], "quantity": 10, "unit_price": 100.00}
        ],
    }
    payload.update(overrides)
    response = client.post(
        "/api/v1/purchase-orders/", json=payload, headers=_auth(admin_token)
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["success"] is True
    assert body["message"] == "采购订单创建成功"
    return body["data"]


class TestPurchaseOrdersAPI:
    """采购订单API集成测试"""

    def test_list_purchase_orders(self, client, admin_token, purchase_seed):
        """测试获取采购订单列表：分页结构 + 关键词命中"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get("/api/v1/purchase-orders/", headers=_auth(admin_token))
        assert response.status_code == 200
        data = response.json()
        assert set(data) == {"items", "total", "page", "page_size", "pages"}
        assert data["page"] == 1
        assert isinstance(data["items"], list)

        # 用订单号关键词精确命中自己建的这条（列表按数据权限过滤，库里还有别的订单）
        response = client.get(
            f"/api/v1/purchase-orders/?keyword={order['order_no']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        item = data["items"][0]
        assert item["id"] == order["id"]
        assert item["order_no"] == order["order_no"]
        assert item["supplier_id"] == purchase_seed["supplier_id"]
        assert item["status"] == "DRAFT"

    def test_list_purchase_orders_with_pagination(self, client, admin_token, purchase_seed):
        """测试分页参数：page / page_size 生效、pages 计算、翻页不重"""
        for _ in range(3):
            _create_order(client, admin_token, purchase_seed)

        response = client.get(
            "/api/v1/purchase-orders/?page=1&page_size=2", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        page1 = response.json()
        assert page1["page"] == 1
        assert page1["page_size"] == 2
        assert len(page1["items"]) == 2
        assert page1["pages"] == ceil(page1["total"] / 2)

        response = client.get(
            "/api/v1/purchase-orders/?page=2&page_size=2", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        page2 = response.json()
        assert page2["page"] == 2
        assert len(page2["items"]) <= 2
        ids1 = {item["id"] for item in page1["items"]}
        ids2 = {item["id"] for item in page2["items"]}
        assert ids1.isdisjoint(ids2)

    def test_list_purchase_orders_with_filters(self, client, admin_token, purchase_seed):
        """测试过滤参数：status 与 supplier_id 组合生效"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?status=DRAFT&supplier_id={purchase_seed['supplier_id']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [order["id"]]

        # 状态不匹配时查不到
        response = client.get(
            f"/api/v1/purchase-orders/?status=APPROVED&supplier_id={purchase_seed['supplier_id']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert response.json()["total"] == 0

    def test_get_purchase_order_detail(self, client, admin_token, purchase_seed):
        """测试获取采购订单详情：统一响应 + 明细；不存在 404"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["message"] == "获取采购订单详情成功"
        data = body["data"]
        assert data["id"] == order["id"]
        assert data["status"] == "DRAFT"
        assert len(data["items"]) == 1
        assert data["items"][0]["material_id"] == purchase_seed["material_id"]

        response = client.get(
            "/api/v1/purchase-orders/999999", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "采购订单不存在"

    def test_create_purchase_order(self, client, admin_token, purchase_seed):
        """测试创建采购订单：200 + 金额计算（税率默认 13%）+ 订单号由服务端生成"""
        response = client.post(
            "/api/v1/purchase-orders/",
            json={
                "supplier_id": purchase_seed["supplier_id"],
                "order_no": "PO-CLIENT-SUPPLIED",
                "items": [
                    {
                        "material_id": purchase_seed["material_id"],
                        "quantity": 10,
                        "unit_price": 100.00,
                    }
                ],
            },
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["success"] is True
        assert body["message"] == "采购订单创建成功"
        data = body["data"]
        assert data["status"] == "DRAFT"
        assert data["supplier_id"] == purchase_seed["supplier_id"]
        # 客户端传的 order_no 被忽略，订单号由服务端生成
        assert data["order_no"] != "PO-CLIENT-SUPPLIED"
        assert data["order_no"].startswith("PO")
        # 10 × 100 = 1000，税 13% = 130，含税 1130
        assert data["total_amount"] == pytest.approx(1000.0)
        assert data["tax_amount"] == pytest.approx(130.0)
        assert data["amount_with_tax"] == pytest.approx(1130.0)

    def test_create_purchase_order_with_items(self, client, admin_token, purchase_seed):
        """测试创建带多条明细的采购订单：逐行税率与汇总"""
        data = _create_order(
            client,
            admin_token,
            purchase_seed,
            items=[
                {
                    "material_id": purchase_seed["material_id"],
                    "quantity": 10,
                    "unit_price": 100.00,
                    "tax_rate": 13,
                },
                {
                    "material_id": purchase_seed["material_id"],
                    "quantity": 2,
                    "unit_price": 250.50,
                    "tax_rate": 6,
                },
            ],
        )
        assert len(data["items"]) == 2
        assert [item["item_no"] for item in data["items"]] == [1, 2]
        # 1000 + 501 = 1501；税 130 + 30.06 = 160.06；含税 1661.06
        assert data["total_amount"] == pytest.approx(1501.0)
        assert data["tax_amount"] == pytest.approx(160.06)
        assert data["amount_with_tax"] == pytest.approx(1661.06)

    def test_create_purchase_order_validation(self, client, admin_token, purchase_seed):
        """测试创建校验：supplier / 明细 / 物料四类错误"""
        response = client.post(
            "/api/v1/purchase-orders/",
            json={"items": [{"material_id": purchase_seed["material_id"], "quantity": 1}]},
            headers=_auth(admin_token),
        )
        assert response.status_code == 422
        assert response.json()["message"] == "supplier_id 必填"

        response = client.post(
            "/api/v1/purchase-orders/",
            json={
                "supplier_id": 999999,
                "items": [{"material_id": purchase_seed["material_id"], "quantity": 1}],
            },
            headers=_auth(admin_token),
        )
        assert response.status_code == 404
        assert response.json()["message"] == "供应商不存在"

        # 无明细：带 order_no 返 422，不带返 400
        response = client.post(
            "/api/v1/purchase-orders/",
            json={"supplier_id": purchase_seed["supplier_id"], "order_no": "PO-X"},
            headers=_auth(admin_token),
        )
        assert response.status_code == 422
        assert response.json()["message"] == "采购订单至少需要 1 条明细"

        response = client.post(
            "/api/v1/purchase-orders/",
            json={"supplier_id": purchase_seed["supplier_id"]},
            headers=_auth(admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "采购订单至少需要 1 条明细"

        response = client.post(
            "/api/v1/purchase-orders/",
            json={
                "supplier_id": purchase_seed["supplier_id"],
                "items": [{"material_id": 999999, "quantity": 1, "unit_price": 1}],
            },
            headers=_auth(admin_token),
        )
        assert response.status_code == 422
        assert response.json()["message"] == "第 1 行物料不存在"

    def test_update_purchase_order(self, client, admin_token, purchase_seed):
        """测试更新采购订单：只有草稿可更新、status 字段被忽略、不存在 404"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.put(
            f"/api/v1/purchase-orders/{order['id']}",
            json={
                "order_title": "不锈钢板采购（修订）",
                "required_date": "2026-12-31",
                "status": "SUBMITTED",
            },
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["message"] == "采购订单更新成功"
        data = body["data"]
        assert data["order_title"] == "不锈钢板采购（修订）"
        assert data["required_date"] == "2026-12-31"
        # status 不在可更新字段里，仍是草稿
        assert data["status"] == "DRAFT"

        # 提交后不再是草稿，不能更新
        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.put(
            f"/api/v1/purchase-orders/{order['id']}",
            json={"order_title": "再改一次"},
            headers=_auth(admin_token),
        )
        assert response.status_code == 400
        assert response.json()["message"] == "只有草稿状态可更新"

        response = client.put(
            "/api/v1/purchase-orders/999999",
            json={"order_title": "x"},
            headers=_auth(admin_token),
        )
        assert response.status_code == 404
        assert response.json()["message"] == "采购订单不存在"

    def test_submit_purchase_order(self, client, admin_token, purchase_seed):
        """测试提交采购订单：草稿可提交、状态转 SUBMITTED、重复提交 400"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["message"] == "采购订单提交成功"
        assert body["data"] is None

        response = client.get(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "SUBMITTED"

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 400
        assert response.json()["message"] == "只有草稿状态可提交"

        response = client.post(
            "/api/v1/purchase-orders/999999/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "采购订单不存在"

    def test_approve_purchase_order(self, client, admin_token, purchase_seed):
        """测试审批采购订单：只有已提交可审批、状态转 APPROVED"""
        order = _create_order(client, admin_token, purchase_seed)

        # 草稿不能审批
        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/approve", headers=_auth(admin_token)
        )
        assert response.status_code == 400
        assert response.json()["message"] == "只有已提交的订单可审批"

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/approve?approval_note=价格合理",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        body = response.json()
        assert body["message"] == "采购订单审批完成"
        assert body["data"] is None

        response = client.get(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "APPROVED"

        response = client.post(
            "/api/v1/purchase-orders/999999/approve", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "采购订单不存在"

    def test_approve_purchase_order_rejected(self, client, admin_token, purchase_seed):
        """测试审批拒绝：`approve?approved=false` 才是生产里的拒绝路径"""
        order = _create_order(client, admin_token, purchase_seed)
        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/approve"
            "?approved=false&approval_note=价格过高",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert response.json()["message"] == "采购订单审批完成"

        response = client.get(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        assert response.json()["data"]["status"] == "REJECTED"

    @pytest.mark.xfail(
        strict=False,
        reason=(
            "生产未实现 POST /purchase-orders/{order_id}/reject（路由表里没有该端点，实测 404）；"
            "拒绝走 POST /{order_id}/approve?approved=false"
        ),
    )
    def test_reject_purchase_order(self, client, admin_token, purchase_seed):
        """测试拒绝采购订单（生产未实现 /reject 端点）"""
        order = _create_order(client, admin_token, purchase_seed)
        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.post(
            f"/api/v1/purchase-orders/{order['id']}/reject",
            json={"reason": "价格过高"},
            headers=_auth(admin_token),
        )
        assert response.status_code == 200

    def test_delete_purchase_order(self, client, admin_token, purchase_seed):
        """测试删除采购订单：草稿真删、非草稿不删但返 200、不存在 404"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.delete(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["message"] == "采购订单删除成功"
        assert body["data"] == {"id": order["id"], "deleted": True}

        response = client.get(
            f"/api/v1/purchase-orders/{order['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 404

        # 已提交的订单不会被删除
        submitted = _create_order(client, admin_token, purchase_seed)
        response = client.post(
            f"/api/v1/purchase-orders/{submitted['id']}/submit", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.delete(
            f"/api/v1/purchase-orders/{submitted['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200
        body = response.json()
        assert body["message"] == "非草稿采购订单不删除"
        assert body["data"]["deleted"] is False
        assert body["data"]["status"] == "SUBMITTED"

        response = client.get(
            f"/api/v1/purchase-orders/{submitted['id']}", headers=_auth(admin_token)
        )
        assert response.status_code == 200

        response = client.delete(
            "/api/v1/purchase-orders/999999", headers=_auth(admin_token)
        )
        assert response.status_code == 404
        assert response.json()["message"] == "采购订单不存在"


class TestPurchaseOrdersAPIAuth:
    """
    采购订单API认证测试

    401 由认证中间件在路由匹配之前返回（`error_code=MISSING_TOKEN`）。
    """

    @pytest.mark.parametrize(
        "method,url",
        [
            ("GET", "/api/v1/purchase-orders/"),
            ("GET", "/api/v1/purchase-orders/1"),
            ("POST", "/api/v1/purchase-orders/"),
            ("DELETE", "/api/v1/purchase-orders/1"),
        ],
    )
    def test_without_token(self, client, method, url):
        """测试无token访问"""
        response = client.request(method, url)
        assert response.status_code == 401
        assert response.json()["error_code"] == "MISSING_TOKEN"


class TestPurchaseOrdersAPISearch:
    """采购订单API搜索测试"""

    def test_search_by_order_no(self, client, admin_token, purchase_seed):
        """
        测试按订单号搜索：`keyword` 生效，`order_no` 参数不被支持。

        列表端点只声明了 `keyword` / `supplier_id` / `status` / `start_date` /
        `end_date`，`order_no` 会被静默忽略。
        """
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?keyword={order['order_no']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert response.json()["total"] == 1

        # order_no 参数被忽略：与不带参数的总条数一致
        baseline = client.get("/api/v1/purchase-orders/", headers=_auth(admin_token))
        with_param = client.get(
            f"/api/v1/purchase-orders/?order_no={order['order_no']}",
            headers=_auth(admin_token),
        )
        assert with_param.status_code == 200
        assert with_param.json()["total"] == baseline.json()["total"]

    def test_search_by_supplier(self, client, admin_token, purchase_seed):
        """测试按供应商搜索：supplier_id 生效"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?supplier_id={purchase_seed['supplier_id']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert [item["id"] for item in data["items"]] == [order["id"]]

    def test_search_by_project(self, client, admin_token, purchase_seed):
        """测试按项目搜索：`project_id` 参数不被支持（被忽略）"""
        _create_order(client, admin_token, purchase_seed)

        baseline = client.get("/api/v1/purchase-orders/", headers=_auth(admin_token))
        with_param = client.get(
            "/api/v1/purchase-orders/?project_id=1", headers=_auth(admin_token)
        )
        assert with_param.status_code == 200
        assert with_param.json()["total"] == baseline.json()["total"]

    def test_search_by_status(self, client, admin_token, purchase_seed):
        """测试按状态搜索：status 生效"""
        order = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?status=DRAFT&supplier_id={purchase_seed['supplier_id']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert all(item["status"] == "DRAFT" for item in data["items"])
        assert [item["id"] for item in data["items"]] == [order["id"]]


class TestPurchaseOrdersAPISorting:
    """
    采购订单API排序测试

    列表固定按 `created_at` 倒序，`order_by` / `order` 不是声明参数，会被忽略。
    """

    def test_sort_by_created_at(self, client, admin_token, purchase_seed):
        """测试按创建时间排序：后建的排前面，order_by/order 不改变顺序"""
        first = _create_order(client, admin_token, purchase_seed)
        second = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?supplier_id={purchase_seed['supplier_id']}",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        ids = [item["id"] for item in response.json()["items"]]
        assert ids == [second["id"], first["id"]]

        response = client.get(
            f"/api/v1/purchase-orders/?supplier_id={purchase_seed['supplier_id']}"
            "&order_by=created_at&order=asc",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == ids

    def test_sort_by_order_no(self, client, admin_token, purchase_seed):
        """测试按订单号排序：order_by=order_no 被忽略，仍是创建时间倒序"""
        first = _create_order(client, admin_token, purchase_seed)
        second = _create_order(client, admin_token, purchase_seed)

        response = client.get(
            f"/api/v1/purchase-orders/?supplier_id={purchase_seed['supplier_id']}"
            "&order_by=order_no&order=asc",
            headers=_auth(admin_token),
        )
        assert response.status_code == 200
        assert [item["id"] for item in response.json()["items"]] == [
            second["id"],
            first["id"],
        ]
