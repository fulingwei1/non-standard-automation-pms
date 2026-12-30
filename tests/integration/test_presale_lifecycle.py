"""售前到交付真实 API 链路。仅在测试库构造虚构业务和独立审批账号。"""

from datetime import date, timedelta, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from app.models.acceptance import AcceptanceOrder, AcceptanceIssue
from app.models.approval import (
    ApprovalTemplate,
    ApprovalFlowDefinition,
    ApprovalNodeDefinition,
)
from app.models.material import BomHeader, BomItem
from app.models.project import Project, ProjectCost, ProjectPaymentPlan
from app.models.sales.quotes import Quote, QuoteVersion
from app.models.sales.contracts import Contract
from app.models.timesheet import Timesheet
from app.models.user import User
from app.modules.presale.models.lifecycle import PresaleFlow, PresaleEvent
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from tests.integration.test_presale_project_library import archive  # noqa: F401

pytestmark = pytest.mark.timeout(600)

PREFIX = "/api/v1/presale/flows"
RAW = "FCT 功能测试设备。产品：电源控制板；工艺：扫码、通电、功能测试；节拍：35秒；精度：±0.5%；接口：MES、CAN；现场空间：3m×4m；安全：防护门互锁；验收标准：连续运行8小时，数据可追溯。"


def insert_approval(db, tenant_id, kind, uid):
    code = "SALES_" + kind + "_APPROVAL"
    # 必须使用应用在无请求上下文时建立的审批定义，测试只替换办理人。
    t = db.query(ApprovalTemplate).filter_by(template_code=code).one()
    f = (
        db.query(ApprovalFlowDefinition)
        .filter_by(template_id=t.id, tenant_id=tenant_id, is_default=True)
        .one()
    )
    node = db.query(ApprovalNodeDefinition).filter_by(flow_id=f.id, node_order=1).one()
    assert node.tenant_id == f.tenant_id == tenant_id
    node.approver_config = {"user_ids": [uid]}
    node.approver_type = "FIXED_USER"
    db.flush()
    return node


@pytest.fixture
def flow_sample(db_session, archive, client):
    db = db_session
    user = archive["user"]
    # 与其他用例提交的同名测试项目区分，确保查询使用本次询盘型号。
    archive["model"] = "电源控制板 MODEL" + str(archive["p"].id)
    archive["p"].requirements = archive["model"]
    archive["ticket"].applicant_name = user.real_name
    archive["ticket"].customer_name = archive["customer"].customer_name
    seed_nodes = [
        (node, node.approver_type, node.approver_config)
        for node in db.query(ApprovalNodeDefinition)
        .join(ApprovalFlowDefinition)
        .join(ApprovalTemplate)
        .filter(
            ApprovalTemplate.template_code.in_(
                ["SALES_QUOTE_APPROVAL", "SALES_CONTRACT_APPROVAL"]
            )
        )
    ]
    # 同一测试库的独立身份，权限由该测试库接管，不涉及实际用户。
    from tests.conftest import (
        _assign_role_to_user,
        _ensure_role,
        _ensure_role_permissions,
    )

    people = {}
    for role in ("engineer", "approver"):
        actor = User(
            tenant_id=archive["p"].tenant_id,
            username=role + archive["suffix"],
            real_name="测试" + role,
            password_hash=user.password_hash,
            is_active=True,
            is_superuser=False,
        )
        db.add(actor)
        db.flush()
        role_row = _ensure_role(db, "FLOW_" + role.upper(), role)
        codes = ["cost:read"] + (
            ["presale:manage"]
            if role == "engineer"
            else ["quote:approve", "contract:approve"]
        )
        _ensure_role_permissions(db, role_row, [(c, c) for c in codes])
        _assign_role_to_user(db, actor, role_row)
        people[role] = actor
    db.query(AcceptanceOrder).filter_by(project_id=archive["p"].id).update(
        {
            "status": "COMPLETED",
            "overall_result": "PASSED",
            "actual_end_date": datetime.now(),
        }
    )
    archive["ticket"].assignee_id = people["engineer"].id
    archive["ticket"].assignee_name = people["engineer"].real_name
    db.query(Timesheet).filter_by(project_id=archive["p"].id, status="APPROVED").update(
        {"task_name": "装配调试"}
    )
    nodes = {
        kind: insert_approval(db, archive["p"].tenant_id, kind, people["approver"].id)
        for kind in ("QUOTE", "CONTRACT")
    }
    db.commit()
    headers = {"owner": archive["headers"]}
    for role, actor in people.items():
        response = client.post(
            "/api/v1/auth/login",
            data={"username": actor.username, "password": "admin123"},
        )
        assert response.status_code == 200, response.text
        headers[role] = {"Authorization": "Bearer " + response.json()["access_token"]}
    yield dict(
        archive=archive,
        people=people,
        headers=headers,
        nodes=nodes,
        url=PREFIX + "/" + str(archive["ticket"].id),
    )
    db.rollback()
    for node, kind, config in seed_nodes:
        node.approver_type, node.approver_config = kind, config
    db.commit()


