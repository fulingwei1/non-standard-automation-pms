"""预算批量监控只扫描调用方数据范围内的项目；旧批量审批入口不得绕过引擎校验。"""

from uuid import uuid4

import pytest

from app.models.approval import (
    ApprovalFlowDefinition,
    ApprovalInstance,
    ApprovalNodeDefinition,
    ApprovalTask,
    ApprovalTemplate,
)
from app.models.project import Project
from tests.integration.test_payroll_cost_closing import period_case  # noqa: F401


@pytest.fixture
def scoped_pm(client, period_case):
    """pm 角色无显式数据范围（OWN），仅项目 A 由其负责。"""
    c = period_case
    from sqlalchemy.orm import object_session

    from tests.integration.test_presale_lifecycle import _employee

    session = object_session(c["maker"])
    sample = dict(
        archive=dict(
            user=c["maker"], suffix=uuid4().hex[:8], tenant_id=c["tid"]
        ),
        headers={},
        people={},
    )
    pm = _employee(
        session, client, sample, "budgetpm", ["cost:read", "cost:write", "project:read"]
    )
    c["projects"]["A"].pm_id = pm.id
    session.commit()
    return dict(
        db=session,
        user=pm,
        headers=sample["headers"]["budgetpm"],
        a=c["projects"]["A"].id,
        b=c["projects"]["B"].id,
    )


def _monitor(client, s, path, body):
    return client.post(
        f"/api/v1/projects/{s['a']}/costs/{path}", json=body, headers=s["headers"]
    )


@pytest.mark.parametrize("path", ["budget-monitor", "budget-check-all"])
def test_batch_budget_monitor_rejects_projects_outside_scope(client, scoped_pm, path):
    s = scoped_pm
    res = _monitor(client, s, path, {"project_ids": [s["a"], s["b"]]})
    assert res.status_code == 404, res.text[:300]
    assert "本公司项目" in res.json()["detail"]


def test_batch_budget_monitor_full_scan_stays_inside_scope(client, scoped_pm):
    s = scoped_pm
    res = _monitor(client, s, "budget-monitor", {"project_ids": None})
    assert res.status_code == 200, res.text[:300]
    scanned = {p["project_id"] for p in res.json()["data"]["projects"]}
    assert s["b"] not in scanned

    res = _monitor(client, s, "budget-monitor", {"project_ids": [s["a"]]})
    assert res.status_code == 200, res.text[:300]
    assert {p["project_id"] for p in res.json()["data"]["projects"]} <= {s["a"]}


def test_full_scan_with_no_open_project_in_scope_returns_empty(client, scoped_pm):
    """范围内项目均已完结时，不得退化为全库扫描。"""
    s = scoped_pm
    s["db"].query(Project).filter_by(id=s["a"]).update({Project.stage: "S9", Project.status: "COMPLETED"})
    s["db"].commit()
    res = _monitor(client, s, "budget-monitor", {"project_ids": None})
    assert res.status_code == 200, res.text[:300]
    assert res.json()["data"]["total_projects"] == 0
    assert res.json()["data"]["projects"] == []


def test_legacy_batch_approve_only_completes_own_pending_tasks(client, period_case):
    c = period_case
    maker, auditor = c["maker"], c["auditor"]
    from sqlalchemy.orm import object_session

    db = object_session(maker)
    tid = maker.tenant_id
    key = uuid4().hex[:8]
    template = ApprovalTemplate(
        tenant_id=tid,
        template_code="TEST_LEGACY_" + key,
        template_name="旧入口回归",
        category="TEST",
        entity_type="GENERIC",
        version=1,
        is_published=True,
    )
    db.add(template)
    db.flush()
    flow = ApprovalFlowDefinition(
        tenant_id=tid,
        template_id=template.id,
        flow_name="默认",
        is_default=True,
        version=1,
        is_active=True,
    )
    db.add(flow)
    db.flush()
    node = ApprovalNodeDefinition(
        tenant_id=tid,
        flow_id=flow.id,
        node_name="审核",
        node_code="TEST_LEGACY_NODE_" + key,
        node_order=1,
        node_type="APPROVAL",
        approval_mode="SINGLE",
        approver_type="FIXED_USER",
        approver_config={"user_ids": [auditor.id]},
        is_active=True,
    )
    db.add(node)
    db.flush()

    def make_task(entity_type, assignee):
        inst = ApprovalInstance(
            tenant_id=tid,
            instance_no="AP-TEST-" + uuid4().hex[:12],
            template_id=template.id,
            flow_id=flow.id,
            current_node_id=node.id,
            entity_type=entity_type,
            entity_id=1,
            initiator_id=maker.id,
            status="PENDING",
        )
        db.add(inst)
        db.flush()
        task = ApprovalTask(
            tenant_id=tid,
            instance_id=inst.id,
            node_id=node.id,
            assignee_id=assignee.id,
            status="PENDING",
            task_type="APPROVAL",
        )
        db.add(task)
        db.flush()
        return task

    foreign = make_task("GENERIC", maker)
    mine = make_task("GENERIC", auditor)
    db.commit()

    res = client.post(
        "/api/v1/approvals/tasks/batch-approve",
        json={"task_ids": [foreign.id, mine.id]},
        headers=c["hdr"]["auditor"],
    )
    assert res.status_code == 200, res.text[:300]
    assert res.json() == {"success_count": 1, "total": 2}
    db.expire_all()
    assert db.get(ApprovalTask, foreign.id).status == "PENDING"
    assert db.get(ApprovalTask, mine.id).status == "COMPLETED"

    timesheet_task = make_task("TIMESHEET", auditor)
    db.commit()
    res = client.post(
        "/api/v1/approvals/tasks/batch-approve",
        json={"task_ids": [timesheet_task.id]},
        headers=c["hdr"]["auditor"],
    )
    assert res.status_code == 409, res.text[:300]
    db.expire_all()
    assert db.get(ApprovalTask, timesheet_task.id).status == "PENDING"
