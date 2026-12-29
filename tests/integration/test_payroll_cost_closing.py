"""全程使用隔离库、虚构工号与薪酬，按人和来源独立复算。"""

from datetime import date, datetime
from decimal import Decimal
from uuid import uuid4
from copy import deepcopy
import pytest
from app.models.user import User
from app.models.project import Project, ProjectCost
from app.models.rd_project import RdProject, RdCost
from app.models.timesheet import Timesheet
from app.models.payroll_cost import PayrollRun, CostPosting, PayrollEvent, PayrollPeriod
from app.services.payroll_cost.reconcile import company_for
from tests.integration.test_presale_lifecycle import _employee

ROOT = "/api/v1/payroll-cost/"


@pytest.fixture
def period_case(client, db_session, admin_auth_headers, monkeypatch):
    import base64, os

    monkeypatch.setenv(
        "DATA_ENCRYPTION_KEY", base64.urlsafe_b64encode(os.urandom(32)).decode()
    )
    db = db_session
    admin = db.query(User).filter_by(username="admin").one()
    # 系统超管 tenant_id 必须为 NULL；薪酬用例落到默认租户。
    tid = admin.tenant_id
    if tid is None:
        from app.models.tenant import Tenant

        tenant = db.query(Tenant).order_by(Tenant.id.asc()).first()
        assert tenant is not None
        tid = tenant.id
    from app.models.timesheet_cost_rd_bridge import LaborBurdenRate

    if (
        db.query(LaborBurdenRate)
        .filter(
            LaborBurdenRate.tenant_id == tid,
            LaborBurdenRate.scope_type == "DEFAULT",
            LaborBurdenRate.is_active.is_(True),
        )
        .first()
        is None
    ):
        db.add(
            LaborBurdenRate(
                tenant_id=tid,
                scope_type="DEFAULT",
                base_hourly_rate=Decimal("100.00"),
                burden_factor=Decimal("1.4000"),
                effective_from=date(2020, 1, 1),
                is_active=True,
                created_by=admin.id,
            )
        )
        db.flush()
    k = uuid4().hex[:8]
    sample = dict(
        archive=dict(user=admin, suffix=k, tenant_id=tid), headers={}, people={}
    )
    maker = _employee(
        db,
        client,
        sample,
        "maker",
        [
            "cost:accounting:read",
            "cost:manage",
            "hr:read_sensitive",
            "timesheet:create",
        ],
    )
    auditor = _employee(
        db,
        client,
        sample,
        "auditor",
        [
            "cost:accounting:read",
            "finance:report:read",
            "approval:approve",
            "hr:read_sensitive",
        ],
    )
    _employee(
        db, client, sample, "pm", ["cost:read", "cost:accounting:read", "project:read"]
    )

    def add(model, **kw):
        v = model(tenant_id=tid, **kw)
        db.add(v)
        db.flush()
        return v

    people = {
        n: add(
            User,
            username=n + k,
            employee_no=n + k,
            password_hash="x",
            is_active=True,
            real_name="模拟同名",
        )
        for n in ["E1", "E2"]
    }
    projects = {
        n: add(
            Project,
            project_name="演示" + n,
            project_code=n + k,
            stage="S3",
            actual_cost=0,
            created_by=maker.id,
        )
        for n in ["A", "B"]
    }
    rd = add(
        RdProject,
        project_no="R" + k,
        project_name="算法验证",
        category_type="SELF",
        initiation_date=date(2026, 1, 1),
        status="IN_PROGRESS",
        approval_status="APPROVED",
        approved_by=auditor.id,
        approved_at=datetime(2026, 1, 1),
    )
    from sqlalchemy import extract

    used = {
        int(y)
        for (y,) in db.query(extract("year", Timesheet.work_date))
        .filter(Timesheet.tenant_id == tid)
        .distinct()
        if y
    }
    used.update(
        int(v[:4]) for (v,) in db.query(PayrollPeriod.period).filter_by(tenant_id=tid)
    )
    year = next(y for y in range(2071, 2100) if y not in used)
    # 不同测试的日期互不覆盖；只用每月 1 至 20 日作为模拟正常工时。
    month = f"{year}-03"
    dates = range(1, 21)
    clock = {}
    pay = []
    for code, works, rate in [
        ("E1", "A" * 10 + "B" * 6 + "R" * 4, 100),
        ("E2", "A" * 5 + "B" * 10 + "R" * 5, 150),
    ]:
        a = people[code]
        pay.append(
            dict(
                employee_no=a.employee_no,
                start=month + "-01",
                end=month + "-31",
                normal=rate * 160,
                employer=0,
                overtime=rate * 9,
                weekend=rate * 4,
                holiday=0,
                mode="FULL",
                total=rate * 173,
                evidence="人资签批-" + code,
            )
        )
        extra = (
            [
                (3, "A", "OVERTIME"),
                (6, "A", "OVERTIME"),
                (21, "B", "WEEKEND"),
                (26, "R", "OVERTIME"),
            ]
            if code == "E1"
            else [
                (7, "A", "WEEKEND"),
                (10, "B", "OVERTIME"),
                (11, "B", "OVERTIME"),
                (25, "R", "OVERTIME"),
            ]
        )
        for i, n, typ in [(d, n, "NORMAL") for d, n in zip(dates, works)] + extra:
            day = date(year, 3, i)
            hours = 8 if typ == "NORMAL" else 2
            add(
                Timesheet,
                user_id=a.id,
                user_name=a.real_name,
                work_date=day,
                hours=hours,
                overtime_type=typ,
                project_id=projects[n].id if n in projects else None,
                rd_project_id=rd.id if n == "R" else None,
                work_content="具体工序及试验记录" + n,
                task_name="工序" + n,
                status="APPROVED",
                created_by=a.id,
                approver_id=auditor.id,
                approve_time=datetime(year, 3, 31),
            )
            clock[a.employee_no, str(day), typ] = dict(
                employee_no=a.employee_no,
                day=str(day),
                kind=typ,
                hours=hours,
                evidence="原始考勤" + str(i),
            )
    db.commit()
    data = dict(
        company=company_for(db, tid),
        period=month,
        source_ref="ATE 模拟已核定工资",
        verified=True,
        staff_count=2,
        control_total=43250,
        payroll=pay,
        attendance=list(clock.values()),
    )
    base = ROOT + month
    hdr = sample["headers"]

    def get(actor="maker", status=200):
        res = client.get(base, headers=hdr[actor])
        assert res.status_code == status, res.text[:210]
        return res.json()

    def send(action, rev, actor="maker", status=200, **kw):
        body = dict(
            action=action, revision=rev, note="测试复核", request_id=str(uuid4())
        )
        if action == "stage":
            body["batch"] = data
        if action in ("submit", "request_reversal"):
            body["reviewer_id"] = auditor.id
        body.update(kw)
        res = client.post(base + "/actions", headers=hdr[actor], json=body)
        assert res.status_code == status, (action, res.status_code, res.text[:218])
        db.expire_all()
        return res.json()

    return dict(
        get=get,
        send=send,
        base=base,
        hdr=hdr,
        people=people,
        maker=maker,
        auditor=auditor,
        data=data,
        rd=rd,
        projects=projects,
        db=db,
        tid=tid,
    )


