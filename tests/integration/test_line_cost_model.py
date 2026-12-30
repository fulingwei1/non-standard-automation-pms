"""大型非标线体。回算报价、事件归因、历史校准与技术评审。"""

from datetime import date, datetime
from decimal import Decimal as D
from uuid import uuid4
from copy import deepcopy
from io import BytesIO
import pytest
from app.modules.presale.services.line_cost import LineModel, estimate, calibrate
from app.models.project import Project, ProjectCost
from app.models.sales.quotes import QuoteItem, QuoteVersion
from app.models.acceptance import AcceptanceOrder
from app.modules.ecn.models.core import Ecn
from app.models.user import User
from tests.integration.test_presale_project_library import archive, archive_headers, BASE
from tests.integration.test_presale_lifecycle import flow_sample, Operator, _employee

pytestmark = pytest.mark.timeout(600)

PROFILE = dict(
    family="动力电池 EOL 测试线",
    stations=12,
    variants=3,
    interfaces=4,
    maturity="ADAPT",
    location="DOMESTIC",
    cycle_seconds="35",
)
DELAY = dict(
    cause="SITE",
    event="客户晚供料一个月",
    people=6,
    work_days="22",
    calendar_days=30,
    nights=30,
    hourly="150",
    hotel="280",
    per_diem="120",
    trips=1,
    return_fare="2000",
    probability="30",
    response="约定进场条件，超期按人天签单",
)
CHANGE = dict(
    cause="CUSTOMER",
    event="样件变更引起工装及程序返工",
    fixed="150000",
    probability="20",
    response="冻结接口图纸，变更先签价再执行",
)
MODEL = dict(
    profile=PROFILE,
    events=[DELAY, CHANGE],
    scope_checked=True,
    scope_note="原清单不含待料与变更，约定一次试产和两轮整改",
    customer_price="5000000",
    use_history=True,
)
SMALL = dict(
    profile=PROFILE,
    phases=[
        dict(
            stage="FAT",
            name="软件二次联调",
            people=1,
            calendar_days=1,
            work_days=1,
            hourly=100,
            evidence="不含现场服务",
        )
    ],
    events=[
        dict(
            cause="DESIGN",
            event="定位板改图",
            fixed="1000",
            probability="20",
            response="来料首件确认",
        )
    ],
    scope_checked=True,
    scope_note="不含本次新增的厂内联调，含一次驻场交付",
    customer_price="6900",
    use_history=False,
)


def test_material_loss_keeps_net_quantity_and_blocks_duplicate_kinds(
    client, archive_headers, archive
):
    def run(**fields):
        item = dict(
            name="裁切线缆",
            unit="厘米",
            source="estimate",
            reason="线束试切单 A1",
            quantity="10000",
            unit_cost="0.1234",
            loss_rate="0.015",
        )
        item.update(fields)
        return client.post(
            BASE + "/preview",
            headers=archive_headers,
            json=dict(archive["body"], items=[item]),
        )

    response = run()
    assert response.status_code == 200, response.text[:190]
    result = response.json()
    net, waste = result["items"]
    assert net["quantity"] == "10000" and net["unit_cost"] == "0.1234"
    assert net["cost_total"] == "1234.00" and waste["cost_total"] == "18.51"
    assert waste["evidence"]["net_line"] == 1 and waste["quantity"] == "1"
    assert result["cost_total"] == "1252.51"
    assert run(loss_rate="0").json()["cost_total"] == "1234.00"
    for bad in (
        dict(loss_rate="-0.01"),
        dict(loss_rate="0.00001"),
        dict(loss_rate="1.01"),
        dict(category="人工"),
        dict(category="服务"),
        dict(loss_rate="0", loss_reason="已在原单内计入"),
    ):
        assert run(**bad).status_code == 422


