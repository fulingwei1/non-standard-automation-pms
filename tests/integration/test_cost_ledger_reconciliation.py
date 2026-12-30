"""财务单据、在制与历史工时回归。全部使用虚构工单和价格。"""

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4
import pytest
from app.models.user import User
from app.models.project import ProjectCost, Project, FinancialProjectCost
from app.models.production.material_tracking import MaterialConsumption
from app.models.production.work_order import WorkOrder
from app.models.material import Material
from app.models.rd_project import RdProject, RdCostType, RdCost, RdCostAllocationRule
from app.models.timesheet import Timesheet
from app.models.payroll_cost import CostOrigin
from app.services.cost.cost_basis import additional_financial_filter
from tests.integration.test_payroll_cost_closing import period_case  # noqa: F401


def _make(c, model, **values):
    obj = model(tenant_id=c["tid"], **values)
    c["db"].add(obj)
    c["db"].flush()
    return obj


def test_real_consumption_and_partial_completion_do_not_post_again(
    client, period_case, company_auth_headers
):
    c = period_case
    db = c["db"]
    pid = c["projects"]["A"].id
    key = uuid4().hex
    wo = _make(
        c,
        WorkOrder,
        project_id=pid,
        work_order_no=key,
        task_name="机架焊接",
        plan_qty=50,
        completed_qty=30,
        qualified_qty=30,
        status="IN_PROGRESS",
    )
    material = _make(c, Material, material_code=key, material_name="结构件")
    cost = _make(
        c,
        ProjectCost,
        project_id=pid,
        amount=4000,
        cost_date=date.today(),
        cost_type="EXPENSE",
        cost_basis="ACTUAL",
        cost_category="制造费用",
    )
    db.commit()
    url = "/api/v1/finance/batch-costs"
    form = dict(
        project_id=pid,
        work_order_id=wo.id,
        started_qty=50,
        material_pct=100,
        completion_pct=50,
        conversion_ids=[cost.id],
        evidence="车间核定投料与在制进度",
    )

    def submit(**kw):
        return client.post(url, json=dict(form, **kw), headers=company_auth_headers)

    assert submit().status_code == 422
    usage = _make(
        c,
        MaterialConsumption,
        project_id=pid,
        work_order_id=wo.id,
        material_id=material.id,
        consumption_no=key,
        material_name=material.material_name,
        material_code=key,
        consumption_qty=50,
        unit_price=100,
        total_cost=5000,
    )
    db.commit()
    assert submit(conversion_ids=[cost.id, cost.id]).status_code == 422
    assert not db.query(CostOrigin).filter_by(origin=f"WIP:{cost.id}").count()
    result = submit()
    assert result.status_code == 200, result.text[:200]
    data = result.json()["data"]
    assert (data["finished"], data["in_progress"], data["total"]) == (
        "6000.00",
        "3000.00",
        "9000.00",
    )
    assert data["pending_conversion"] == "1000.00"
    assert submit().json()["replayed"]
    assert db.query(ProjectCost).filter_by(project_id=pid).count() == 1
    usage.is_waste = True
    db.commit()
    assert submit().status_code == 422
    usage.is_waste = False
    wo.completed_qty = wo.qualified_qty = 50
    wo.status = "COMPLETED"
    db.commit()
    data = submit(completion_pct=0).json()["data"]
    assert (data["finished"], data["in_progress"]) == ("9000.00", "0.00")