class Operator:
    def __init__(self, client, flow_sample):
        self.client = client
        self.sample = flow_sample
        self.url = flow_sample["url"]
        self.h = flow_sample["headers"]
        self.a = flow_sample["archive"]
        self.rev = 0

    def read(self, path="", role="owner"):
        res = self.client.get(self.url + path, headers=self.h[role])
        assert res.status_code == 200, res.text[:250]
        return res.json()

    def invoke(self, action, role="owner", status=200, **kw):
        data = {"action": action, "revision": self.rev, "key": str(uuid4()), **kw}
        res = self.client.post(self.url + "/actions", json=data, headers=self.h[role])
        assert res.status_code == status, (action, res.text[:560])
        if status == 200:
            assert res.json()["revision"] == self.rev + 1
            self.rev += 1
        return res.json()

    def intake(self):
        files = [
            (
                "files",
                ("spec.txt", "节拍：45秒；精度：±0.5%；2工位".encode(), "text/plain"),
            )
        ]
        payload = dict(
            inquiry=RAW.replace("电源控制板", self.a["model"]),
            revision=self.rev,
            key=str(uuid4()),
            kinds='["agreement"]',
            use_local_ai="false",
        )
        r = self.client.post(
            self.url + "/intake", headers=self.h["owner"], data=payload, files=files
        )
        assert r.status_code == 200, r.text[:450]
        self.rev += 1
        again = self.client.post(
            self.url + "/intake", headers=self.h["owner"], data=payload, files=files
        )
        assert again.json()["replayed"] is True and again.json()["revision"] == self.rev
        state = self.read()
        assert state["status"] == "ANALYZED"
        data = state["data"]
        fields = {f["key"]: f for f in data["analysis"]["fields"]}
        assert fields["cycle"]["state"] == "conflict" and not fields["cycle"]["value"]
        assert len(fields["cycle"]["candidates"]) == 2
        assert (
            self.client.get(
                self.url + "/sources/" + str(data["sources"][-1]["id"]),
                headers=self.h["owner"],
            ).content
            == files[0][1][1]
        )
        answers = {k: v["value"] for k, v in fields.items() if v["value"]}
        self.invoke("confirm", status=422, answers=answers, confirmation="待核对")
        self.invoke(
            "confirm",
            answers=dict(answers, cycle="35秒"),
            confirmation="复核技术协议补充条款一",
            backfill=True,
        )
        assert self.read()["data"]["backfill"]["backfilled"]

    def plan(self):
        rows = self.read("/matches")
        ref = next(x for x in rows if x["id"] == self.a["p"].id)
        assert ref["accepted"] and ref["modules"][0]["recommended"]
        self.invoke("plan", project_id=ref["id"], module_ids=[ref["modules"][0]["id"]])
        plan = self.read()["data"]["plan"]
        assert (
            len(plan["materials"]) == 1 and plan["materials"][0]["source"] == "purchase"
        )
        assert Decimal(plan["labor"][0]["quantity"]) == 8
        items = [
            dict(i, kind=kind, origin=idx)
            for idx, (i, kind) in enumerate(
                zip(self.a["body"]["items"], ["material", "labor", "service"])
            )
        ]
        items[-1]["origin"] = None
        self.cost_data = dict(
            items=items,
            overview=plan["overview"],
            lead_days=60,
            margin_pct="25",
            tax_pct="13",
        )
        return plan

    def submit(self):
        self.invoke("cost", **self.cost_data)
        result = self.read()["data"]["estimate"]
        assert Decimal(result["pricing"]["cost_total"]) == 4000
        self.invoke("review-submit")
        state = self.read()
        assert state["status"] == "REVIEW"
        return dict(
            decision="approve",
            comment="核对完成",
            verified=True,
            dispositions=["列入设计验证计划" for _ in state["data"]["plan"]["risks"]],
        )

    def price(self):
        review = self.submit()
        self.invoke("engineering", status=403, **review)
        self.invoke(
            "engineering", role="engineer", status=422, **dict(review, dispositions=[])
        )
        self.invoke("engineering", role="engineer", **review)
        self.invoke("quote")
        assert self.read()["status"] == "QUOTED"

    def approve(self, decision="approve"):
        task = next(
            t for t in self.read(role="approver")["approval"]["steps"] if t["mine"]
        )
        self.invoke(
            "decision",
            role="owner",
            status=403,
            task_id=task["id"],
            decision=decision,
            comment="越权测试",
        )
        self.invoke(
            "decision",
            role="approver",
            task_id=task["id"],
            decision=decision,
            comment="核对价格及条款",
        )
        assert self.read()["approval"]["status"] == (
            "APPROVED" if decision == "approve" else "REJECTED"
        )

    def commercial(self):
        self.invoke("quote-submit")
        args = dict(
            name="FCT工装交付合同",
            payment_terms="30/60/10",
            delivery_terms="签署后60天",
            acceptance="连续运行8小时",
        )
        self.invoke("contract", status=422, **args)
        self.approve()
        self.invoke("contract", **args)
        self.invoke("contract-submit")
        self.approve()
        self.invoke(
            "register-signature",
            signed_on=date.today().isoformat(),
            customer_reference="合同原件编号A",
            file_reference="测试归档001",
            verified=True,
        )
        self.invoke(
            "handover",
            manager_id=self.sample["people"]["engineer"].id,
            name="测试交接项目",
            delivery_date=str(date.today() + timedelta(days=60)),
            instructions="请复查工装接口、测试精度和现场工艺",
        )
        return self.read()