def test_salary_close_and_reverse(client, period_case):
    case = period_case
    get = case["get"]
    send = case["send"]
    db = case["db"]
    get("pm", 403)
    assert get()["status"] == "OPEN"
    key = str(uuid4())
    assert send("stage", 0, request_id=key)["status"] == "DRAFT"
    assert send("stage", 0, request_id=key)["replayed"]
    view = get()["current"]
    assert view["issues"] == []
    assert [a["pay"] for a in view["people"]] == [1730000, 2595000]
    assert [v["amount"] for v in view["totals"]] == [1520000, 1810000, 995000]
    assert len(view["lines"]) == 48
    assert (
        "原始考勤"
        not in db.query(PayrollRun).filter_by(maker_id=case["maker"].id).one().data
    )
    send("submit", 0, status=409)
    send("submit", 1, status=403, reviewer_id=case["maker"].id)
    assert send("submit", 1)["status"] == "REVIEW"
    send("approve", 2, status=403)
    assert send("approve", 2, "auditor")["status"] == "CLOSED"
    assert [p.actual_cost for p in case["projects"].values()] == [
        Decimal("15200.00"),
        Decimal("18100"),
    ]
    assert (
        db.query(RdCost).filter_by(rd_project_id=case["rd"].id).one().cost_amount
        == 9950
    )
    assert db.query(CostPosting).filter_by(run_id=view["id"]).count() == 3
    send("approve", 2, "auditor", status=409)
    send("stage", 3, status=409)
    assert send("request_reversal", 3)["status"] == "REVERSING"
    assert send("reverse", 4, "auditor")["status"] == "REVERSED"
    assert (
        sum(x.amount for x in db.query(CostPosting).filter_by(run_id=view["id"])) == 0
    )
    assert sum(p.actual_cost for p in case["projects"].values()) == 0
    assert db.query(PayrollEvent).filter_by(run_id=view["id"]).count() == 5
    assert len(get()["current"]["entries"]) == 6
    assert send("stage", 5)["version"] == 2
    assert get()["current"]["issues"] == []
    assert (
        client.get(
            case["base"] + "/export?version=1", headers=case["hdr"]["pm"]
        ).status_code
        == 403
    )


def test_salary_mismatch_and_stale_review(client, period_case):
    c = period_case
    send = c["send"]
    get = c["get"]
    db = c["db"]
    bad = deepcopy(c["data"])
    bad["attendance"][0]["hours"] = 7
    send("stage", 0, batch=bad)
    assert any("考勤" in item for item in get()["current"]["issues"])
    send("submit", 1, status=422)
    send("stage", 1)
    send("submit", 2)
    t = db.query(Timesheet).filter_by(user_id=c["people"]["E1"].id).first()
    t.hours = 1
    db.commit()
    send("approve", 3, "auditor", status=409)
    assert db.query(CostPosting).filter_by(run_id=get()["current"]["id"]).count() == 0
    send("reject", 3, "auditor")
    assert get()["status"] == "RETURNED"
    bad = deepcopy(c["data"])
    bad["staff_count"] = 1
    send("stage", 4, batch=bad, status=422)
    assert (
        db.query(PayrollPeriod).filter_by(period=c["data"]["period"]).one().revision
        == 4
    )


def _csv(kind, lines):
    import csv
    from io import StringIO
    from app.services.payroll_cost.bridge import FILES

    fields = FILES[kind][0]
    buf = StringIO()
    out = csv.writer(buf)
    out.writerow(fields)
    for line in lines:
        out.writerow([line.get(field, "") for field in fields.values()])
    return buf.getvalue().encode("utf-8-sig")