def test_shared_pool_cent_conservation_and_replay(
    client, period_case, company_auth_headers
):
    c = period_case
    db = c["db"]
    a, b = c["projects"].values()
    url = "/api/v1/finance/shared-costs"
    form = dict(
        cost_date=str(date.today()),
        cost_type="车间水电",
        cost_category="制造费用",
        amount="599.99",
        allocation_method="按受益工时",
        source_no=uuid4().hex,
        description="复验用电量",
    )

    def post(url, body):
        return client.post(url, headers=company_auth_headers, json=body)

    assert post(url, dict(form, cost_type="LABOR")).status_code == 422
    result = post(url, form)
    assert result.status_code == 200
    assert post(url, form).json()["replayed"]
    assert post(url, dict(form, amount="600.01")).status_code == 409
    allocate = url + "/" + str(result.json()["id"]) + "/allocate"
    body = dict(
        targets=[dict(project_id=a.id, weight=3), dict(project_id=b.id, weight=2)],
        evidence="本月有效工时表",
    )
    assert (
        post(allocate, dict(body, targets=[body["targets"][0]] * 2)).status_code == 422
    )
    assert post(allocate, body).status_code == 200
    assert post(allocate, body).json()["replayed"]
    db.expire_all()
    assert a.actual_cost == Decimal("359.99") and b.actual_cost == 240
    assert (
        db.query(ProjectCost).filter(ProjectCost.project_id.in_((a.id, b.id))).count()
        == 2
    )
    assert post(allocate, dict(body, evidence="不同的权重依据")).status_code == 409
    resp = client.get(
        "/api/v1/finance/cost-documents?kind=SHARED", headers=c["hdr"]["pm"]
    )
    assert resp.status_code == 403


def test_rd_cost_allocation_cannot_reallocate_labor(
    client, period_case, company_auth_headers
):
    c = period_case
    db = c["db"]
    tid = c["tid"]
    rd = c["rd"]
    logs = (
        db.query(Timesheet).filter_by(rd_project_id=rd.id).order_by(Timesheet.id).all()
    )
    who = logs[0].user_id
    suffix = uuid4().hex[:9]
    other = _make(
        c,
        RdProject,
        project_no="R" + suffix,
        project_name="第二个获批的研发项目",
        category_type="SELF",
        initiation_date=rd.initiation_date,
        status=rd.status,
        approval_status="APPROVED",
        approved_by=rd.approved_by,
        approved_at=rd.approved_at,
    )
    for t in logs:
        if t.user_id != who:
            t.rd_project_id = other.id
    rule = _make(
        c,
        RdCostAllocationRule,
        rule_name="研发共用设备",
        rule_type="PROPORTION",
        allocation_basis="HOURS",
        project_ids=[rd.id, other.id],
    )
    records = []
    for i, (category, source) in enumerate(
        (("LABOR", "TIMESHEET"), ("LABOR", "CALCULATED"), ("OTHER", "MANUAL"))
    ):
        kind = _make(
            c,
            RdCostType,
            type_code=str(i) + suffix,
            type_name=category,
            category=category,
        )
        rec = _make(
            c,
            RdCost,
            cost_no=str(i) + "cost" + suffix,
            rd_project_id=rd.id,
            cost_type_id=kind.id,
            cost_date=logs[0].work_date,
            cost_amount=Decimal("100.01"),
            status="APPROVED",
            source_type=source,
            deductible_amount=Decimal("44.49"),
        )
        records.append(rec)
    db.commit()

    def post(ids):
        return client.post(
            "/api/v1/rd-projects/rd-costs/apply-allocation",
            params=[("rule_id", rule.id)] + [("cost_ids", r.id) for r in ids],
            headers=company_auth_headers,
        )

    assert post(records).status_code == 422
    resp = post(records[2:])
    assert resp.status_code == 200, resp.text
    assert post(records[2:]).status_code == 422
    db.expire_all()
    assert [r.status for r in records] == ["APPROVED", "APPROVED", "REPLACED"]
    parts = (
        db.query(RdCost)
        .filter_by(tenant_id=tid, source_type="ALLOCATED", source_id=records[2].id)
        .all()
    )
    assert len(parts) == 2 and sum(x.cost_amount for x in parts) == Decimal("100.01")
    assert sum(x.deductible_amount for x in parts) == Decimal("44.49")
    assert rd.total_cost + other.total_cost == Decimal("300.03")


