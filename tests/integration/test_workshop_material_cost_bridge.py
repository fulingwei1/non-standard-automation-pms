"""车间材料成本桥接：领料结转、超BOM拦截、退料冲减、幂等、三账、多租户。"""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.user import User
from app.models.tenant import Tenant
from app.models.project import Project, ProjectCost
from app.models.production.work_order import WorkOrder
from app.models.workshop_material_cost_bridge import WmcCostTrace
from tests.integration.test_presale_lifecycle import _employee

ROOT = "/api/v1/workshop-material-cost"
PERMS = [
    "workshop_material:read",
    "workshop_material:manage",
    "workshop_material:approve",
]


@pytest.fixture
def wmc_case(client, db_session, admin_auth_headers):
    db = db_session
    admin = db.query(User).filter_by(username="admin").one()
    from tests.helpers.company_tenant import resolve_company_tenant_id

    tid = resolve_company_tenant_id(db, admin)
    k = uuid4().hex[:8]
    sample = dict(
        archive=dict(user=admin, suffix=k, tenant_id=tid), headers={}, people={}
    )
    maker = _employee(db, client, sample, "wmc_maker", PERMS)
    reviewer = _employee(
        db,
        client,
        sample,
        "wmc_reviewer",
        PERMS,
    )
    outsider_tenant = Tenant(
        tenant_code=f"WMC-{k}",
        tenant_name=f"隔离租户{k}",
        status="ACTIVE",
    )
    db.add(outsider_tenant)
    db.flush()
    outsider = User(
        tenant_id=outsider_tenant.id,
        username=f"wmc_out_{k}",
        real_name="隔离用户",
        password_hash=admin.password_hash,
        is_active=True,
        is_superuser=False,
    )
    db.add(outsider)
    db.flush()
    from tests.conftest import (
        _assign_role_to_user,
        _ensure_role,
        _ensure_role_permissions,
    )

    role = _ensure_role(db, f"WMC_OUT_{k}", "wmc_out")
    _ensure_role_permissions(db, role, [(c, c) for c in PERMS])
    _assign_role_to_user(db, outsider, role)
    db.commit()
    login = client.post(
        "/api/v1/auth/login",
        data={"username": outsider.username, "password": "admin123"},
    )
    assert login.status_code == 200
    sample["headers"]["outsider"] = {
        "Authorization": "Bearer " + login.json()["access_token"]
    }
    sample["people"]["outsider"] = outsider
    sample["outsider_tenant"] = outsider_tenant

    project = Project(
        tenant_id=tid,
        project_code=f"PJ-WMC-{k}",
        project_name=f"材料桥接项目{k}",
        status="ACTIVE",
        stage="S5",
    )
    db.add(project)
    db.flush()
    wo = WorkOrder(
        tenant_id=tid,
        work_order_no=f"WO-WMC-{k}",
        task_name="装配调试",
        task_type="ASSEMBLY",
        project_id=project.id,
        status="STARTED",
        created_by=maker.id,
    )
    db.add(wo)
    db.commit()
    sample["project"] = project
    sample["work_order"] = wo
    sample["maker"] = maker
    sample["reviewer"] = reviewer
    sample["tid"] = tid
    return sample


def _auth(case, role="wmc_maker"):
    return case["headers"][role]


def test_normal_issue_posting_and_idempotent(client, db_session, wmc_case):
    case = wmc_case
    h = _auth(case)
    project_id = case["project"].id
    wo_id = case["work_order"].id

    q = client.post(
        f"{ROOT}/quotas",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "lines": [
                {
                    "material_id": 1001,
                    "material_code": "MAT-A",
                    "material_name": "轴承",
                    "planned_qty": "10",
                    "standard_unit_price": "12.50",
                    "loss_rate_limit": "0.05",
                }
            ],
        },
    )
    assert q.status_code == 200, q.text

    issue = client.post(
        f"{ROOT}/issues",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "issue_date": date.today().isoformat(),
            "lines": [
                {
                    "material_id": 1001,
                    "material_code": "MAT-A",
                    "qty": "4",
                    "unit_price": "12.50",
                    "valuation_method": "MOVING_AVG",
                }
            ],
            "request_key": f"issue-{uuid4().hex}",
        },
    )
    assert issue.status_code == 200, issue.text
    assert issue.json()["status"] == "ISSUED"
    assert Decimal(str(issue.json()["lines"][0]["amount"])) == Decimal("50.00")

    post1 = client.post(
        f"{ROOT}/postings",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "note": "完工结转",
            "request_key": f"post-{uuid4().hex}",
        },
    )
    assert post1.status_code == 200, post1.text
    body = post1.json()
    assert body["status"] == "POSTED"
    assert Decimal(str(body["amount"])) == Decimal("50.00")
    posting_id = body["id"]

    post2 = client.post(
        f"{ROOT}/postings",
        headers=h,
        json={"project_id": project_id, "work_order_id": wo_id},
    )
    assert post2.status_code == 200
    assert post2.json()["id"] == posting_id

    costs = (
        db_session.query(ProjectCost)
        .filter_by(
            tenant_id=case["tid"],
            project_id=project_id,
            source_type="WORKSHOP_MATERIAL",
        )
        .all()
    )
    assert len(costs) == 1
    traces = (
        db_session.query(WmcCostTrace)
        .filter_by(tenant_id=case["tid"], posting_id=posting_id)
        .all()
    )
    assert traces
    assert traces[0].source_type == "ISSUE"