def _import(client, c, revision=0, status=200, **choices):
    data = c["data"]
    fields = {
        key: str(data[key])
        for key in ("staff_count", "control_total", "verified", "source_ref")
    }
    fields.update(revision=str(revision), request_id=str(uuid4()))
    fields.update(choices)
    files = {
        k: (k + ".csv", _csv(k, data[k]), "text/csv")
        for k in ("payroll", "attendance", "direct")
        if k in data
    }
    response = client.post(
        c["base"] + "/import", data=fields, files=files, headers=c["hdr"]["maker"]
    )
    assert response.status_code == status, response.text[:220]
    return response.json()


def _direct(c):
    db = c["db"]
    who = c["people"]["E1"]
    q = (
        db.query(Timesheet)
        .filter_by(user_id=who.id, overtime_type="OVERTIME")
        .order_by(Timesheet.work_date)
    )
    return [
        dict(
            timesheet_id=t.id,
            employee_no=who.employee_no,
            day=str(t.work_date),
            kind="OVERTIME",
            hours=2,
            amount=amount,
            evidence="加班审批单-" + str(t.id),
        )
        for t, amount in zip(q, ["175.01", "324.98", "400.01"])
    ]


def test_direct_overtime_machine_and_csv_audit(client, period_case):
    from app.models.payroll_cost import LaborTimeLink, PayrollAccess
    from app.models.project import Machine
    from collections import Counter
    import csv
    from io import StringIO

    c = period_case
    db = c["db"]
    send = c["send"]
    get = c["get"]
    base = c["base"]
    p = c["projects"]["A"]
    who = c["people"]["E1"]
    m = Machine(
        tenant_id=c["tid"],
        project_id=p.id,
        machine_code="SM" + str(p.id),
        machine_name="一号站",
    )
    db.add(m)
    db.flush()
    c["data"]["direct"] = _direct(c)
    for v in c["data"]["direct"][:2]:
        db.add(
            LaborTimeLink(
                tenant_id=c["tid"],
                timesheet_id=v["timesheet_id"],
                machine_id=m.id,
                start_at="19:00",
                end_at="21:00",
                reference="现场验收",
            )
        )
    db.commit()
    for k in ("payroll", "attendance", "direct"):
        tpl = client.get(ROOT + "template/" + k, headers=c["hdr"]["maker"])
        assert tpl.status_code == 200 and tpl.content == _csv(k, [])
    assert (
        client.get(base + "/readiness", headers=c["hdr"]["maker"]).json()["approved"]
        == 48
    )
    assert client.get(base + "/sources", headers=c["hdr"]["pm"]).status_code == 403
    assert (
        len(
            client.get(base + "/sources", headers=c["hdr"]["maker"])
            .content.decode("utf-8-sig")
            .splitlines()
        )
        == 49
    )
    assert (
        client.get(base + "/export?version=1", headers=c["hdr"]["maker"]).status_code
        == 404
    )
    assert _import(client, c)["status"] == "DRAFT"
    v = get()["current"]
    assert not v["issues"]
    pairs = Counter()
    for t in v["lines"]:
        pairs[t["employee_no"], t["destination"]] += t["amount"]
    assert pairs[who.employee_no, "P:" + str(p.id)] == 800000
    assert pairs[who.employee_no, f"P:{p.id}:M:{m.id}"] == 49999
    assert pairs[who.employee_no, "R:" + str(c["rd"].id)] == 360001
    assert [t["extra"] for t in v["lines"] if t.get("direct_ref")] == [
        17501,
        32498,
        40001,
    ]
    assert sum(pairs.values()) == 4325000
    send("submit", 1)
    send("approve", 2, "auditor")
    assert db.query(ProjectCost).filter_by(
        project_id=p.id, machine_id=m.id, source_type="PAYROLL"
    ).one().amount == Decimal("499.99")
    export = client.get(base + "/export?version=1", headers=c["hdr"]["auditor"])
    assert export.status_code == 200 and "no-store" in export.headers.get(
        "cache-control", ""
    )
    items = list(csv.DictReader(StringIO(export.content.decode("utf-8-sig"))))
    assert len(items) == 48 and len({t["原工时ID"] for t in items}) == 48
    assert sum(Decimal(t["金额"]) for t in items) == 43250
    assert sum(Decimal(t["加班费"]) for t in items) == 3250
    assert (
        db.query(PayrollAccess).filter_by(run_id=v["id"], purpose="EXPORT").count() == 1
    )
    assert client.get(base + "/access", headers=c["hdr"]["maker"]).status_code == 403
    assert any(
        r["purpose"] == "EXPORT"
        for r in client.get(base + "/access", headers=c["hdr"]["auditor"]).json()[
            "items"
        ]
    )


def test_missing_or_duplicate_direct_fails_closed(client, period_case):
    c = period_case
    send = c["send"]
    get = c["get"]
    direct = _direct(c)
    c["data"]["direct"] = direct + [direct[-1]]
    _import(client, c, status=422)
    c["data"]["direct"] = direct[:2]
    _import(client, c)
    assert any("直归原单" in t for t in get()["current"]["issues"])
    send("submit", 1, status=422)
    c["data"]["direct"] = deepcopy(direct)
    c["data"]["direct"][0]["employee_no"] = c["people"]["E2"].employee_no
    send("stage", 1)
    assert any("直归单" in t for t in get()["current"]["issues"])
    send("submit", 2, status=422)
    c["data"]["direct"] = direct
    _import(client, c, 2)
    assert not get()["current"]["issues"]