def seed_finished(db, project, user_id):
    project.stage = "S9"
    project.status = "ST30"
    db.add(
        ProjectCost(
            tenant_id=project.tenant_id,
            project_id=project.id,
            cost_type="物料",
            amount=4300,
            cost_basis="ACTUAL",
        )
    )
    db.add(
        ProjectCost(
            tenant_id=project.tenant_id,
            project_id=project.id,
            cost_type="预估",
            amount=99000,
            cost_basis="PLAN",
        )
    )
    db.add(
        Timesheet(
            tenant_id=project.tenant_id,
            project_id=project.id,
            user_id=user_id,
            work_date=date.today(),
            hours=9,
            status="APPROVED",
        )
    )
    order = AcceptanceOrder(
        tenant_id=project.tenant_id,
        project_id=project.id,
        order_no=uuid4().hex,
        acceptance_type="FINAL",
        overall_result="PASSED",
        status="COMPLETED",
        actual_end_date=datetime.now(),
        conclusion="连续运行验收完成",
    )
    db.add(order)
    db.flush()
    issue = AcceptanceIssue(
        tenant_id=project.tenant_id,
        order_id=order.id,
        issue_no=uuid4().hex,
        issue_type="DEFECT",
        severity="MAJOR",
        title="夹具磨损",
        description="模拟磨损",
        solution="更换定位销",
        status="CLOSED",
        is_blocking=True,
    )
    db.add(issue)
    db.commit()
    return issue


