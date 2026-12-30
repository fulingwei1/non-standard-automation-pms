"""项目关键流程跨入口回归。所有记录由内存测试库生成。"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.acceptance import AcceptanceOrder
from app.models.after_sales import AfterSalesMaintenance, AfterSalesWarranty
from app.models.material import BomHeader, BomItem, Material, MaterialCategory
from app.models.project import Project, ProjectCost, ProjectPaymentPlan, Machine
from app.models.purchase import PurchaseRequest, PurchaseRequestItem
from tests.integration.test_cost_accounting_flow import _create_project, _add_cost_entry


def _company_auth_headers(client, db_session):
    """成本接口要求操作人属于公司租户，系统超管不能代替公司账号。"""
    from app.core.security import create_access_token, get_password_hash
    from app.models.tenant import Tenant
    from app.models.user import User

    tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
    assert tenant is not None
    user = db_session.query(User).filter_by(username="flow_company_admin").first()
    if user is None:
        user = User(
            username="flow_company_admin",
            password_hash=get_password_hash("admin123"),
            real_name="流程公司管理员",
            is_active=True,
            is_superuser=False,
            is_tenant_admin=True,
            tenant_id=tenant.id,
        )
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
    from app.models.user import UserRole
    from tests.conftest import _assign_role_to_user, _ensure_role

    role = _ensure_role(db_session, "FLOW_COMPANY_ADMIN", "流程公司管理员")
    role.data_scope = "ALL"
    role.tenant_id = tenant.id
    if not db_session.query(UserRole).filter_by(user_id=user.id, role_id=role.id).first():
        _assign_role_to_user(db_session, user, role)
    db_session.commit()
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def company_auth_headers(client, db_session):
    return _company_auth_headers(client, db_session)


@pytest.fixture
def project(client, company_auth_headers, test_employee, db_session):
    pid = _create_project(
        client, company_auth_headers, test_employee, "全流程验证", 1000000
    )
    return db_session.get(Project, pid)


def acceptance(project, result="PASSED", kind="FINAL", **kwargs):
    payload = dict(
        tenant_id=project.tenant_id,
        order_no=uuid4().hex,
        project_id=project.id,
        acceptance_type=kind,
        status="COMPLETED",
        overall_result=result,
        actual_end_date=datetime(2026, 7, 1),
    )
    payload.update(kwargs)
    return AcceptanceOrder(**payload)


def test_stage_and_warranty(client, company_auth_headers, db_session, project):
    h = company_auth_headers
    url = f"/api/v1/projects/{project.id}"
    transfer = url + "/data-flow/after-sales"

    def blocked():
        assert client.post(transfer, headers=h).status_code == 400
        for model in (AfterSalesWarranty, AfterSalesMaintenance):
            assert db_session.query(model).filter_by(project_id=project.id).count() == 0
        db_session.refresh(project)
        assert project.warranty_start_date is None

    blocked()
    project.stage, project.status = "S8", "ST25"
    db_session.commit()
    a = client.post(url + "/stage-advance", headers=h, json={"target_stage": "S9"})
    assert a.json()["data"]["gate_passed"] is False

    def advance():
        return client.put(
            url + "/stage", headers=h, json={"new_stage": "S9", "reason": "终验核对"}
        )

    def denied():
        resp = advance()
        assert resp.status_code == 400
        db_session.refresh(project)
        assert (project.stage, project.status) == ("S8", "ST25")

    denied()
    assert (
        client.put(url, headers=h, json={"stage": "S9", "status": "ST30"}).status_code
        == 400
    )
    batch = client.post(
        "/api/v1/projects/batch/update-stage",
        headers=h,
        json={"project_ids": [project.id], "new_stage": "S9"},
    )
    assert batch.status_code == 200 and batch.json()["success_count"] == 0
    db_session.add_all(
        [acceptance(project, kind="SAT"), acceptance(project, "CONDITIONAL")]
    )
    db_session.commit()
    denied()
    blocked()
    db_session.add(
        acceptance(
            project,
            customer_signed_at=datetime(2026, 7, 1),
            customer_signed_file_path="/tmp/final-acceptance-signed.pdf",
            evidence_type="FINAL_REPORT",
            seal_type="CUSTOMER_OFFICIAL",
            is_officially_completed=True,
        )
    )
    db_session.commit()
    denied()
    plan = ProjectPaymentPlan(
        tenant_id=project.tenant_id,
        project_id=project.id,
        payment_no=1,
        payment_name="交付",
        payment_type="DELIVERY",
        planned_amount=1000000,
        actual_amount=799999,
        status="PAID",
    )
    db_session.add(plan)
    db_session.commit()
    denied()
    plan.actual_amount = 800000
    machine = Machine(
        tenant_id=project.tenant_id,
        project_id=project.id,
        machine_code=uuid4().hex,
        machine_name="测试机",
        status="ASSEMBLING",
    )
    db_session.add(machine)
    db_session.commit()
    denied()
    machine.status = "DELIVERED"
    db_session.commit()
    assert advance().status_code == 200
    db_session.refresh(project)
    assert (project.stage, project.status) == ("S9", "ST30")
    assert advance().status_code == 200
    history = client.get(url + "/status-history", headers=h).json()
    assert history["total"] == 1
    assert history["items"][0]["new_status"] == "ST30"
    for expected in [4, 0]:
        response = client.post(transfer, headers=h)
        assert response.status_code == 200
        assert response.json()["data"]["maintenance_created"] == expected
    warranty = (
        db_session.query(AfterSalesWarranty).filter_by(project_id=project.id).one()
    )
    assert str(warranty.warranty_start) == "2026-07-01"
    assert (
        db_session.query(AfterSalesMaintenance).filter_by(project_id=project.id).count()
        == 4
    )


def test_cost_consistency(client, company_auth_headers, project, db_session):
    h = company_auth_headers
    p = project.id
    base = f"/api/v1/projects/{p}/costs"
    assert (
        client.put(
            base + "/budget", json={"total_budget": 1000000}, headers=h
        ).status_code
        == 200
    )
    for category, amount in [("人工成本", 300000), ("材料成本", 900000)]:
        _add_cost_entry(client, h, p, category, amount, "合成数据")
    db_session.refresh(project)
    assert project.actual_cost == 1200000
    db_session.add(
        ProjectCost(
            project_id=p,
            cost_type="预估",
            amount=880000,
            cost_basis="PLAN",
            cost_date=datetime.now().date(),
        )
    )
    project.actual_cost = 0
    db_session.commit()

    def amounts(expected):
        b = client.get(base + "/variance", headers=h).json()["data"]
        d = client.get(f"/api/v1/cost-variance/{p}", headers=h).json()
        s = next(
            item
            for item in client.get("/api/v1/cost-variance/summary", headers=h).json()[
                "projects"
            ]
            if item["project_id"] == p
        )
        assert b["actual_cost"] == s["actual"] == d["project"]["actual"] == expected
        summary = client.get(base + "/summary", headers=h).json()["data"]
        assert summary["total_cost"] == expected
        assert s["overrun"] == (expected > 1000000)
        assert sum(c["amount"] for c in d["top_costs"]) == expected
        assert d["monthly_trend"][-1]["cumulative"] == expected
        return d

    patterns = client.get("/api/v1/cost-variance/patterns", headers=h).json()
    assert all(row["cost_type"] != "预估" for row in patterns["by_cost_type"])
    d = amounts(1200000)
    assert d["project"]["variance"] == 200000 and d["project"]["variance_pct"] == 20
    assert {row["cost_type"]: row["pct_of_total"] for row in d["cost_breakdown"]} == {
        "材料成本": 75,
        "人工成本": 25,
    }
    row = (
        db_session.query(ProjectCost)
        .filter_by(project_id=p, cost_type="材料成本")
        .one()
    )
    row.amount = 700000
    db_session.commit()
    amounts(1000000)
    db_session.delete(row)
    db_session.commit()
    amounts(300000)


def test_bom_revision(client, company_auth_headers, project, db_session):
    db = db_session
    p = project.id
    cat = MaterialCategory(
        tenant_id=project.tenant_id,
        category_code=uuid4().hex,
        category_name="测试分类",
        level=1,
    )
    db.add(cat)
    db.flush()
    mat = Material(
        tenant_id=project.tenant_id,
        material_code=uuid4().hex,
        material_name="测试气缸",
        category_id=cat.id,
        unit="个",
        standard_price=300,
    )
    db.add(mat)
    db.flush()
    number = uuid4().hex

    def revision(v, quantity, latest, status="RELEASED", no=number, purchased=0):
        bom = BomHeader(
            tenant_id=project.tenant_id,
            bom_no=no,
            bom_name="气缸物料清单",
            project_id=p,
            version=str(v),
            is_latest=latest,
            status=status,
        )
        db.add(bom)
        db.flush()
        db.add(
            BomItem(
                tenant_id=project.tenant_id,
                bom_id=bom.id,
                item_no=1,
                material_id=mat.id,
                material_code=mat.material_code,
                material_name=mat.material_name,
                unit="个",
                quantity=quantity,
                unit_price=300,
                amount=quantity * 300,
                source_type="PURCHASE",
                purchased_qty=purchased,
            )
        )
        db.commit()
        return bom

    revision(1, 8, False)
    current = revision(2, 10, True)
    revision(3, 30, False, "DRAFT")

    def run(expected):
        r = client.post(
            f"/api/v1/projects/{p}/data-flow/bom-purchase-requests",
            headers=company_auth_headers,
        )
        assert r.status_code == 200
        requests = db.query(PurchaseRequest).filter_by(project_id=p).all()
        assert sum(pr.total_amount for pr in requests) == Decimal(expected * 300)
        rows = (
            db.query(PurchaseRequestItem)
            .filter(PurchaseRequestItem.request_id.in_([pr.id for pr in requests]))
            .all()
        )
        assert sum(item.quantity for item in rows) == expected
        return requests

    assert run(10)[0].source_id == current.id
    assert len(run(10)) == 1
    current.is_latest = False
    revision(4, 12, True)
    run(12)
    revision(1, 6, True, no=uuid4().hex, purchased=2)
    run(16)
    run(16)


def test_acceptance_paging_and_results(client, company_auth_headers, db_session, project):
    rows = [acceptance(project) for _ in range(135)]
    rows += [
        acceptance(project, "FAILED"),
        acceptance(project, "CONDITIONAL"),
        acceptance(project, is_officially_completed=True),
    ]
    db_session.add_all(rows)
    db_session.commit()

    def read(**params):
        resp = client.get(
            "/api/v1/acceptance-orders",
            headers=company_auth_headers,
            params={"project_id": project.id, "page_size": 100, **params},
        )
        assert resp.status_code == 200
        return resp.json()

    first = read()
    assert first["total"] == 138
    assert (
        first["stats"]["passed"] == 136
        and first["stats"]["conditional"] == first["stats"]["failed"] == 1
    )
    second = read(page=2)
    assert len(second["items"]) == 38 and second["stats"] == first["stats"]
    assert len({row["id"] for row in first["items"] + second["items"]}) == 138
    assert read(keyword=second["items"][0]["order_no"])["total"] == 1
    assert read(keyword=project.project_name)["total"] == 138
    for result, count in [("PASSED", 136), ("FAILED", 1), ("CONDITIONAL", 1)]:
        page = read(status="COMPLETED", overall_result=result)
        assert page["total"] == count and all(
            row["overall_result"] == result for row in page["items"]
        )
    assert read(signed=True)["total"] == 1


def test_cost_entry_changes_refresh_project(
    client, company_auth_headers, db_session, project
):
    """覆盖通用 CRUD 接口和计划转实际、删除最后一条成本。"""
    h = company_auth_headers
    url = f"/api/v1/projects/{project.id}/costs/"
    res = client.post(
        url,
        headers=h,
        json={
            "cost_type": "LABOR",
            "cost_category": "人工",
            "cost_date": "2026-07-01",
            "amount": "1234.56",
            "cost_basis": "ACTUAL",
        },
    )
    assert res.status_code == 201
    db_session.refresh(project)
    assert project.actual_cost == Decimal("1234.56")
    path = url + str(res.json()["id"])
    for change, expected in [
        ({"amount": "888.23"}, "888.23"),
        ({"cost_basis": "PLAN"}, "0"),
        ({"cost_basis": "ACTUAL"}, "888.23"),
    ]:
        assert client.put(path, headers=h, json=change).status_code == 200
        db_session.refresh(project)
        assert project.actual_cost == Decimal(expected)
    assert client.delete(path, headers=h).status_code == 204
    db_session.refresh(project)
    assert project.actual_cost == 0


def test_final_acceptance_auto_handover(
    client, company_auth_headers, db_session, project
):
    """经完成验收端点操作，现场验收、附条件及失败均不提前启保。"""
    project.stage, project.status = "S8", "ST25"
    db_session.add(
        ProjectPaymentPlan(
            tenant_id=project.tenant_id,
            project_id=project.id,
            payment_no=1,
            payment_name="交付",
            payment_type="DELIVERY",
            planned_amount=1000000,
            actual_amount=800000,
            status="PAID",
        )
    )
    db_session.commit()
    from datetime import datetime as dt

    for kind, result in [
        ("SAT", "PASSED"),
        ("FINAL", "FAILED"),
        ("FINAL", "CONDITIONAL"),
        ("FINAL", "PASSED"),
    ]:
        order = AcceptanceOrder(
            tenant_id=project.tenant_id,
            order_no=uuid4().hex,
            project_id=project.id,
            acceptance_type=kind,
            status="IN_PROGRESS",
        )
        # 终验通过须具备签署证据（IPO 内控硬门槛）
        if kind == "FINAL" and result == "PASSED":
            order.customer_signed_file_path = "/tmp/signed-final.pdf"
            order.evidence_type = "FINAL_REPORT"
            order.seal_type = "CUSTOMER_OFFICIAL"
            order.customer_signed_at = dt(2026, 7, 1, 10, 0, 0)
        db_session.add(order)
        db_session.commit()
        response = client.put(
            f"/api/v1/acceptance-orders/{order.id}/complete",
            headers=company_auth_headers,
            params={"auto_trigger_invoice": False},
            json={"overall_result": result, "conclusion": "验证自动移交"},
        )
        assert response.status_code == 200
        db_session.refresh(project)
        passed = kind == "FINAL" and result == "PASSED"
        assert project.stage == ("S9" if passed else "S8")
        assert db_session.query(AfterSalesWarranty).filter_by(
            project_id=project.id
        ).count() == int(passed)
        assert db_session.query(AfterSalesMaintenance).filter_by(
            project_id=project.id
        ).count() == (4 if passed else 0)
    repeat = client.post(
        f"/api/v1/projects/{project.id}/data-flow/after-sales",
        headers=company_auth_headers,
    )
    assert repeat.json()["data"]["maintenance_created"] == 0