def test_fallback_accrual_is_replaced_once_and_locked(client, period_case):
    from app.services.payroll_cost.accrual import project_time, research_time
    from app.services.payroll_cost.locking import ensure_open
    from fastapi import HTTPException

    c = period_case
    send = c["send"]
    get = c["get"]
    db = c["db"]
    p = c["projects"]["A"]
    r = c["rd"]
    logs = db.query(Timesheet).filter_by(rd_project_id=r.id, status="APPROVED").all()
    r.linked_project_id = p.id
    logs[0].project_id = p.id
    db.commit()
    for _ in range(2):
        result = project_time(db, p.id)
        assert result["fallback_ids"] and len(result["costs"]) == 18
        assert all(cost.cost_basis == "PLAN" for cost in result["costs"])
        for t in logs:
            research_time(db, t)
        db.commit()
        assert db.query(RdCost).filter_by(
            rd_project_id=r.id, source_type="TIMESHEET"
        ).count() == len(logs)
        assert (
            db.query(ProjectCost)
            .filter_by(project_id=p.id, source_type="LABOR_COST")
            .count()
            == 18
        )
        assert p.actual_cost == 0
    send("stage", 0)
    assert not get()["current"]["issues"]
    send("submit", 1)
    send("approve", 2, "auditor")
    assert p.actual_cost == 15200 and r.total_cost == 9950
    assert db.query(RdCost).filter_by(
        rd_project_id=r.id, status="REPLACED"
    ).count() == len(logs)
    assert (
        db.query(ProjectCost).filter_by(project_id=p.id, cost_basis="REPLACED").count()
        == 18
    )
    assert project_time(db, p.id, recalculate=True)["locked"] == 18
    with pytest.raises(HTTPException) as e:
        ensure_open(db, c["tid"], logs[0].work_date)
    assert e.value.status_code == 409
    locked_day = str(logs[0].work_date)
    logs[0].hours = 5
    with pytest.raises(HTTPException):
        db.flush()
    db.rollback()
    trial = client.post(
        "/api/v1/timesheet/records",
        headers=c["hdr"]["maker"],
        json=dict(
            project_id=p.id, work_hours=2, work_date=locked_day, description="冲突模拟"
        ),
    )
    assert trial.status_code == 409
    sync = client.post(
        "/api/v1/timesheet/sync",
        headers=c["hdr"]["maker"],
        params=dict(year=int(locked_day[:4]), month=3),
    )
    assert sync.status_code == 409
    send("request_reversal", 3)
    send("reverse", 4, "auditor")
    assert r.total_cost == p.actual_cost == 0
    project_time(db, p.id)
    for t in logs:
        research_time(db, t)
    db.commit()
    send("stage", 5)
    assert not get()["current"]["issues"]
    send("submit", 6)
    send("approve", 7, "auditor")
    assert p.actual_cost == 15200 and r.total_cost == 9950


def test_two_sessions_racing_to_close_only_post_once(period_case, tmp_path):
    """复制隔离的 SQLite 测试数据，让两条不同连接同时复核同一版本。"""
    from concurrent.futures import ThreadPoolExecutor
    import sqlite3
    from threading import Barrier
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.services.payroll_cost.book import execute
    from app.services.payroll_cost.rules import Command

    c = period_case
    db = c["db"]
    c["send"]("stage", 0)
    c["send"]("submit", 1)
    run_id = c["get"]()["current"]["id"]
    approver = c["auditor"].id
    month = c["data"]["period"]
    project_ids = [p.id for p in c["projects"].values()]
    rd_id = c["rd"].id
    # 避免测试全局的内存连接和登录会话在两个线程共享。
    db.commit()
    target = tmp_path / "parallel-closing.db"
    dest = sqlite3.connect(target)
    try:
        db.connection().connection.driver_connection.backup(dest)
    finally:
        dest.close()
    engine = create_engine(f"sqlite:///{target}", connect_args={"timeout": 8})
    rendezvous = Barrier(2, timeout=20)

    def approve(key):
        with Session(engine, autoflush=False) as s:
            actor = s.get(User, approver)
            cmd = Command(action="approve", revision=2, request_id=key, note="核对无误")
            rendezvous.wait()
            try:
                return execute(s, actor, month, cmd)["status"]
            except HTTPException as exc:
                assert exc.status_code == 409
                return "CONFLICT"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(approve, [uuid4(), uuid4()]))
        assert sorted(outcomes) == ["CLOSED", "CONFLICT"]
        with Session(engine) as s:
            assert (
                s.query(PayrollEvent).filter_by(run_id=run_id, action="approve").count()
                == 1
            )
            assert s.query(CostPosting).filter_by(run_id=run_id).count() == 3
            delivery = [s.get(Project, p).actual_cost for p in project_ids]
            rd = s.query(RdCost).filter_by(rd_project_id=rd_id).one()
            assert delivery == [15200, 18100] and rd.cost_amount == 9950
            assert sum(delivery) + rd.cost_amount == 43250
    finally:
        engine.dispose()


def test_close_rolls_back_partial_posting_and_approval(period_case, monkeypatch):
    from app.services.payroll_cost import posting
    from app.models.approval import ApprovalInstance, ApprovalTask

    c = period_case
    db = c["db"]
    get = c["get"]
    send = c["send"]
    send("stage", 0)
    send("submit", 1)
    v = get()["current"]
    original = posting.rd_labor_type

    def interrupt(*a):
        raise ValueError("模拟第三笔入账中断")

    monkeypatch.setattr(posting, "rd_labor_type", interrupt)
    key = str(uuid4())
    send("approve", 2, "auditor", 422, request_id=key)
    assert get()["status"] == "REVIEW" and get()["revision"] == 2
    assert (
        db.query(ApprovalInstance).filter_by(id=v["approval_id"]).one().status
        == "PENDING"
    )
    assert (
        db.query(ApprovalTask)
        .filter_by(instance_id=v["approval_id"], status="PENDING")
        .count()
        == 1
    )
    assert db.query(CostPosting).filter_by(run_id=v["id"]).count() == 0
    assert (
        db.query(ProjectCost)
        .filter(ProjectCost.project_id.in_([p.id for p in c["projects"].values()]))
        .count()
        == 0
    )
    monkeypatch.setattr(posting, "rd_labor_type", original)
    assert send("approve", 2, "auditor", request_id=key)["status"] == "CLOSED"
    assert send("approve", 2, "auditor", request_id=key)["replayed"]
    assert db.query(CostPosting).filter_by(run_id=v["id"]).count() == 3
    send("approve", 2, "auditor", 409, request_id=key, note="变更内容")