def test_legacy_financial_hours_only_exclude_when_backed(period_case):
    from app.api.v1.endpoints.finance_reports import _project_cost_total

    c = period_case
    db = c["db"]
    p = c["projects"]["A"]
    uid = c["people"]["E1"].id
    when = date.fromisoformat(c["data"]["period"] + "-10")
    old = _make(
        c,
        FinancialProjectCost,
        project_id=p.id,
        cost_type="LABOR",
        cost_category="人工成本",
        cost_date=when,
        amount=200,
        source_type="TIMESHEET",
        source_no="503",
        uploaded_by=c["maker"].id,
        user_id=uid,
    )
    q = db.query(FinancialProjectCost).filter(
        FinancialProjectCost.project_id == p.id, additional_financial_filter()
    )
    db.commit()
    assert q.count() == 1 and _project_cost_total(p) == 200
    new = _make(
        c,
        ProjectCost,
        project_id=p.id,
        cost_date=when,
        amount=200,
        source_type="LABOR_COST",
        source_no="TS#503",
        source_id=uid,
        cost_type="LABOR",
    )
    db.commit()
    assert q.count() == 0 and _project_cost_total(p) == 200
    new.cost_basis = "PLAN"
    db.commit()
    assert q.count() == 1 and _project_cost_total(p) == 200
    old.source_type = "VOID_IMPORT"
    db.commit()
    assert q.count() == 0 and _project_cost_total(p) == 0


def test_labor_trial_uses_only_named_research_project_and_window(
    client, period_case, company_auth_headers
):
    c = period_case
    rd = c["rd"]
    db = c["db"]
    d = c["data"]["period"]
    payload = dict(rd_project_id=rd.id, start_date=d + "-01", end_date=d + "-31")
    endpoint = "/api/v1/rd-projects/rd-costs/calc-labor"
    for code, hours in (("E1", 34), ("E2", 42)):
        response = client.post(
            endpoint,
            headers=company_auth_headers,
            json=dict(payload, user_id=c["people"][code].id),
        )
        assert response.status_code == 200, response.text[:190]
        data = response.json()["data"]
        assert Decimal(str(data["total_hours"])) == hours and data["estimate_only"]
        assert data["fallback_count"] > 0
    unused = _make(
        c,
        RdProject,
        project_no=uuid4().hex,
        project_name="无工时",
        category_type="SELF",
        initiation_date=rd.initiation_date,
        status="IN_PROGRESS",
    )
    db.commit()
    response = client.post(
        endpoint,
        headers=company_auth_headers,
        json=dict(payload, rd_project_id=unused.id),
    )
    assert (
        response.status_code == 200
        and Decimal(str(response.json()["data"]["total_hours"])) == 0
    )
    assert db.query(RdCost).filter_by(rd_project_id=rd.id).count() == 0


def test_labor_report_includes_approved_only_and_pdf(
    client, period_case, company_auth_headers
):
    from app.services.cost.cost_collection_service import CostCollectionService
    from app.services.cost.cost_dashboard_service import CostDashboardService

    c = period_case
    db = c["db"]
    p = c["projects"]["A"]
    for kind, basis, amount in [
        ("人工成本", "ACTUAL", "329.52"),
        ("MATERIAL", "ACTUAL", "500.49"),
        ("LABOR", "PLAN", "109.99"),
        ("LABOR", "REPLACED", "827.00"),
    ]:
        _make(
            c,
            ProjectCost,
            project_id=p.id,
            cost_date=date.today(),
            cost_type=kind,
            cost_category=kind,
            cost_basis=basis,
            amount=Decimal(amount),
        )
    db.commit()
    summary = CostCollectionService(db).aggregate_cost_by_project(p.id)
    assert summary["total"] == Decimal("830.01")
    assert summary["categories"] == {
        "MATERIAL": Decimal("500.49"),
        "LABOR": Decimal("329.52"),
    }
    assert CostDashboardService(db).get_cost_trend(p.id, 12)[-1]["amount"] == Decimal(
        "830.01"
    )
    output = client.get(
        f"/api/v1/cost-ledger/projects/{p.id}/report", headers=company_auth_headers
    )
    assert (
        output.status_code == 200
        and output.content.startswith(b"%PDF")
        and output.content.rstrip().endswith(b"%%EOF")
    )
    assert len(output.content) > 1000