def test_line_loss_excludes_labor_and_stays_out_of_bom(client, flow_sample, db_session):
    from app.modules.presale.services.lifecycle.delivery import _draft_bom
    from app.modules.presale.models.lifecycle import PresaleFlow
    from app.models.material import BomItem

    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    payload = deepcopy(op.cost_data)
    first, second, _ = payload["items"]
    second.update(loss_rate="0.01", loss_reason="错误计入人工", category="材料")
    op.invoke("cost", status=422, **payload)
    payload["items"][1] = op.cost_data["items"][1]
    first.update(loss_rate="0.015")
    op.invoke("cost", status=422, **payload)
    first.update(loss_reason="夹具试制验证单")
    payload["line_model"] = deepcopy(SMALL)
    op.invoke("cost", **payload)
    op.invoke("review-submit")
    flow = db_session.query(PresaleFlow).filter_by(ticket_id=op.a["ticket"].id).one()
    data = flow.data["estimate"]
    assert data["kinds"] == [
        "material",
        "labor",
        "service",
        "service",
        "service",
        "service",
    ]
    assert data["pricing"]["cost_total"] == "5036.00"
    assert data["pricing"]["line_model"]["base"] == "4836.00"
    owner = db_session.get(User, flow.owner_id)
    bom = _draft_bom(db_session, op.a["p"], flow, owner)
    db_session.flush()
    assert bom.total_items == 1 and bom.total_amount == 2400
    assert db_session.query(BomItem).filter_by(bom_id=bom.id).one().quantity == 2


def test_large_line_percentages_and_control():
    result = estimate(LineModel(**MODEL), D("3750000"), D("25"), D("13"))
    assert result["matched"] == 0 and result["weight_pct"] == "0.00"
    assert (
        result["daily_impact"][0]["working_day"] == "9600.00"
        and result["daily_impact"][0]["stay_only"] == "2400.00"
    )
    assert result["single_events"][0]["margin"] == "20.15"
    assert (
        result["events"][0]["total"] == "242400.00" and result["reserve"] == "102720.00"
    )
    assert result["scenarios"][0]["margin"] == "25.00"
    assert result["scenarios"][1]["margin"] == "22.95"
    assert result["scenarios"][2]["margin"] == "17.15"
    assert result["stress"] == "4142400.00" and result["expected"] == "3852720.00"
    assert (
        result["target_price"] == "5136960.00"
        and result["target_taxed"] == "5804764.80"
    )
    assert result["scenarios"][2]["target_price"] == "5523200.00"
    a = estimate(
        LineModel(**dict(MODEL, events=[DELAY], strategy="STRESS")),
        D("3750000"),
        D("25"),
        D("13"),
    )
    assert a["stress"] == "3992400.00" and a["scenarios"][2]["margin"] == "20.15"
    assert a["target_price"] == "5323200.00"


def test_multiple_levers_including_tax_and_funding():
    params = dict(
        MODEL,
        customer_price="5650000",
        price_includes_tax=True,
        quote_mode="CAP",
        sales_pct=2,
        fixed_expense=30000,
        funding=[
            dict(
                balance=1000000,
                annual_pct="7.30",
                days=120,
                note="采购至验收首付款后平均占款",
            )
        ],
    )
    model = LineModel(**params)
    r = estimate(model, D("3750000"), D("25"), D("13"))
    assert r["financing"] == "24000.00" and r["expense"] == "54000.00"
    assert (
        r["offer"]["net"] == "5000000.00" and r["offer"]["contribution"] == "993280.00"
    )
    assert r["offer"]["gross"] == "1147280.00" and not r["offer"]["meets"]
    with pytest.raises(ValueError):
        LineModel(**dict(params, scope_checked=False))
    with pytest.raises(ValueError):
        LineModel(**dict(params, events=[DELAY, DELAY]))
    with pytest.raises(ValueError):
        LineModel(
            **dict(
                params,
                events=[
                    dict(DELAY, exclusive_group="延期"),
                    dict(CHANGE, exclusive_group="延期"),
                ],
            )
        )
    with pytest.raises(ValueError):
        LineModel(
            **dict(
                params,
                events=[
                    dict(DELAY, exclusive_group="延期", probability=92),
                    dict(CHANGE, exclusive_group="延期", stress=False),
                ],
            )
        )
    with pytest.raises(ValueError):
        LineModel(**dict(params, events=[dict(DELAY, calendar_days=3)]))
    with pytest.raises(ValueError):
        LineModel(
            **dict(
                params,
                events=[dict(DELAY, work_days=1, overtime_hours=17, overtime_rate=230)],
            )
        )
    with pytest.raises(ValueError):
        LineModel(**dict(params, events=[dict(DELAY, probability=101)]))