def test_employee_coverage_approval_scope_and_legacy_records(period_case, monkeypatch):
    import json

    c = period_case
    db = c["db"]
    send = c["send"]
    get = c["get"]
    sample = deepcopy(c["data"])
    sample["company"] = "OTHER"
    send("stage", 0, batch=sample, status=422)
    sample = deepcopy(c["data"])
    p = sample["payroll"].pop()
    sample["staff_count"] = 1
    sample["control_total"] = 17300
    sample["attendance"] = [
        v for v in sample["attendance"] if v["employee_no"] != p["employee_no"]
    ]
    send("stage", 0, batch=sample)
    assert any("未匹配本月" in v for v in get()["current"]["issues"])
    send("submit", 1, status=422)
    who = c["people"]["E2"]
    no = who.employee_no
    who.employee_no = "OLD" + no
    who.is_active = False
    db.commit()
    send("stage", 1)
    assert any("未绑定" in v for v in get()["current"]["issues"])
    monkeypatch.setenv(
        "PAYROLL_EMPLOYEE_MAP", json.dumps({str(c["tid"]): {no: who.employee_no}})
    )
    send("stage", 2)
    assert not get()["current"]["issues"]
    logs = db.query(Timesheet).filter_by(user_id=who.id).order_by(Timesheet.id).all()
    logs[0].approver_id = who.id
    logs[1].status = "SUBMITTED"
    logs[2].overtime_type = "UNKNOWN"
    logs[3].approver_id = None
    logs[4].work_content = ""
    c["rd"].approval_status = "PENDING"
    db.add(
        ProjectCost(
            tenant_id=c["tid"],
            project_id=c["projects"]["B"].id,
            cost_date=logs[1].work_date,
            cost_type="LABOR",
            amount=1,
            source_type="LABOR_COST",
            source_no="TS#999901",
        )
    )
    db.commit()
    send("stage", 3)
    issues = get()["current"]["issues"]
    for msg in (
        "自审",
        "未完成审批",
        "工时类型",
        "独立审批人",
        "缺少具体任务",
        "研发立项",
        "另有人工",
    ):
        assert any(msg in v for v in issues)
    send("submit", 4, status=422)


def test_withdraw_decline_and_stale_version(period_case, client):
    c = period_case
    send = c["send"]
    get = c["get"]
    send("stage", 0)
    send("submit", 1)
    send("withdraw", 2, "auditor", 403)
    send("withdraw", 2)
    assert get()["status"] == "RETURNED"
    send("stage", 3)
    send("submit", 4)
    send("approve", 5, "auditor")
    send("request_reversal", 6)
    assert get()["current"]["can_withdraw"]
    send("reject_reversal", 7, "auditor")
    assert get()["status"] == "CLOSED"
    assert [p.actual_cost for p in c["projects"].values()] == [15200, 18100]
    historic = client.get(c["base"] + "?version=1", headers=c["hdr"]["maker"]).json()[
        "current"
    ]
    assert not historic["is_latest"] and not historic["entries"]


