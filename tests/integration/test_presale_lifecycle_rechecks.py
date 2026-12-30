"""非生产核对，使用测试用户和隔离数据库。"""

from decimal import Decimal
from uuid import uuid4
import pytest
from tests.integration.test_presale_lifecycle import Operator, seed_finished
from tests.integration.test_presale_lifecycle import archive, flow_sample  # noqa: F401
from app.modules.presale.models.lifecycle import PresaleEvent
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from app.models.project import Project, ProjectCost
from app.models.acceptance import AcceptanceOrder

pytestmark = pytest.mark.timeout(600)


def test_feedback_recalculated_and_upserted(db_session, client, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    state = op.commercial()
    project = db_session.get(Project, state["refs"]["project_id"])
    issue = seed_finished(db_session, project, op.a["user"].id)
    ready = op.read("/feedback")
    op.invoke("feedback", basis=ready["basis"], findings="首版技术经验", verified=True)
    old_case = op.read()["refs"]["case_id"]
    db_session.expire_all()
    cost = (
        db_session.query(ProjectCost)
        .filter_by(project_id=project.id, cost_basis="ACTUAL")
        .one()
    )
    cost.amount = Decimal("4500.50")
    issue.status = "OPEN"
    db_session.commit()
    changed = op.read("/feedback")
    assert changed["changed"] and changed["problems"]
    op.invoke(
        "feedback",
        basis=changed["basis"],
        findings="调整后记录",
        verified=True,
        status=422,
    )
    issue.status = "CLOSED"
    recheck = AcceptanceOrder(
        tenant_id=project.tenant_id,
        project_id=project.id,
        order_no=uuid4().hex,
        status="IN_PROGRESS",
        acceptance_type="FINAL",
    )
    db_session.add(recheck)
    db_session.commit()
    current = op.read("/feedback")
    assert current["problems"] and any("终验" in r for r in current["problems"])
    recheck.status = "COMPLETED"
    recheck.overall_result = "PASSED"
    db_session.commit()
    current = op.read("/feedback")
    assert current["changed"] and not current["problems"]
    assert Decimal(current["cost_deviation"]) == Decimal("500.50")
    old = client.get(
        "/api/v1/presale/project-library/projects/" + str(project.id),
        headers=op.h["owner"],
    ).json()
    assert (
        old["reviewed_cost"]["changed"] is True
        and Decimal(old["reviewed_cost"]["actual_total_cost"]) == 4300
    )
    op.invoke(
        "feedback", basis=current["basis"], findings="二次终验技术经验", verified=True
    )
    db_session.expire_all()
    case = (
        db_session.query(PresaleKnowledgeCase)
        .filter_by(source_project_id=project.id)
        .one()
    )
    assert case.id == old_case and "二次终验" in case.lessons_learned
    after = client.get(
        "/api/v1/presale/project-library/projects/" + str(project.id),
        headers=op.h["owner"],
    ).json()
    assert not after["reviewed_cost"]["changed"] and Decimal(
        after["reviewed_cost"]["actual_total_cost"]
    ) == Decimal("4500.50")
    events = (
        db_session.query(PresaleEvent)
        .filter_by(flow_id=state["id"], action="feedback")
        .order_by(PresaleEvent.revision)
        .all()
    )
    assert (
        len(events) == 2
        and events[0].snapshot["data"]["feedback"]["findings"] == "首版技术经验"
    )


def test_tenant_barrier_with_same_ticket_ids(client, db_session, flow_sample, test_tenant):
    op = Operator(client, flow_sample)
    op.intake()
    before = op.read()
    ids = [x["id"] for x in before["data"]["sources"]]
    op.a["ticket"].tenant_id = test_tenant.id
    db_session.commit()
    for role in ("owner", "engineer", "approver"):
        assert client.get(op.url, headers=op.h[role]).status_code == 404
        assert (
            client.get(
                op.url + "/sources/" + str(ids[0]), headers=op.h[role]
            ).status_code
            == 404
        )
    op.invoke("plan", status=404)


def test_price_drift_after_engineering(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    instruction = op.submit()
    op.invoke("engineering", role="engineer", **instruction)
    line = op.a["purchase"]
    line.unit_price = Decimal("1201")
    db_session.commit()
    op.invoke("quote", status=422)
    assert op.read()["status"] == "ENGINEERED"
    assert not op.read()["refs"]["quote_id"]


def test_replay_cannot_replace_price_or_lead_time(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    plan = op.plan()
    assert not any("不公开" in risk for risk in plan["risks"])
    current = op.read()
    key = str(uuid4())
    payload = dict(revision=current["revision"], key=key, action="cost", **op.cost_data)
    one = client.post(op.url + "/actions", headers=op.h["owner"], json=payload)
    assert one.status_code == 200
    repeated = client.post(op.url + "/actions", headers=op.h["owner"], json=payload)
    assert repeated.status_code == 200 and repeated.json()["replayed"]
    other = client.post(
        op.url + "/actions", headers=op.h["owner"], json=dict(payload, lead_days=105)
    )
    assert other.status_code == 409
    assert op.read()["data"]["estimate"]["lead_days"] == 60