def _record(i):
    gross = 200 if i < 2 else 0
    return dict(
        project_id=i + 1,
        version=1,
        profile=PROFILE,
        base="1000",
        actual=str(1100 + gross),
        fingerprint="trial" + str(i),
        estimated_hours=80,
        actual_hours=100,
        incidents=[dict(gross="120", cause="DESIGN"), dict(gross="80", cause="DESIGN")]
        if gross
        else [],
    )


def test_empirical_estimation_includes_explicit_controls_once():
    sample = [_record(i) for i in range(5)]
    sample.append(dict(_record(6), profile=dict(PROFILE, interfaces=20)))
    form = LineModel(
        **dict(
            SMALL,
            phases=[],
            use_history=True,
            events=[dict(SMALL["events"][0], fixed=500)],
        )
    )
    details = estimate(form, D(1000), D(25), D(13), sample)
    assert details["matched"] == 5 and details["weight_pct"] == "50.00"
    assert (
        details["history"][0]["frequency"] == "40.00"
        and details["history"][0]["mean_loss_pct"] == "20.00"
    )
    assert details["hours_pct"] == "25.00" and details["clean_bias_pct"] == "10.00"
    assert (
        details["residual"] == "50.00"
        and details["reserve"] == "90.00"
        and details["expected"] == "1140.00"
    )
    assert details["stress"] == "1550.00" and details["historical_p80"] == "1300.00"
    assert details == estimate(form, D(1000), D(25), D(13), list(reversed(sample)))
    with pytest.raises(ValueError):
        calibrate(form.profile, [sample[0], sample[0]])


def test_demo_seed_cannot_supply_costs_or_history(
    client, archive, archive_headers, db_session
):
    from app.models.purchase import PurchaseOrder

    h = archive_headers
    p = archive["p"]
    order = db_session.get(PurchaseOrder, archive["purchase"].order_id)
    url = BASE + "/projects/" + str(p.id)
    assert (
        client.post(BASE + "/preview", headers=h, json=archive["body"]).status_code
        == 200
    )
    order.order_no = "DEMO26-PO-" + archive["suffix"]
    db_session.commit()
    assert (
        client.post(BASE + "/preview", headers=h, json=archive["body"]).status_code
        == 422
    )
    order.order_no = "OT" + archive["suffix"]
    p.project_code = "DEMO26-PRJ-" + archive["suffix"]
    db_session.commit()
    item = client.get(url, headers=h).json()
    assert item["project"]["seeded"] and not item["purchases"] and not item["bom"]
    assert (
        client.post(BASE + "/preview", headers=h, json=archive["body"]).status_code
        == 422
    )
    state = client.get(url + "/cost-sample", headers=h).json()
    assert "演示项目不能用于报价校准" in state["problems"]
    assert (
        client.post(
            url + "/cost-sample",
            headers=h,
            json=dict(
                profile=PROFILE,
                baseline=1000,
                source_ref="演练来源",
                basis=state["basis"],
                no_incidents="没有异常记录",
                verified=True,
            ),
        ).status_code
        == 422
    )


