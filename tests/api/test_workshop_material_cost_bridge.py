"""车间材料成本桥接 API 冒烟。"""

from datetime import date
from uuid import uuid4

import pytest

from app.models.user import User
from app.models.project import Project
from tests.integration.test_presale_lifecycle import _employee

ROOT = "/api/v1/workshop-material-cost"
PERMS = [
    "workshop_material:read",
    "workshop_material:manage",
    "workshop_material:approve",
]


@pytest.fixture
def api_user(client, db_session):
    admin = db_session.query(User).filter_by(username="admin").one()
    from tests.helpers.company_tenant import resolve_company_tenant_id

    tid = resolve_company_tenant_id(db_session, admin)
    k = uuid4().hex[:8]
    sample = dict(
        archive=dict(user=admin, suffix=k, tenant_id=tid), headers={}, people={}
    )
    _employee(db_session, client, sample, "wmc_api", PERMS)
    project = Project(
        tenant_id=tid,
        project_code=f"PJ-API-{k}",
        project_name=f"API项目{k}",
        status="ACTIVE",
    )
    db_session.add(project)
    db_session.commit()
    return sample, project


def test_dashboard_and_quota_list(client, api_user):
    sample, project = api_user
    headers = sample["headers"]["wmc_api"]
    dash = client.get(f"{ROOT}/dashboard", headers=headers)
    assert dash.status_code == 200
    assert "pending_over_issues" in dash.json()

    created = client.post(
        f"{ROOT}/quotas",
        headers=headers,
        json={
            "project_id": project.id,
            "lines": [
                {
                    "material_id": 1,
                    "material_code": "X1",
                    "planned_qty": "2",
                    "standard_unit_price": "3.5",
                }
            ],
        },
    )
    assert created.status_code == 200
    listed = client.get(
        f"{ROOT}/quotas",
        headers=headers,
        params={"project_id": project.id, "keyword": "X1"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1


def test_issue_requires_auth(client):
    res = client.get(f"{ROOT}/dashboard")
    assert res.status_code in (401, 403)