def _salary_db(path, c):
    import sqlite3, json

    company = c["data"]["company"]
    month = c["data"]["period"]
    persons = {}
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE employee_payslip_periods(company TEXT,period TEXT,active_release_id INT);
            CREATE TABLE employee_payslip_releases(id INT,company TEXT,period TEXT,version INTEGER,source_sha256 TEXT,snapshot_json TEXT);
            CREATE TABLE hr_records(id INT,employee_id TEXT,company_code TEXT);
            CREATE TABLE employee_payslip_responses(hr_record_id INT,release_id INT,status TEXT);
        """)
        for i, p in enumerate(c["data"]["payroll"], 1):
            db.execute(
                "INSERT INTO hr_records VALUES(?,?,?)", (i, p["employee_no"], company)
            )
            db.execute(
                "INSERT INTO employee_payslip_responses VALUES(?,45,'confirmed')", (i,)
            )
            items = [
                dict(
                    key=str(n),
                    amount=str(a),
                    label=k,
                    source="核定薪资",
                    formula="核定金额",
                )
                for n, (k, a) in enumerate(
                    [
                        ("基本工资", p["normal"] + 35),
                        ("考勤扣款", -35),
                        ("加班", p["overtime"] + p["weekend"]),
                        ("公积金", -150),
                        ("个税", -300),
                    ]
                )
            ]
            persons[str(i)] = dict(
                hr_record_id=i,
                identity_digest="identity" + str(i),
                items=items,
                net_pay=str(p["total"] - 450),
            )
        db.execute(
            "INSERT INTO employee_payslip_releases VALUES(45,?,?,1,?,?)",
            (company, month, "a" * 64, json.dumps(persons)),
        )
        db.execute(
            "INSERT INTO employee_payslip_periods VALUES(?,?,45)", (company, month)
        )


def test_published_payroll_reverified_without_mutating_source(
    period_case, client, tmp_path, monkeypatch
):
    import sqlite3, json, hashlib

    c = period_case
    send = c["send"]
    get = c["get"]
    path = tmp_path / "published.db"
    _salary_db(path, c)
    monkeypatch.setenv(
        "SALARY_READONLY_SOURCES",
        json.dumps(
            {str(c["tid"]): dict(company=c["data"]["company"], database=str(path))}
        ),
    )
    before = hashlib.sha256(path.read_bytes()).hexdigest()
    assert get()["bridge"] and not get()["allow_file"]
    send("stage", 0, status=422)
    assert client.get(c["base"] + "/release", headers=c["hdr"]["pm"]).status_code == 403
    table = client.get(
        c["base"] + "/release", headers=c["hdr"]["maker"]
    ).content.decode("utf-8-sig")
    assert "16000.00,1300.00" in table and "24000.00,1950.00" in table
    assert "公积金" not in table
    pay = c["data"]["payroll"]
    pay[0]["normal"] += 20
    pay[0]["overtime"] -= 20
    _import(client, c, status=422, use_release="true")
    pay[0]["normal"] -= 20
    pay[0]["overtime"] += 20
    _import(client, c, use_release="true")
    assert get()["current"]["release"]["release_id"] == 45
    send("submit", 1)
    assert before == hashlib.sha256(path.read_bytes()).hexdigest()
    with sqlite3.connect(path) as d:
        d.execute(
            "UPDATE employee_payslip_responses SET status='disputed' WHERE hr_record_id=2"
        )
    send("approve", 2, "auditor", 422)
    with sqlite3.connect(path) as d:
        d.execute("UPDATE employee_payslip_responses SET status='confirmed'")
        d.execute("UPDATE employee_payslip_releases SET version=2")
    send("approve", 2, "auditor", 409)
    assert get()["status"] == "REVIEW"
    send("reject", 2, "auditor")
    _import(client, c, 3, use_release="true")
    send("submit", 4)
    send("approve", 5, "auditor")
    assert get()["status"] == "CLOSED"
    assert c["rd"].total_cost == 9950


def test_time_work_order_link_overlap_and_research_authorization(
    period_case, client
):
    from app.models.production.work_order import WorkOrder
    from app.models.production.worker import Worker
    from app.models.approval import ApprovalInstance, ApprovalTask
    from app.models.payroll_cost import LaborTimeLink
    from app.utils.init_approval_data import init_timesheet_approval_seeds

    db = period_case["db"]
    c = period_case
    tid = c["tid"]
    admin = db.query(User).filter_by(username="admin").one()
    sample = dict(
        archive=dict(user=admin, suffix=uuid4().hex[:7], tenant_id=tid),
        headers={},
        people={},
    )
    person = _employee(
        db,
        client,
        sample,
        "clock_user",
        [
            "timesheet:read",
            "timesheet:create",
            "timesheet:submit",
            "timesheet:delete",
            "timesheet:update",
        ],
    )
    from app.core.security import create_access_token, get_password_hash

    reviewer = User(
        tenant_id=tid,
        username="ts_reviewer_" + uuid4().hex[:6],
        password_hash=get_password_hash("admin123"),
        real_name="工时公司审批人",
        is_active=True,
        is_superuser=False,
        is_tenant_admin=True,
    )
    db.add(reviewer)
    db.flush()
    init_timesheet_approval_seeds(db, tenant_id=tid)
    person.employee_no = "WORK" + str(person.id)
    worker = Worker(
        tenant_id=tid,
        worker_no=person.employee_no,
        user_id=person.id,
        worker_name="测试操作员",
    )
    db.add(worker)
    db.flush()
    day = date.fromisoformat(c["data"]["period"] + "-22")
    order = WorkOrder(
        tenant_id=tid,
        work_order_no="T-" + uuid4().hex,
        project_id=c["projects"]["B"].id,
        task_name="现场调机",
        actual_hours=2,
        assigned_to=worker.id,
        status="COMPLETED",
        actual_end_time=datetime.combine(day, datetime.min.time()),
    )
    db.add(order)
    db.commit()
    h = sample["headers"]["clock_user"]
    url = "/api/v1/timesheet/"
    payload = dict(
        work_type="HOLIDAY",
        project_id=order.project_id,
        work_order_id=order.id,
        work_date=str(day),
        start_at="08:00",
        end_at="10:00",
        reference="假日工单审批",
        work_hours=2,
        description="现场调机记录",
    )
    first = client.post(url + "records", headers=h, json=payload)
    assert first.status_code == 201, first.text
    row = first.json()
    assert row["work_order_id"] == order.id and row["start_at"] == "08:00"
    assert client.post(url + "records", headers=h, json=payload).status_code == 409
    assert (
        client.post(
            url + "records", headers=h, json=dict(payload, work_hours=1)
        ).status_code
        == 422
    )
    assert (
        client.post(
            url + "records",
            headers=h,
            json=dict(
                payload,
                work_order_id=None,
                start_at="09:30",
                end_at="11:30",
                rd_project_id=c["rd"].id,
            ),
        ).status_code
        == 422
    )
    assert (
        client.post(
            url + "records",
            headers=h,
            json=dict(payload, project_id=c["projects"]["A"].id),
        ).status_code
        == 422
    )
    assert (
        client.put(
            url + "records/" + str(row["id"]), headers=h, json=dict(work_hours=1)
        ).status_code
        == 409
    )
    resp = client.post(
        url + "workflow/submit", headers=h, json=dict(timesheet_ids=[row["id"]])
    )
    assert resp.status_code == 200, resp.text
    db.expire_all()
    ins = (
        db.query(ApprovalInstance)
        .filter_by(entity_type="TIMESHEET", entity_id=row["id"], status="PENDING")
        .one()
    )
    task = db.query(ApprovalTask).filter_by(instance_id=ins.id, status="PENDING").one()
    assert (
        task.tenant_id
        == tid
        == task.node.tenant_id
        == ins.tenant_id
        == ins.flow.tenant_id
    )
    reviewer_headers = {
        "Authorization": "Bearer " + create_access_token(data={"sub": str(reviewer.id)})
    }
    assert task.assignee_id == reviewer.id
    assert (
        client.post(
            url + f"workflow/tasks/{task.id}/action",
            headers=h,
            json=dict(action="APPROVE"),
        ).status_code
        == 403
    )
    items = client.get(
        url + "pending/pending-approval", headers=reviewer_headers
    ).json()["items"]
    assert any(t["id"] == row["id"] for t in items)
    finish = client.post(
        url + f"workflow/tasks/{task.id}/action",
        headers=reviewer_headers,
        json=dict(action="APPROVE"),
    )
    assert finish.status_code == 200, finish.text[:120]
    db.expire_all()
    ts = db.get(Timesheet, row["id"])
    assert ts.status == "APPROVED" and ts.approver_id == reviewer.id and ts.approve_time
    assert db.query(LaborTimeLink).filter_by(timesheet_id=ts.id).count() == 1
    c["data"]["payroll"].append(
        dict(
            employee_no=person.employee_no,
            start=str(day),
            end=str(day),
            normal=0,
            employer=0,
            overtime=0,
            weekend=0,
            holiday="650.01",
            mode="FULL",
            total="650.01",
            evidence="外勤工资核定单",
        )
    )
    c["data"]["attendance"].append(
        dict(
            employee_no=person.employee_no,
            day=str(day),
            kind="HOLIDAY",
            hours=2,
            evidence="考勤单",
        )
    )
    c["data"].update(staff_count=3, control_total="43900.01")
    send = c["send"]
    get = c["get"]
    order.actual_hours = 3
    db.commit()
    send("stage", 0)
    assert any("生产工单" in issue for issue in get()["current"]["issues"])
    order.actual_hours = 2
    db.commit()
    send("stage", 1)
    assert not get()["current"]["issues"]
    send("submit", 2)
    send("approve", 3, "auditor")
    assert c["projects"]["B"].actual_cost == Decimal("18750.01")


def test_indirect_leave_comp_and_midmonth_raise(period_case):
    c = period_case
    db = c["db"]
    get = c["get"]
    send = c["send"]
    data = c["data"]
    who = c["people"]["E1"]
    pay = data["payroll"][0]
    logs = (
        db.query(Timesheet)
        .filter_by(user_id=who.id, overtime_type="NORMAL")
        .order_by(Timesheet.work_date)
        .all()
    )
    for i, kind in enumerate(["ADMIN", "INDIRECT", "SALES", "SERVICE", "LEAVE"]):
        logs[i].project_id = None
        logs[i].task_name = kind
    logs[4].overtime_type = "LEAVE"
    data["attendance"][4]["kind"] = "LEAVE"
    ot = (
        db.query(Timesheet)
        .filter_by(user_id=who.id, overtime_type="OVERTIME")
        .order_by(Timesheet.id)
        .first()
    )
    ot.overtime_type = "COMP_TIME"
    next(
        a
        for a in data["attendance"]
        if a["employee_no"] == who.employee_no
        and a["day"] == str(ot.work_date)
        and a["kind"] == "OVERTIME"
    )["kind"] = "COMP_TIME"
    db.commit()
    data["payroll"][:1] = [
        dict(
            pay,
            end=data["period"] + "-10",
            normal="8000.03",
            employer="200.07",
            overtime=300,
            weekend=0,
            total="8500.10",
        ),
        dict(
            pay,
            start=data["period"] + "-11",
            normal="10400.14",
            employer="250.01",
            overtime=390,
            weekend=520,
            total="11560.15",
        ),
    ]
    data["control_total"] = "46010.25"
    send("stage", 0)
    v = get()["current"]
    assert not v["issues"]
    assert [s["pay"] for s in v["people"]] == [850010, 1156015, 2595000]
    assert (
        sum(1 for t in v["lines"] if t["kind"] == "COMP_TIME" and t["amount"] == 0) == 1
    )
    assert sum(t["amount"] for t in v["totals"]) == 4601025
    assert {t["code"] for t in v["totals"] if ":" not in t["code"]} == {
        "ADMIN",
        "SALES",
        "INDIRECT",
        "SERVICE",
        "LEAVE",
    }
    send("submit", 1)
    send("approve", 2, "auditor")
    assert sum(Decimal(t["amount"]) for t in get()["current"]["entries"]) == Decimal(
        "46010.25"
    )


def test_no_key_no_write_and_safe_validation(period_case, client, monkeypatch, caplog):
    c = period_case
    get = c["get"]
    send = c["send"]
    data = deepcopy(c["data"])
    data["payroll"][1].update(normal="12.001", evidence="不可出现在调试日志的模拟薪资")
    res = client.post(
        c["base"] + "/actions",
        headers=c["hdr"]["maker"],
        json=dict(action="stage", revision=0, request_id=str(uuid4()), batch=data),
    )
    assert res.status_code == 422
    assert "不可出现在" not in res.text and "不可出现在" not in caplog.text
    monkeypatch.delenv("DATA_ENCRYPTION_KEY")
    assert not get()["protected"]
    send("stage", 0, status=503)
    assert get()["status"] == "OPEN"


def test_full_roster_many_people_and_rounding(period_case, client):
    """128 个同名工号、三类加班和混合口径。逐条精确到分，用独立算法复算。"""
    from collections import Counter
    from app.services.payroll_cost.rules import cents, dec
    from decimal import ROUND_FLOOR

    c = period_case
    db = c["db"]
    send = c["send"]
    get = c["get"]
    tid = c["tid"]
    data = c["data"]
    period = data["period"]
    year = int(period[:4])
    control = cents(data["control_total"])
    surname = "同名工程师"
    pay = data["payroll"]
    clock = data["attendance"]
    expected = Counter()
    reviewed = c["auditor"]
    projects = c["projects"]
    for i in range(126):
        code = f"U{c['maker'].id:05}-{i:03}"
        person = User(
            tenant_id=tid,
            username=code,
            employee_no=code,
            password_hash="x",
            real_name=surname,
            is_active=i % 8 != 0,
        )
        db.add(person)
        db.flush()
        org = 850_003 + 1147 * i
        over = 16423 + 81 * i
        rest = 21038 + 45 * i
        holiday = 25238 + 11 * i
        employer = 61001 + 43 * i
        total = org + over + rest + holiday + employer
        control += total
        mode = "FULL" if i % 2 == 0 else "PREMIUM"
        pay.append(
            dict(
                employee_no=code,
                start=period + "-01",
                end=period + "-31",
                normal=str(dec(org)),
                employer=str(dec(employer)),
                overtime=str(dec(over)),
                weekend=str(dec(rest)),
                holiday=str(dec(holiday)),
                total=str(dec(total)),
                mode=mode,
                evidence="模拟签批" + code,
            )
        )
        day_work = [(j + 1, "NORMAL", (j + i) % 3, 800) for j in range(20)]
        day_work.extend(
            [
                (1, "OVERTIME", 1, 125),
                (4, "OVERTIME", 2, 175),
                (5, "OVERTIME", 0, 150),
                (22, "WEEKEND", 2, 325),
                (23, "HOLIDAY", 0, 425),
                (24, "COMP_TIME", 1, 50),
            ]
        )
        day_work.sort(key=lambda row: row[0])
        for j, kind, dest, h in day_work:
            day = date(year, 3, j)
            p = projects["A" if dest == 0 else "B"] if dest < 2 else None
            db.add(
                Timesheet(
                    tenant_id=tid,
                    user_id=person.id,
                    user_name=surname,
                    work_date=day,
                    hours=dec(h),
                    overtime_type=kind,
                    project_id=p.id if p else None,
                    rd_project_id=c["rd"].id if dest == 2 else None,
                    work_content="设备验证" + code,
                    task_name="验证",
                    status="APPROVED",
                    created_by=person.id,
                    approver_id=reviewed.id,
                    approve_time=datetime(year, 3, 31),
                )
            )
            clock.append(
                dict(
                    employee_no=code,
                    day=str(day),
                    kind=kind,
                    hours=str(dec(h)),
                    evidence="考勤导出" + str(j),
                )
            )
        # 外部控制表按员工、分类、去向复算；先截分，再按未取整余数排序。
        for name, pool in [
            ("base", org),
            ("employer", employer),
            ("OVERTIME", over),
            ("WEEKEND", rest),
            ("HOLIDAY", holiday),
        ]:
            pool_lines = (
                [
                    v
                    for v in day_work
                    if (v[1] == "NORMAL" or mode == "PREMIUM" and v[1] != "COMP_TIME")
                ]
                if name in ("base", "employer")
                else [v for v in day_work if v[1] == name]
            )
            quotas = [
                Decimal(h) * pool / sum(r[3] for r in pool_lines)
                for _, _, _, h in pool_lines
            ]
            values = [int(q.to_integral_value(rounding=ROUND_FLOOR)) for q in quotas]
            for j in sorted(
                range(len(values)), key=lambda k: (values[k] - quotas[k], k)
            )[: pool - sum(values)]:
                values[j] += 1
            for item, amount in zip(pool_lines, values):
                dest = item[2]
                key = (
                    "R:" + str(c["rd"].id)
                    if dest == 2
                    else "P:" + str(projects["A" if dest == 0 else "B"].id)
                )
                expected[code, key, name] += amount
    db.commit()
    data.update(staff_count=128, control_total=str(dec(control)))
    _import(client, c)
    v = get()["current"]
    assert not v["issues"]
    assert len(v["people"]) == 128 and len(v["lines"]) == 3324
    assert all(p["pay"] == p["allocated"] and not p["difference"] for p in v["people"])
    actual = Counter()
    for t in v["lines"]:
        if t["employee_no"].startswith("U"):
            for key in ["base", "employer"]:
                actual[t["employee_no"], t["destination"], key] += t[key]
            if t["extra"]:
                actual[t["employee_no"], t["destination"], t["kind"]] += t["extra"]
    assert actual == expected
    assert len({l["id"] for l in v["lines"]}) == len(v["lines"])
    assert (
        sum(l["amount"] for l in v["lines"])
        == control
        == sum(v["amount"] for v in v["totals"])
    )
    send("submit", 1)
    send("approve", 2, "auditor")
    assert sum(p.actual_cost for p in projects.values()) + c["rd"].total_cost == dec(
        control
    )
    assert sum(Decimal(v["amount"]) for v in get()["current"]["entries"]) == dec(
        control
    )