def test_history_checklist_is_scoped_and_explains_missing_evidence(
    client, archive, archive_headers, db_session
):
    admin = archive["user"]
    marker = uuid4().hex[:9]
    sample = dict(archive=dict(user=admin, suffix=marker), people={}, headers={})
    _employee(
        db_session, client, sample, "hist_limited", ["knowledge:read", "project:read"]
    )
    ready = Project(
        tenant_id=admin.tenant_id,
        project_code="HL" + marker,
        project_name="完工待核" + marker,
        status="COMPLETED",
        stage="S8",
        is_active=True,
    )
    hidden = Project(
        tenant_id=None,
        project_code="HX" + marker,
        project_name="外部完工" + marker,
        status="COMPLETED",
        stage="S9",
        is_active=True,
    )
    running = Project(
        tenant_id=admin.tenant_id,
        project_code="HR" + marker,
        project_name="在制" + marker,
        status="ST03",
        stage="S3",
        is_active=True,
    )
    db_session.add_all([ready, hidden, running])
    db_session.flush()
    from sqlalchemy import update

    db_session.execute(
        update(Project).where(Project.id == hidden.id).values(tenant_id=None)
    )
    db_session.commit()
    path = BASE + "/projects"
    req = dict(check_samples=True, keyword=marker, page_size=50)
    assert (
        client.get(
            path, headers=sample["headers"]["hist_limited"], params=req
        ).status_code
        == 403
    )
    reply = client.get(path, headers=archive_headers, params=req)
    assert reply.status_code == 200, reply.text[:230]
    result = reply.json()
    assert result["page_size"] == 20 and result["total"] == 1
    card = result["items"][0]
    assert card["id"] == ready.id
    assert card["readiness"]["status"] == "补原单"
    assert "未取得最新终验通过记录" in card["readiness"]["problems"]
    assert "actual" not in card["readiness"] and "costs" not in card["readiness"]
    raw = client.get(
        path, headers=archive_headers, params=dict(keyword=marker)
    ).json()
    assert raw["total"] == 2 and "readiness" not in raw["items"][0]