def test_over_bom_blocked_then_approve(client, db_session, wmc_case):
    case = wmc_case
    h = _auth(case)
    rh = _auth(case, "wmc_reviewer")
    project_id = case["project"].id
    wo_id = case["work_order"].id

    client.post(
        f"{ROOT}/quotas",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "lines": [
                {
                    "material_id": 2002,
                    "material_code": "MAT-B",
                    "planned_qty": "5",
                    "standard_unit_price": "10",
                }
            ],
        },
    )

    blocked = client.post(
        f"{ROOT}/issues",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "issue_date": date.today().isoformat(),
            "lines": [
                {
                    "material_id": 2002,
                    "material_code": "MAT-B",
                    "qty": "6",
                    "unit_price": "10",
                }
            ],
        },
    )
    assert blocked.status_code == 409
    assert "OVER_ISSUE_BLOCKED" in blocked.json()["detail"]

    pending = client.post(
        f"{ROOT}/issues",
        headers=h,
        json={
            "project_id": project_id,
            "work_order_id": wo_id,
            "issue_date": date.today().isoformat(),
            "over_issue_reason_code": "ASSEMBLY_DAMAGE",
            "over_issue_reason_note": "装配过程损坏需补料",
            "lines": [
                {
                    "material_id": 2002,
                    "material_code": "MAT-B",
                    "qty": "6",
                    "unit_price": "10",
                }
            ],
        },
    )
    assert pending.status_code == 200, pending.text
    data = pending.json()
    assert data["status"] == "OVER_ISSUE_BLOCKED"
    over_id = data["over_issue_id"]
    assert over_id

    decided = client.post(
        f"{ROOT}/over-issues/{over_id}/decide",
        headers=rh,
        json={"approve": True, "review_note": "生产主管同意"},
    )
    assert decided.status_code == 200, decided.text
    assert decided.json()["status"] == "APPROVED"
    assert decided.json()["issue"]["status"] == "ISSUED"


def test_return_reduces_net_cost_and_variance(client, db_session, wmc_case):
    case = wmc_case
    h = _auth(case)
    project_id = case["project"].id
    period = date.today().strftime("%Y-%m")

    client.post(
        f"{ROOT}/quotas",
        headers=h,
        json={
            "project_id": project_id,
            "lines": [
                {
                    "material_id": 3003,
                    "material_code": "MAT-C",
                    "planned_qty": "8",
                    "standard_unit_price": "20",
                }
            ],
        },
    )
    issue = client.post(
        f"{ROOT}/issues",
        headers=h,
        json={
            "project_id": project_id,
            "issue_date": date.today().isoformat(),
            "lines": [
                {
                    "material_id": 3003,
                    "material_code": "MAT-C",
                    "qty": "5",
                    "unit_price": "20",
                }
            ],
        },
    )
    assert issue.status_code == 200
    line_id = issue.json()["lines"][0]["id"]

    ret = client.post(
        f"{ROOT}/returns",
        headers=h,
        json={
            "project_id": project_id,
            "return_date": date.today().isoformat(),
            "lines": [
                {
                    "material_id": 3003,
                    "material_code": "MAT-C",
                    "qty": "2",
                    "unit_price": "20",
                    "source_issue_line_id": line_id,
                }
            ],
        },
    )
    assert ret.status_code == 200, ret.text
    assert ret.json()["status"] == "RETURNED"

    posted = client.post(
        f"{ROOT}/postings",
        headers=h,
        json={"project_id": project_id, "period": period},
    )
    assert posted.status_code == 200, posted.text
    assert Decimal(str(posted.json()["amount"])) == Decimal("60.00")

    variance = client.get(
        f"{ROOT}/variance",
        headers=h,
        params={"project_id": project_id, "month": period},
    )
    assert variance.status_code == 200
    rows = variance.json()["rows"]
    assert rows
    row = rows[0]
    assert Decimal(str(row["net_issue_cost"])) == Decimal("60.00")
    assert Decimal(str(row["booked_direct_material"])) == Decimal("60.00")
    assert "THREE_WAY_MISMATCH" in row["flags"] or Decimal(
        str(row["bom_standard_cost"])
    ) != Decimal(str(row["net_issue_cost"]))


def test_tenant_isolation(client, db_session, wmc_case):
    case = wmc_case
    h = _auth(case)
    oh = case["headers"]["outsider"]
    project_id = case["project"].id

    client.post(
        f"{ROOT}/quotas",
        headers=h,
        json={
            "project_id": project_id,
            "lines": [
                {
                    "material_id": 4004,
                    "material_code": "MAT-D",
                    "planned_qty": "3",
                    "standard_unit_price": "1",
                }
            ],
        },
    )
    issue = client.post(
        f"{ROOT}/issues",
        headers=h,
        json={
            "project_id": project_id,
            "issue_date": date.today().isoformat(),
            "lines": [
                {
                    "material_id": 4004,
                    "material_code": "MAT-D",
                    "qty": "1",
                    "unit_price": "1",
                }
            ],
        },
    )
    assert issue.status_code == 200
    issue_id = issue.json()["id"]

    listed = client.get(f"{ROOT}/issues", headers=oh)
    assert listed.status_code == 200
    assert all(item["id"] != issue_id for item in listed.json()["items"])

    detail = client.get(f"{ROOT}/issues/{issue_id}", headers=oh)
    assert detail.status_code == 404

    dash = client.get(f"{ROOT}/dashboard", headers=h)
    assert dash.status_code == 200
    assert "net_issue_cost" in dash.json()

    export = client.get(f"{ROOT}/export/ipo", headers=h, params={"fmt": "json"})
    assert export.status_code == 200