def test_inquiry_to_verified_knowledge(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    state = op.commercial()
    assert state["status"] == "HANDED_OVER"
    refs = state["refs"]
    db_session.expire_all()
    project = db_session.get(Project, refs["project_id"])
    v = db_session.get(QuoteVersion, refs["quote_version_id"])
    assert v.cost_total == project.budget_amount == 4000 and v.gross_margin == 25
    assert v.presale_solution_id == refs["solution_id"]
    assert db_session.get(Contract, refs["contract_id"]).project_id == project.id
    assert (
        db_session.query(ProjectPaymentPlan).filter_by(project_id=project.id).count()
        == 3
    )
    bom = db_session.query(BomHeader).filter_by(project_id=project.id).one()
    assert bom.status == "DRAFT" and not bom.is_latest
    assert db_session.query(BomItem).filter_by(bom_id=bom.id).one().quantity == 2
    assert op.read("/handover")["project_id"] == project.id
    assert op.read("/feedback")["problems"]
    issue = seed_finished(db_session, project, op.a["user"].id)
    ready = op.read("/feedback")
    assert (
        ready["problems"] == []
        and Decimal(ready["cost_deviation"]) == 300
        and Decimal(ready["approved_hours"]) == 9
    )
    args = dict(basis=ready["basis"], findings="下一台优化定位销寿命", verified=True)
    issue.solution = "调整夹具定位销直径"
    db_session.commit()
    op.invoke("feedback", status=422, **args)
    args["basis"] = op.read("/feedback")["basis"]
    op.invoke("feedback", **args)
    op.invoke("feedback", status=422, **args)
    db_session.expire_all()
    case = (
        db_session.query(PresaleKnowledgeCase)
        .filter_by(source_project_id=project.id)
        .one()
    )
    assert not case.is_public and "定位销直径" in case.lessons_learned
    assert op.read()["status"] == "CLOSED"
    retrieved = client.get(
        "/api/v1/presale/project-library/projects",
        params={"keyword": "优化定位销寿命"},
        headers=op.h["owner"],
    )
    assert retrieved.status_code == 200 and project.id in [
        row["id"] for row in retrieved.json()["items"]
    ]
    details = client.get(
        "/api/v1/presale/project-library/projects/" + str(project.id),
        headers=op.h["owner"],
    )
    assert case.id in [row["id"] for row in details.json()["cases"]]
    comparison = details.json()["reviewed_cost"]
    assert Decimal(comparison["quote_cost"]) == 4000
    assert Decimal(comparison["actual_total_cost"]) == 4300
    assert not comparison["changed"]
    from io import BytesIO
    from zipfile import ZipFile

    exported = client.get(
        op.url + "/exports/cost", params={"revision": op.rev}, headers=op.h["owner"]
    )
    assert exported.status_code == 200
    with ZipFile(BytesIO(exported.content)) as z:
        assert b"4300" in z.read("xl/worksheets/sheet1.xml")
    tags = client.get("/api/v1/presale/ai/knowledge-base/tags", headers=op.h["owner"])
    assert tags.status_code == 200 and "售前复盘" not in tags.json()["tags"]
    generic = client.get(
        "/api/v1/presale/ai/knowledge-base/search",
        params={"keyword": project.project_code},
        headers=op.h["owner"],
    )
    assert generic.status_code == 200 and not any(
        c["id"] == case.id for c in generic.json()["cases"]
    )
    assert (
        client.get(
            "/api/v1/presale/ai/case/" + str(case.id), headers=op.h["owner"]
        ).status_code
        == 200
    )
    assert not details.json()["bom"], "移交草稿不得进入已发布 BOM 库"
    assert (
        db_session.query(PresaleEvent).filter_by(flow_id=state["id"]).count() == op.rev
    )


def test_rejections_conflicts_and_retry(client, db_session, flow_sample):
    from app.models.approval import ApprovalInstance

    op = Operator(client, flow_sample)
    op.intake()
    assert client.get(op.url, headers=op.h["approver"]).status_code == 404
    assert (
        client.get(PREFIX + "/capabilities", headers=op.h["owner"]).status_code == 200
    )
    op.plan()
    before = op.read()
    op.invoke("cost", status=422, **dict(op.cost_data, items=op.cost_data["items"][1:]))
    assert op.read()["revision"] == before["revision"]
    review = op.submit()
    op.invoke(
        "engineering", role="engineer", decision="reject", comment="需补充调试工时"
    )
    rejected = op.read()
    assert rejected["status"] == "PLANNED"
    assert rejected["data"]["review"]["decision"] == "reject"
    op.price()
    assert op.read()["refs"]["solution_id"] != rejected["refs"]["solution_id"]
    quote_id = op.read()["refs"]["quote_id"]
    node = flow_sample["nodes"]["QUOTE"]
    target = node.approver_config
    node.approver_config = {"user_ids": []}
    db_session.commit()
    op.invoke("quote-submit", status=422)
    db_session.expire_all()
    assert db_session.get(Quote, quote_id).status == "DRAFT"
    assert (
        db_session.query(ApprovalInstance)
        .filter_by(entity_type="QUOTE", entity_id=quote_id)
        .count()
        == 0
    )
    node.approver_config = target
    db_session.commit()
    op.invoke("quote-submit")
    assert "analysis" not in op.read(role="approver")["data"]
    op.approve("reject")
    op.invoke("reopen", comment="客户修改设备范围")
    assert op.read()["status"] == "PLANNED"
    op.price()
    assert op.read()["refs"]["quote_id"] != quote_id
    op.invoke("quote-submit")
    op.approve()
    draft = dict(
        name="设备合同",
        payment_terms="30/60/10",
        delivery_terms="60天",
        acceptance="工厂验收全检",
    )
    op.invoke("contract", **draft)
    op.invoke("contract-submit")
    op.approve("reject")
    op.invoke("reopen", comment="付款条款调整")
    op.invoke("contract", **dict(draft, payment_terms="30/70"))
    op.invoke("contract-submit")
    op.approve()
    op.invoke(
        "register-signature",
        status=422,
        signed_on=str(date.today() + timedelta(days=1)),
        customer_reference="A-1",
        file_reference="测试凭证",
        verified=True,
    )
    assert op.read()["status"] == "CONTRACT_REVIEW"


def test_material_access_and_rollback(client, db_session, flow_sample, monkeypatch):
    from app.modules.presale.services.lifecycle import delivery

    op = Operator(client, flow_sample)
    op.intake()
    sid = op.read()["data"]["sources"][0]["id"]
    assert (
        client.get(f"{op.url}/sources/{sid}", headers=op.h["approver"]).status_code
        == 404
    )
    assert client.get(op.url + "/matches", headers=op.h["approver"]).status_code == 404
    op.plan()
    op.price()
    op.invoke("quote-submit")
    op.approve()
    op.invoke(
        "contract",
        name="测试合同",
        payment_terms="30/70",
        delivery_terms="交期60天",
        acceptance="按规格书验收",
    )
    op.invoke("contract-submit")
    op.approve()
    op.invoke(
        "register-signature",
        signed_on=str(date.today()),
        customer_reference="A-1",
        file_reference="档案测试",
        verified=True,
    )
    kw = dict(
        manager_id=op.sample["people"]["engineer"].id,
        name="模拟项目",
        delivery_date=str(date.today() + timedelta(days=60)),
        instructions="复核机械图纸",
    )
    original = delivery._draft_bom

    def fail_after_project(*args):
        raise ValueError("模拟移交写入失败")

    monkeypatch.setattr(delivery, "_draft_bom", fail_after_project)
    op.invoke("handover", status=422, **kw)
    db_session.expire_all()
    state = op.read()
    cid = state["refs"]["contract_id"]
    assert state["status"] == "SIGNED"
    assert not db_session.get(Contract, cid).project_id
    assert db_session.query(Project).filter_by(contract_id=cid).count() == 0
    monkeypatch.setattr(delivery, "_draft_bom", original)
    op.invoke("handover", **kw)
    db_session.expire_all()
    assert db_session.query(Project).filter_by(contract_id=cid).count() == 1
    assert op.read(role="engineer")["status"] == "HANDED_OVER"


def test_version_checks_and_margin(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    cmd = dict(
        op.cost_data, action="cost", key=str(uuid4()), revision=op.rev, margin_pct="15"
    )
    preview = client.post(op.url + "/cost-preview", headers=op.h["owner"], json=cmd)
    assert (
        preview.status_code == 200
        and preview.json()["margin_policy"]["level"] == "below"
    )
    op.invoke("cost", **dict(op.cost_data, margin_pct="15"))
    assert (
        client.post(op.url + "/actions", headers=op.h["owner"], json=cmd).status_code
        == 409
    )
    op.invoke("review-submit", status=422)
    op.invoke("reopen", comment="调整报价")
    op.price()
    state = op.read()
    version = db_session.get(QuoteVersion, state["refs"]["quote_version_id"])
    version.gross_margin = 77
    db_session.commit()
    op.invoke("quote-submit", status=422)
    assert op.read()["status"] == "QUOTED"


def test_shared_standards_are_limited_to_sourced_purchases(
    client, db_session, flow_sample
):
    op = Operator(client, flow_sample)
    std = op.a["standard"]
    std.tenant_id = None
    std.cost_source = "PURCHASE_HISTORY"
    std.source_description = "采购历史样本 · 2026"
    db_session.commit()
    url = "/api/v1/presale/project-library/prices"

    def prices():
        return client.get(
            url,
            headers=op.h["owner"],
            params={"source": "standard", "keyword": std.cost_code},
        ).json()["items"]

    assert prices()[0]["shared"] is True
    std.cost_source = "HISTORICAL_QUOTE"
    db_session.commit()
    assert not prices()
    std.cost_source = "PURCHASE_HISTORY"
    from app.models.tenant import Tenant

    other = Tenant(tenant_code="OTHER-STD", tenant_name="其他租户", status="ACTIVE")
    db_session.add(other)
    db_session.flush()
    std.tenant_id = other.id
    db_session.commit()
    assert not prices()


def test_new_inquiry_without_reference(client, flow_sample, db_session):
    op = Operator(client, flow_sample)
    args = dict(opportunity_id=op.a["opp"].id, title="新询盘设备验证" + op.a["suffix"])
    res = client.post(PREFIX + "/open", headers=op.h["owner"], json=args)
    assert res.status_code == 200, res.text[:380]
    assert (
        client.post(PREFIX + "/open", headers=op.h["owner"], json=args).json()["reused"]
        is True
    )
    op.url = PREFIX + "/" + str(res.json()["id"])
    op.intake()
    op.invoke("plan")
    plan = op.read()["data"]["plan"]
    assert len(plan["materials"]) >= 8
    assert {"定位夹具", "读码器及安装件", "通信适配器"} <= {
        r["name"] for r in plan["materials"]
    }
    assert "供电与气源" in plan["overview"] and "待澄清" in plan["overview"]
    assert len(plan["labor"]) >= 3
    assert all(x["unit_cost"] is None for x in plan["materials"])
    assert all(not x["recommended"] for x in plan["modules"])
    assert "概算" in plan["risks"][2]


def _employee(db, client, sample, role, codes):
    from tests.conftest import (
        _assign_role_to_user,
        _ensure_role,
        _ensure_role_permissions,
    )

    owner = sample["archive"]["user"]
    project = sample["archive"].get("p")
    if project is not None and project.tenant_id:
        tenant_id = project.tenant_id
    elif sample["archive"].get("tenant_id"):
        tenant_id = sample["archive"]["tenant_id"]
    else:
        from tests.helpers.company_tenant import resolve_company_tenant_id

        tenant_id = resolve_company_tenant_id(db, owner)
    actor = User(
        tenant_id=tenant_id,
        username=role + sample["archive"]["suffix"],
        real_name="模拟" + role,
        password_hash=owner.password_hash,
        is_active=True,
        is_superuser=False,
    )
    db.add(actor)
    db.flush()
    row = _ensure_role(db, "FLOW_" + role.upper(), role)
    _ensure_role_permissions(db, row, [(c, c) for c in codes])
    _assign_role_to_user(db, actor, row)
    db.commit()
    login = client.post(
        "/api/v1/auth/login", data={"username": actor.username, "password": "admin123"}
    )
    assert login.status_code == 200
    sample["headers"][role] = {
        "Authorization": "Bearer " + login.json()["access_token"]
    }
    sample["people"][role] = actor
    return actor


def test_regular_salesperson_with_scoped_history_and_handover(
    client, db_session, flow_sample
):
    seller = _employee(
        db_session,
        client,
        flow_sample,
        "salesperson",
        [
            "opportunity:read",
            "opportunity:update",
            "quote:create",
            "quote:read",
            "cost:read",
            "purchase:read",
            "timesheet:read",
            "knowledge:read",
            "knowledge:write",
            "project:read",
            "project:create",
            "acceptance:read",
            "contract:create",
            "contract:sign",
        ],
    )
    a = flow_sample["archive"]
    a["opp"].owner_id = seller.id
    a["ticket"].applicant_id = seller.id
    a["ticket"].created_by = seller.id
    a["p"].created_by = seller.id
    db_session.commit()
    flow_sample["headers"]["owner"] = flow_sample["headers"]["salesperson"]
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    state = op.commercial()
    assert state["status"] == "HANDED_OVER"
    db_session.expire_all()
    project = db_session.get(Project, state["refs"]["project_id"])
    assert project.created_by == seller.id and project.tenant_id == seller.tenant_id
    seed_finished(db_session, project, seller.id)
    feedback = op.read("/feedback")
    op.invoke("feedback", basis=feedback["basis"], findings="试制优化", verified=True)
    assert op.read()["status"] == "CLOSED"


def test_second_approval_node_cannot_be_skipped(
    client, db_session, flow_sample, request
):
    final = _employee(
        db_session, client, flow_sample, "final", ["quote:approve", "cost:read"]
    )
    first = flow_sample["nodes"]["QUOTE"]
    second = ApprovalNodeDefinition(
        tenant_id=first.tenant_id,
        flow_id=first.flow_id,
        node_name="第二人审核",
        node_code="TEST_FINAL",
        node_order=2,
        node_type="APPROVAL",
        approval_mode="SINGLE",
        approver_type="FIXED_USER",
        approver_config={"user_ids": [final.id]},
        is_active=True,
    )
    db_session.add(second)
    db_session.commit()

    def retire_node():
        second.is_active = False
        db_session.commit()

    request.addfinalizer(retire_node)
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    op.invoke("quote-submit")
    task = op.read(role="approver")["approval"]["steps"][0]["id"]
    op.invoke(
        "decision",
        role="approver",
        task_id=task,
        decision="approve",
        comment="首审通过",
    )
    state = op.read()
    assert state["approval"]["status"] == "PENDING"
    assert len(state["approval"]["steps"]) == 2
    args = dict(
        name="多节点验证",
        payment_terms="30/70",
        delivery_terms="60天",
        acceptance="按技术协议",
    )
    op.invoke("contract", status=422, **args)
    task2 = next(t for t in op.read(role="final")["approval"]["steps"] if t["mine"])
    op.invoke(
        "decision",
        role="approver",
        task_id=task2["id"],
        decision="approve",
        comment="不能代审",
        status=403,
    )
    op.invoke(
        "decision",
        role="final",
        task_id=task2["id"],
        decision="approve",
        comment="复核完毕",
    )
    assert op.read()["approval"]["status"] == "APPROVED"
    op.invoke("contract", **args)
    assert op.read()["status"] == "CONTRACT"


def test_retest_or_changed_bom_removes_reuse(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    plan = op.plan()
    assert plan["materials"][0]["number"] and plan["materials"][0]["version"]
    p = op.a["p"]
    order = AcceptanceOrder(
        tenant_id=p.tenant_id,
        project_id=p.id,
        order_no=uuid4().hex,
        acceptance_type="FINAL",
        status="IN_PROGRESS",
    )
    db_session.add(order)
    db_session.commit()

    def candidate():
        return next(t for t in op.read("/matches") if t["id"] == p.id)["modules"][0]

    assert not candidate()["recommended"]
    op.invoke("cost", status=422, **op.cost_data)
    order.status = "COMPLETED"
    order.overall_result = "FAILED"
    db_session.commit()
    assert not candidate()["recommended"]
    order.overall_result = "PASSED"
    db_session.commit()
    assert candidate()["recommended"]
    op.invoke("cost", **op.cost_data)
    op.a["line"].quantity = 3
    db_session.commit()
    op.invoke("review-submit", status=422)
    assert op.read()["status"] == "COSTED"


def test_role_visibility_and_seed_preservation(client, db_session, flow_sample):
    from app.utils.init_approval_data import init_approval_workflow_seeds

    user = _employee(db_session, client, flow_sample, "reader", ["knowledge:read"])
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    assert client.get(op.url, headers=op.h["reader"]).status_code == 404
    op.a["ticket"].pm_user_id = user.id
    db_session.commit()
    assert "plan" not in op.read(role="reader")["data"]
    assert client.get(op.url + "/matches", headers=op.h["reader"]).status_code == 403
    node = flow_sample["nodes"]["QUOTE"]
    template = db_session.get(
        ApprovalTemplate,
        db_session.get(ApprovalFlowDefinition, node.flow_id).template_id,
    )
    initial_state = template.is_published
    template.is_published = False
    assigned = node.approver_config
    init_approval_workflow_seeds(db_session)
    db_session.flush()
    db_session.refresh(node)
    db_session.refresh(template)
    assert not template.is_published and node.approver_config == assigned
    template.is_published = initial_state
    db_session.commit()


def test_bound_quote_and_contract_protected_in_legacy_pages(
    client, db_session, flow_sample
):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    qid = op.read()["refs"]["quote_id"]
    qurl = f"/api/v1/sales/quotes/{qid}"
    assert (
        client.put(
            qurl, json={"valid_until": "2099-01-01"}, headers=op.h["owner"]
        ).status_code
        == 409
    )
    assert (
        client.post(qurl + "/versions", json={}, headers=op.h["owner"]).status_code
        == 409
    )
    op.invoke("quote-submit")
    op.approve()
    contract_url = "/api/v1/sales/contracts"
    assert (
        client.post(
            contract_url + "/from-quote", json={"quote_id": qid}, headers=op.h["owner"]
        ).status_code
        == 409
    )
    op.invoke(
        "contract",
        name="测试审批单",
        payment_terms="30/70",
        delivery_terms="60天",
        acceptance="试机验证",
    )
    cid = op.read()["refs"]["contract_id"]
    assert (
        client.delete(f"{contract_url}/{cid}", headers=op.h["owner"]).status_code == 409
    )
    assert (
        client.post(
            f"{contract_url}/{cid}/sign",
            json={"signed_date": str(date.today())},
            headers=op.h["owner"],
        ).status_code
        == 409
    )
    assert op.read()["status"] == "CONTRACT"


def test_inquiry_before_opportunity_and_explicit_binding(client, flow_sample):
    op = Operator(client, flow_sample)
    args = dict(customer_name="询盘客户简称", title="独立新询盘" + op.a["suffix"])
    res = client.post(PREFIX + "/open", headers=op.h["owner"], json=args)
    assert res.status_code == 200, res.text[:300]
    op.url = PREFIX + "/" + str(res.json()["id"])
    assert not op.read()["ticket"]["opportunity_id"]
    inquiry = client.post(
        op.url + "/intake",
        headers=op.h["owner"],
        data=dict(inquiry=RAW, use_local_ai="false", key=str(uuid4()), revision=0),
    )
    assert inquiry.status_code == 200
    op.rev = 1
    fields = op.read()["data"]["analysis"]["fields"]
    op.invoke(
        "confirm",
        answers={r["key"]: r["value"] for r in fields},
        confirmation="技术邮件",
    )
    options = client.get(
        PREFIX + "/opportunities",
        params={"keyword": op.a["opp"].opp_code},
        headers=op.h["owner"],
    )
    assert options.status_code == 200, options.text
    item = next(o for o in options.json()["items"] if o["id"] == op.a["opp"].id)
    link = dict(
        opportunity_id=item["id"], customer_id=item["customer_id"], verified=True
    )
    op.invoke("link-opportunity", status=422, **dict(link, customer_id=987654))
    assert not op.read()["ticket"]["opportunity_id"]
    op.invoke("link-opportunity", **link)
    assert op.read()["ticket"]["customer"] == op.a["customer"].customer_name
    op.invoke("link-opportunity", status=422, **link)
    assert op.read()["status"] == "CONFIRMED"


def test_saved_files_are_separate_versioned_and_safe(client, flow_sample):
    from zipfile import ZipFile
    from io import BytesIO
    from lxml import etree

    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.cost_data["items"][-1]["reason"] = "=1+1"
    op.price()

    def download(kind, rev=None, role="owner"):
        return client.get(
            op.url + "/exports/" + kind,
            params={"revision": rev or op.rev},
            headers=op.h[role],
        )

    assert download("cost", op.rev - 1).status_code == 409
    assert download("cost", role="approver").status_code == 404
    word = download("proposal")
    assert word.status_code == 200 and word.headers["cache-control"] == "no-store"
    with ZipFile(BytesIO(word.content)) as z:
        xml = z.read("word/document.xml").decode()
        assert all(x in xml for x in ["定位夹具", "工程风险", "核对完成", "节拍验证"])
        assert all(
            x not in xml for x in ["4000.00", "毛利率", "5333.31", "=1+1", "1200.00"]
        )
    costs = download("cost")
    assert costs.status_code == 200 and costs.headers["cache-control"] == "no-store"
    with ZipFile(BytesIO(costs.content)) as z:
        for name in [
            "xl/worksheets/sheet1.xml",
            "xl/worksheets/sheet2.xml",
            "xl/worksheets/sheet3.xml",
        ]:
            root = etree.fromstring(z.read(name))
            assert not list(root.iter("{*}f"))
        texts = "".join(root.itertext())
        assert "1200" in texts and "=1+1" in texts
        assert "4000" in z.read("xl/worksheets/sheet1.xml").decode()
    assert op.read()["revision"] == op.rev


def test_scoped_approval_briefs_and_no_access_after_decision(
    client, db_session, flow_sample
):
    """按现有销售、财务及总经理岗位的不同授权组合验证，均无 cost:read。"""
    manager = _employee(
        db_session,
        client,
        flow_sample,
        "manager",
        ["quote:read", "quote:approve", "contract:read", "contract:approve"],
    )
    finance = _employee(
        db_session,
        client,
        flow_sample,
        "finance",
        ["contract:read", "approval:read", "approval:approve"],
    )
    final = _employee(
        db_session,
        client,
        flow_sample,
        "director",
        ["contract:read", "contract:approve"],
    )
    viewer = _employee(db_session, client, flow_sample, "viewer", ["contract:read"])
    op = Operator(client, flow_sample)
    q = flow_sample["nodes"]["QUOTE"]
    c = flow_sample["nodes"]["CONTRACT"]
    q.approver_config = {"user_ids": [viewer.id]}
    c.approver_config = {"user_ids": [manager.id]}
    extra = []
    for seq, actor in enumerate((finance, final), 2):
        node = ApprovalNodeDefinition(
            tenant_id=c.tenant_id,
            flow_id=c.flow_id,
            node_name="合同节点" + str(seq),
            node_code=f"TEST_BIZ_{seq}",
            node_order=seq,
            node_type="APPROVAL",
            approval_mode="SINGLE",
            approver_type="FIXED_USER",
            approver_config={"user_ids": [actor.id]},
            is_active=True,
        )
        db_session.add(node)
        extra.append(node)
    db_session.commit()
    try:
        op.intake()
        op.plan()
        op.price()
        op.invoke("quote-submit", status=422)
        q.approver_config = {"user_ids": [manager.id]}
        db_session.commit()
        op.invoke("quote-submit")
        assert client.get(op.url, headers=op.h["viewer"]).status_code == 404

        def act_as(role, quote=False):
            pending = client.get(PREFIX + "/inbox", headers=op.h[role])
            assert pending.status_code == 200 and pending.json()["total"] == 1
            record = op.read(role=role)
            data = record["data"]
            assert (
                set(data) == {"approval_brief"}
                and not record["events"]
                and not record["refs"]
            )
            summary = data["approval_brief"]
            assert Decimal(summary["total"]) == Decimal("6026.64")
            assert ("gross_margin" in summary) == quote
            assert ("contract" in summary) != quote
            assert "unit_cost" not in str(record) and "cost_total" not in str(record)
            assert (
                client.get(
                    op.url + "/exports/cost",
                    params={"revision": op.rev},
                    headers=op.h[role],
                ).status_code
                == 404
            )
            task = next(t for t in record["approval"]["steps"] if t["mine"])
            op.invoke(
                "decision",
                role=role,
                task_id=task["id"],
                decision="approve",
                comment="核对完成",
            )
            assert client.get(op.url, headers=op.h[role]).status_code == 404

        act_as("manager", True)
        op.invoke(
            "contract",
            name="分级审批合同",
            payment_terms="30/60/10",
            delivery_terms="60天",
            acceptance="验收记录",
        )
        op.invoke("contract-submit")
        for position in ("manager", "finance", "director"):
            assert op.read()["approval"]["status"] == "PENDING"
            act_as(position)
        assert op.read()["approval"]["status"] == "APPROVED"
        assert len(op.read()["approval"]["steps"]) == 3
    finally:
        for node in extra:
            node.is_active = False
        db_session.commit()


def test_technical_only_reviewer_cannot_read_unit_cost(client, db_session, flow_sample):
    _employee(db_session, client, flow_sample, "technical", ["presale:manage"])
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    decision = op.submit()
    visible = op.read(role="technical")
    assert visible["permissions"]["review"] and not visible["permissions"]["cost"]
    assert "estimate" not in visible["data"] and "plan" not in visible["data"]
    section = visible["data"]["technical"]
    assert "unit_cost" not in str(section) and "1200.00" not in str(section)
    assert (
        section["parts"][0]["name"] == "定位夹具"
        and Decimal(section["estimated_hours"]) == 8
    )
    response = client.get(
        op.url + "/exports/cost", params={"revision": op.rev}, headers=op.h["technical"]
    )
    assert response.status_code == 403
    doc = client.get(
        op.url + "/exports/proposal",
        params={"revision": op.rev},
        headers=op.h["technical"],
    )
    assert doc.status_code == 200
    from io import BytesIO
    from zipfile import ZipFile

    with ZipFile(BytesIO(doc.content)) as z:
        text = z.read("word/document.xml").decode()
        assert "定位夹具" in text and "1200.00" not in text and "4000.00" not in text
    op.invoke("engineering", role="technical", **decision)
    assert op.read(role="technical")["data"]["review"]["decision"] == "approve"
    op.invoke("quote")
    assert "estimate" not in op.read(role="technical")["data"]


def test_follow_up_reuses_only_current_files_without_copying_blobs(
    client, db_session, flow_sample
):
    from app.modules.presale.models.lifecycle import PresaleSource
    import json

    op = Operator(client, flow_sample)
    endpoint = op.url + "/intake"
    h = op.h["owner"]
    files = [("files", ("drawing.txt", b"CT: 45s", "text/plain"))]
    first = client.post(
        endpoint,
        headers=h,
        files=files,
        data={
            "revision": 0,
            "key": str(uuid4()),
            "kinds": '["drawing"]',
            "use_local_ai": "false",
        },
    )
    assert first.status_code == 200, first.text
    first_state = op.read()
    sid = first_state["data"]["sources"][0]["id"]

    def submit(rev, ids, expected=200):
        payload = {
            "inquiry": RAW,
            "revision": rev,
            "keep_source_ids": json.dumps(ids),
            "key": str(uuid4()),
            "use_local_ai": "false",
        }
        r = client.post(endpoint, headers=h, data=payload)
        assert r.status_code == expected, r.text[:150]
        return payload

    submit(1, [sid, sid], 422)
    submit(1, [sid + 100000], 422)
    data = submit(1, [sid])
    repeat = client.post(endpoint, headers=h, data=data)
    assert repeat.json()["replayed"] is True
    state = op.read()
    assert state["revision"] == 2 and state["data"]["sources"][-1]["id"] == sid
    cycle = next(f for f in state["data"]["analysis"]["fields"] if f["key"] == "cycle")
    assert cycle["state"] == "conflict"
    assert (
        db_session.query(PresaleSource)
        .filter_by(flow_id=state["id"], name="drawing.txt")
        .count()
        == 1
    )
    other = client.post(
        PREFIX + "/open",
        headers=h,
        json={"customer_name": "测试单位", "title": "另一张询盘"},
    )
    original = endpoint
    endpoint = PREFIX + "/" + str(other.json()["id"]) + "/intake"
    submit(0, [sid], 422)
    endpoint = original
    submit(2, [])
    assert len(op.read()["data"]["sources"]) == 1
    submit(3, [sid], 422)
    assert client.get(op.url + f"/sources/{sid}", headers=h).content == b"CT: 45s"
    assert op.read()["revision"] == 3