def test_history_capture_review_recheck_and_stale_draft(
    client, archive, archive_headers, db_session
):
    db = db_session
    owner = archive["user"]
    tid = owner.tenant_id
    sample = dict(
        archive=dict(user=owner, suffix=uuid4().hex[:6]), people={}, headers={}
    )
    auditor = _employee(
        db,
        client,
        sample,
        "hist_reviewer",
        [
            "knowledge:read",
            "project:read",
            "cost:read",
            "timesheet:read",
            "acceptance:read",
            "cost:manage",
            "approval:approve",
        ],
    )
    h = archive_headers
    rh = sample["headers"]["hist_reviewer"]

    def add(model, **kw):
        v = model(tenant_id=tid, **kw)
        db.add(v)
        db.flush()
        return v

    refs = []
    for i in range(3):
        suffix = uuid4().hex[:7]
        p = add(
            Project,
            project_code="L" + suffix,
            project_name="模拟动力线",
            stage="S9",
            status="COMPLETED",
            is_active=True,
            actual_cost=1100 + (200 if i == 0 else 0),
            created_by=auditor.id,
            pm_id=auditor.id,
        )
        add(
            AcceptanceOrder,
            project_id=p.id,
            order_no="S" + suffix,
            acceptance_type="FINAL",
            status="COMPLETED",
            overall_result="PASSED",
            actual_end_date=datetime.now(),
        )
        material = add(
            ProjectCost,
            project_id=p.id,
            cost_type="MATERIAL",
            amount=600 + (200 if i == 0 else 0),
            cost_date=date.today(),
        )
        add(
            ProjectCost,
            project_id=p.id,
            cost_type="LABOR",
            amount=500,
            cost_date=date.today(),
            source_type="MANUAL",
        )
        change = (
            add(
                Ecn,
                project_id=p.id,
                ecn_no="C" + suffix,
                ecn_title="改版",
                status="APPROVED",
                cost_impact=9999,
                created_by=owner.id,
            )
            if not i
            else None
        )
        db.commit()
        url = f"{BASE}/projects/{p.id}/cost-sample"
        response = client.get(url, headers=h)
        assert response.status_code == 200, response.text[:200]
        info = response.json()
        assert not info["problems"]

        def sample_status():
            result = client.get(
                BASE + "/projects",
                headers=h,
                params=dict(keyword=p.project_code, check_samples=True),
            )
            return result.json()["items"][0]["readiness"]["status"]

        assert sample_status() == "待复盘"
        form = dict(
            basis=info["basis"],
            source_ref="原报价-" + suffix,
            baseline=1000,
            profile=PROFILE,
            verified=True,
        )
        if change:
            assert D(info["actual"]) == 1300 and D(info["ecn"][0]["estimate"]) == 9999
            event = dict(
                code="ECN01",
                cause="DESIGN",
                owner="INTERNAL",
                stage="FAT",
                ecn_ids=[change.id],
                issue="工装改图",
                lesson="增加干涉检查",
                evidence="更改记录与领料凭证",
                costs=[dict(cost_id=material.id, amount=200)],
            )
            form["incidents"] = [event]
            invalid = dict(form, incidents=[event, dict(event, code="ECN02")])
            assert client.post(url, headers=h, json=invalid).status_code == 422
            invalid = dict(
                form,
                incidents=[dict(event, costs=[dict(cost_id=material.id, amount=801)])],
            )
            assert client.post(url, headers=h, json=invalid).status_code == 422
            invalid = dict(form, incidents=[dict(event, recovery="200")])
            assert client.post(url, headers=h, json=invalid).status_code == 422
        else:
            assert client.post(url, headers=h, json=form).status_code == 422
            form["no_incidents"] = "核对变更及返工清单，本项目未发生异常"
        res = client.post(url, headers=h, json=form)
        assert res.status_code == 200, res.text[:230]
        assert client.post(url, headers=h, json=form).json()["replayed"]
        assert sample_status() == "待独立复核"
        sid = res.json()["id"]
        cmd = dict(key=str(uuid4()), decision="accept", comment="已逐单核对")
        check = f"{url}/{sid}/verify"
        assert client.post(check, headers=h, json=cmd).status_code == 403
        verify = client.post(check, headers=rh, json=cmd)
        assert verify.status_code == 200, verify.text[:240]
        assert client.post(check, headers=rh, json=cmd).json()["replayed"]
        assert sample_status() == "可参与匹配"
        refs.append((p, material, check))
    payload = dict(archive["body"], line_model=dict(SMALL, use_history=True))
    preview = client.post(BASE + "/preview", headers=h, json=payload)
    assert preview.status_code == 200, preview.text[:210]
    data = preview.json()["line_model"]
    lookup = dict(ticket_id=archive["ticket"].id, profile=PROFILE)
    detail = client.post(
        BASE + "/line-experience?page=1&page_size=2", headers=h, json=lookup
    )
    assert detail.status_code == 200, detail.text[:150]
    result = detail.json()
    assert (
        result["count"] == 3
        and result["weight"] == "37.50"
        and result["records"]["pages"] == 2
    )
    assert (
        result["token"] == data["history_token"]
        and result["statistics"][0]["events"] == 1
    )
    page = client.post(
        BASE + "/line-experience?page=2&page_size=2", headers=h, json=lookup
    ).json()
    assert page["records"]["items"][0]["events"][0]["lesson"] == "增加干涉检查"
    assert (
        client.post(BASE + "/line-experience", headers=rh, json=lookup).status_code
        == 403
    )
    different = client.post(
        BASE + "/line-experience",
        headers=h,
        json=dict(lookup, profile=dict(PROFILE, maturity="NEW")),
    ).json()
    assert not different["count"]
    assert data["matched"] == 3 and data["weight_pct"] == "37.50"
    assert (
        data["history"][0]["hits"] == 1 and data["history"][0]["frequency"] == "33.33"
    )
    assert data["clean_bias_pct"] == "10.00" and data["residual"] == "180.00"
    assert data["reserve"] == "245.00" and data["expected"] == "5225.00"
    save = dict(payload, request_id=str(uuid4()), confirmed=True)
    assert client.post(BASE + "/drafts", headers=h, json=save).status_code == 422
    save["line_model"] = dict(
        payload["line_model"], history_token=data["history_token"]
    )
    saved = client.post(BASE + "/drafts", headers=h, json=save)
    assert saved.status_code == 201, saved.text[:245]
    check = refs[1][2]
    assert (
        client.post(
            check,
            headers=rh,
            json=dict(decision="withdraw", key=str(uuid4()), comment="原始资料需复查"),
        ).status_code
        == 200
    )
    assert (
        client.post(
            BASE + "/drafts", headers=h, json=dict(save, request_id=str(uuid4()))
        ).status_code
        == 422
    )
    current = client.post(BASE + "/preview", headers=h, json=payload).json()[
        "line_model"
    ]
    assert current["matched"] == 2 and current["weight_pct"] == "0.00"
    p, cost, _ = refs[0]
    cost.amount += 1
    p.actual_cost += 1
    db.commit()
    assert (
        client.post(BASE + "/preview", headers=h, json=payload).json()["line_model"][
            "matched"
        ]
        == 1
    )


def test_linear_quote_to_approval_and_export(client, flow_sample, db_session):
    from openpyxl import load_workbook

    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    payload = dict(op.cost_data, line_model=deepcopy(SMALL))

    def preview():
        r = client.post(
            op.url + "/cost-preview",
            headers=op.h["owner"],
            json=dict(action="cost", revision=op.rev, key=str(uuid4()), **payload),
        )
        assert r.status_code == 200, r.text[:185]
        return r.json()

    payload["line_model"].update(quote_mode="CAP", customer_price="5000")
    assert preview()["margin_policy"]["level"] == "below"
    op.invoke("cost", **payload)
    op.invoke("review-submit", status=422)
    op.invoke("reopen", comment="重新商议目标毛利")
    payload["line_model"].update(customer_price="6900")
    sample = preview()
    prices = sample["pricing"]
    assert (
        prices["cost_total"] == "5000.00"
        and prices["subtotal"] == "6900.00"
        and prices["total"] == "7797.00"
    )
    assert prices["gross_margin"] == "27.54" and D(sample["estimated_hours"]) == 16
    assert len(sample["kinds"]) == len(prices["items"]) == 5
    op.invoke("cost", **payload)
    op.invoke("review-submit")
    state = op.read()
    op.invoke(
        "engineering",
        role="engineer",
        decision="approve",
        verified=True,
        comment="工期与授权范围已复核",
        dispositions=["按工装前置确认" for _ in state["data"]["plan"]["risks"]],
    )
    op.invoke("quote")
    state = op.read()
    version = db_session.get(QuoteVersion, state["refs"]["quote_version_id"])
    assert version.cost_total == 5000 and version.gross_margin == D("27.54")
    rows = db_session.query(QuoteItem).filter_by(quote_version_id=version.id).all()
    assert (
        sum(t.unit_price * t.qty for t in rows) == 6900
        and sum(t.cost * t.qty for t in rows) == 5000
    )
    quote_path = "/api/v1/sales/quotes/" + str(version.quote_id)
    parts = client.get(quote_path + "/cost-calculations", headers=op.h["owner"])
    assert parts.status_code == 200, parts.text[:160]
    results = parts.json()["data"]["summary"]
    assert (
        results["total_cost"] == 5000
        and results["total_price"] == 6900
        and results["gross_profit"] == 1900
    )
    assert (
        client.post(quote_path + "/recalculate", headers=op.h["owner"]).status_code
        == 409
    )
    assert (
        client.put(
            "/api/v1/sales/quotes/cost-breakdown/items/" + str(rows[0].id),
            json=dict(cost=1),
            headers=op.h["owner"],
        ).status_code
        == 409
    )
    download = client.get(
        op.url + "/exports/cost", params=dict(revision=op.rev), headers=op.h["owner"]
    )
    assert download.status_code == 200
    workbook = load_workbook(BytesIO(download.content), data_only=True)
    assert {"线体情景", "调试与出差", "风险事件", "风险校准"} <= set(
        workbook.sheetnames
    )
    assert float(workbook["线体情景"]["C4"].value) == 5000
    assert workbook["风险事件"]["A3"].value == "定位板改图"
    handover = op.commercial()
    pid = handover["refs"]["project_id"]
    db_session.expire_all()
    project = db_session.get(Project, pid)
    assert project.contract_amount == 7797 and project.budget_amount == 5000
    from app.models.sales.contracts import Contract
    from app.models.project import FinancialProjectCost
    from app.services.cost.cost_basis import sync_project_actual_cost

    def check():
        headers = op.h["owner"]
        response = client.get(f"/api/v1/quote-compare/{pid}", headers=headers)
        assert response.status_code == 200, response.text[:240]
        comparison = response.json()["project"]
        response = client.get(f"/api/v1/settlements/{pid}", headers=headers)
        assert response.status_code == 200, response.text[:240]
        settlement = response.json()
        assert comparison["actual_margin"] == settlement["grossMargin"]
        assert comparison["amount_without_tax"] == settlement["amountWithoutTax"]
        assert comparison["margin_note"] == settlement["marginNote"]
        response = client.get(
            "/api/v1/finance/project-profitability?limit=100", headers=headers
        )
        assert response.status_code == 200, response.text[:140]
        report = next(x for x in response.json() if x["projectId"] == pid)
        assert report["revenueWithoutTax"] == settlement["amountWithoutTax"]
        assert report["postedCost"] == settlement["totalCost"]
        assert report["profit"] == settlement["grossProfit"]
        assert report["margin"] == settlement["grossMargin"]
        assert report["marginNote"] == settlement["marginNote"]
        return comparison, settlement

    comparison, settlement = check()
    assert comparison["planned_margin"] == 27.54 and comparison["actual_margin"] is None
    assert len(settlement["milestones"]) == 3 and settlement["receivableAmount"] == 7797
    for amount, basis in [(5520, "ACTUAL"), (5000, "PLAN")]:
        db_session.add(
            ProjectCost(
                tenant_id=project.tenant_id,
                project_id=pid,
                cost_type="MATERIAL",
                cost_date=date.today(),
                amount=amount,
                cost_basis=basis,
            )
        )
    sync_project_actual_cost(db_session, pid)
    db_session.commit()
    comparison, settlement = check()
    assert (
        comparison["actual_margin"] == 20 and comparison["amount_without_tax"] == 6900
    )
    assert settlement["grossProfit"] == 1380 and settlement["totalCost"] == 5520
    assert settlement["contractAmount"] == 7797
    assert (
        client.get(f"/api/v1/settlements/{pid}", headers=op.h["engineer"]).status_code
        == 403
    )
    contract = db_session.get(Contract, project.contract_id)
    contract.tax_amount = 896
    db_session.commit()
    comparison, settlement = check()
    assert "价税" in comparison["margin_note"] and settlement["grossProfit"] is None
    contract.tax_amount = 897
    db_session.add(
        FinancialProjectCost(
            project_id=pid,
            tenant_id=project.tenant_id,
            cost_type="LABOR",
            cost_category="人工",
            amount=55,
            cost_date=date.today(),
            uploaded_by=op.a["user"].id,
        )
    )
    db_session.commit()
    comparison, settlement = check()
    assert "财务原单" in comparison["margin_note"] and settlement["grossMargin"] is None
    assert settlement["totalCost"] == 5520
