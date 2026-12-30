"""售前交付评审回归。数据为隔离测试记录，不修改实际租户与审批权限。"""

from datetime import datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.acceptance import AcceptanceOrder
from app.models.approval import (
    ApprovalTemplate,
    ApprovalFlowDefinition,
    ApprovalNodeDefinition,
    ApprovalRoutingRule,
    ApprovalInstance,
)
from app.models.material import BomHeader, BomItem
from app.models.sales.quotes import QuoteItem
from app.models.tenant import Tenant
from app.models.timesheet import Timesheet
from app.models.user import User
from app.modules.presale.models.core import PresaleSupportTicket, PresaleSolutionCost
from app.modules.presale.models.lifecycle import PresaleFlow
from app.modules.presale.models.presale_ai_quotation import PresaleAIQuotation
from app.modules.presale.services import costed_quote
from app.modules.presale.services.lifecycle.access import entry_permissions
from app.utils.init_approval_data import init_sales_approval_seeds
from tests.integration.test_presale_lifecycle import Operator, PREFIX, _employee
from tests.integration.test_presale_lifecycle import archive, flow_sample  # noqa: F401

pytestmark = pytest.mark.timeout(600)

SELLER = [
    "quote:create",
    "quote:read",
    "opportunity:read",
    "opportunity:update",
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
]


def test_startup_definitions_without_fixture_overrides_and_four_digit_quantity(
    client, db_session, archive
):
    """既不调用 insert_approval，也不写模板、节点及审批人。实际走报价、合同和交接。"""
    db = db_session
    seller_data = dict(
        archive=archive,
        headers={"approver": archive["headers"]},
        people={},
        url=PREFIX + "/" + str(archive["ticket"].id),
    )
    seller = _employee(db, client, seller_data, "boot_seller", SELLER)
    _employee(db, client, seller_data, "engineer", ["presale:manage"])
    seller_data["headers"]["owner"] = seller_data["headers"]["boot_seller"]
    archive["model"] = "电源控制板 NEWBOOT" + str(archive["p"].id)
    archive["p"].requirements = archive["model"]
    archive["p"].created_by = seller.id
    archive["opp"].owner_id = seller.id
    archive["ticket"].applicant_id = archive["ticket"].created_by = seller.id
    archive["ticket"].assignee_id = seller_data["people"]["engineer"].id
    archive["line"].quantity = Decimal("1.2345")
    db.query(AcceptanceOrder).filter_by(project_id=archive["p"].id).update(
        {
            "status": "COMPLETED",
            "overall_result": "PASSED",
            "actual_end_date": datetime.now(),
        }
    )
    db.query(Timesheet).filter_by(project_id=archive["p"].id, status="APPROVED").update(
        {"task_name": "装配调试"}
    )
    db.commit()
    for code in ("SALES_QUOTE_APPROVAL", "SALES_CONTRACT_APPROVAL"):
        head = db.query(ApprovalTemplate).filter_by(template_code=code).one()
        flow = (
            db.query(ApprovalFlowDefinition)
            .filter_by(template_id=head.id, tenant_id=seller.tenant_id, is_default=True)
            .one()
        )
        assert all(node.tenant_id == seller.tenant_id for node in flow.nodes)
        config = flow.nodes[0].approver_config or {}
        # 启动种子时公司管理员尚未落库，现行配置回落到租户管理角色。
        assert config.get("user_ids") == [archive["user"].id] or config.get(
            "role_codes"
        ) == ["TENANT_ADMIN", "ADMIN"]
    op = Operator(client, seller_data)
    assert entry_permissions(db, seller)["plan"]
    op.intake()
    plan = op.plan()
    assert plan["materials"][0]["quantity"] == "1.2345"
    op.cost_data["items"][0]["quantity"] = plan["materials"][0]["quantity"]
    op.invoke("cost", **op.cost_data)
    assert Decimal(op.read()["data"]["estimate"]["pricing"]["cost_total"]) == Decimal(
        "3081.40"
    )
    op.invoke("review-submit")
    op.invoke(
        "engineering",
        role="engineer",
        decision="approve",
        comment="核对四位小数",
        verified=True,
        dispositions=["已逐项评估" for _ in plan["risks"]],
    )
    op.invoke("quote")
    result = op.commercial()
    assert result["status"] == "HANDED_OVER"
    refs = result["refs"]
    db.expire_all()
    assert db.query(PresaleSolutionCost).filter_by(
        solution_id=refs["solution_id"], sort_order=1
    ).one().quantity == Decimal("1.2345")
    assert db.query(QuoteItem).filter_by(
        quote_version_id=refs["quote_version_id"], item_name="定位夹具"
    ).one().qty == Decimal("1.2345")
    bom = db.query(BomHeader).filter_by(project_id=refs["project_id"]).one()
    assert db.query(BomItem).filter_by(bom_id=bom.id).one().quantity == Decimal(
        "1.2345"
    )
    for key in ("quote_approval_id", "contract_approval_id"):
        instance = db.get(ApprovalInstance, refs[key])
        assert instance.status == "APPROVED" and instance.tenant_id == seller.tenant_id


def test_seed_scopes_and_preserves_two_tenants(db_session, archive):
    from app.services.approval_engine.router import ApprovalRouterService

    db = db_session
    other = Tenant(tenant_code=uuid4().hex, tenant_name="第二家公司")
    db.add(other)
    db.flush()
    admin = User(
        username="mgr" + archive["suffix"],
        tenant_id=other.id,
        is_tenant_admin=True,
        is_active=True,
        password_hash="invalid",
    )
    db.add(admin)
    db.flush()
    result = init_sales_approval_seeds(db, tenant_id=other.id)
    assert (
        result["flows"] == 4 and result["nodes"] == 11 and result["routing_rules"] == 3
    )
    quote = (
        db.query(ApprovalTemplate).filter_by(template_code="SALES_QUOTE_APPROVAL").one()
    )
    router = ApprovalRouterService(db)
    router.sales_tenant_id = other.id
    for gross in (5000, 500001):
        flow = router.select_flow(
            quote.id, {"form_data": {"total_price": gross, "gross_margin": 25}}
        )
        assert flow.tenant_id == other.id and all(
            n.tenant_id == other.id and n.approver_config["user_ids"] == [admin.id]
            for n in flow.nodes
        )
        assert len(flow.nodes) == (7 if gross > 500000 else 1)
        assert all(
            r.tenant_id == other.id
            for r in db.query(ApprovalRoutingRule).filter_by(flow_id=flow.id)
        )
    flow.nodes[0].is_active = False
    db.flush()
    assert init_sales_approval_seeds(db, tenant_id=other.id)["flows"] == 0
    assert not flow.nodes[0].is_active
    company_tenant_id = archive["p"].tenant_id
    router.sales_tenant_id = company_tenant_id
    assert (
        router.select_flow(
            quote.id, {"form_data": {"total_price": 500001, "gross_margin": 25}}
        ).tenant_id
        == company_tenant_id
    )
    db.rollback()


def test_duplicate_number_keeps_outer_revision_and_work(
    client, flow_sample, db_session
):
    op = Operator(client, flow_sample)
    op.intake()
    db = db_session
    req = costed_quote.SaveRequest(**op.a["body"], request_id=uuid4(), confirmed=True)
    saved = costed_quote.save_draft(db, op.a["user"], req)
    db.commit()
    # 唯一编号被其他人占用。重放检查按创建人过滤，下一次 INSERT 真实触发唯一键冲突。
    db.get(PresaleAIQuotation, saved["id"]).created_by = flow_sample["people"][
        "engineer"
    ].id
    db.commit()
    tid = op.a["ticket"].id
    uid = op.a["user"].id
    with Session(
        bind=db.connection(),
        join_transaction_mode="rollback_only",
        expire_on_commit=False,
    ) as inner:
        flow = inner.query(PresaleFlow).filter_by(ticket_id=tid).one()
        flow.revision += 1
        before = flow.revision
        inner.get(PresaleSupportTicket, tid).title = "主事务保留"
        inner.flush()
        with pytest.raises(HTTPException) as exc:
            costed_quote.save_draft(inner, inner.get(User, uid), req)
        assert exc.value.status_code == 409
        inner.expire_all()
        assert flow.revision == before
        assert inner.get(PresaleSupportTicket, tid).title == "主事务保留"
        assert (
            inner.query(PresaleAIQuotation)
            .filter_by(quotation_number=saved["number"])
            .count()
            == 1
        )
    db.rollback()
    db.expire_all()
    assert db.query(PresaleFlow).filter_by(ticket_id=tid).one().revision == op.rev


def test_ai_draft_creator_cannot_approve_or_reject_own(client, flow_sample, db_session):
    op = Operator(client, flow_sample)
    req = costed_quote.SaveRequest(**op.a["body"], request_id=uuid4(), confirmed=True)
    draft = costed_quote.save_draft(db_session, op.a["user"], req)
    db_session.commit()
    for status in ("approved", "rejected"):
        res = client.post(
            f"/api/v1/presale/ai/approve-quotation/{draft['id']}",
            json={"status": status},
            headers=op.h["owner"],
        )
        assert res.status_code == 403, res.text[:150]
    db_session.expire_all()
    assert db_session.get(PresaleAIQuotation, draft["id"]).status.value == "draft"


def test_legacy_quote_contract_actions_cannot_change_bound_approval(
    client, db_session, flow_sample
):
    from app.models.approval import ApprovalTask
    from app.services.approval_engine import ApprovalEngineService

    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    op.invoke("quote-submit")

    def reject_legacy(kind):
        state = op.read()
        ref = state["refs"][kind + "_id"]
        record = state["approval"]
        task_id = record["steps"][-1]["id"]
        legacy = "/api/v1/sales/" + kind + "s/approval/"
        for path, payload, role in (
            ("action", {"task_id": task_id, "action": "approve"}, "approver"),
            (
                "batch-action",
                {"task_ids": [task_id + 99000, task_id], "action": "reject"},
                "approver",
            ),
            ("withdraw", {kind + "_id": ref, "reason": "旧页面误操作"}, "owner"),
        ):
            res = client.post(legacy + path, json=payload, headers=op.h[role])
            assert res.status_code == 409, (path, res.text[:250])
        res = client.post(
            "/api/v1/approvals/tasks/batch-approve",
            json={"task_ids": [task_id]},
            headers=op.h["owner"],
        )
        assert res.status_code == 409, res.text[:210]
        with pytest.raises(ValueError, match="原工单"):
            ApprovalEngineService(db_session).approve(
                task_id, flow_sample["people"]["approver"].id, "旧审批"
            )
        with pytest.raises(ValueError, match="原工单"):
            ApprovalEngineService(db_session).withdraw(
                record["id"], op.a["user"].id, "旧撤回"
            )
        db_session.expire_all()
        assert db_session.get(ApprovalTask, task_id).status == "PENDING"
        assert db_session.get(ApprovalInstance, record["id"]).status == "PENDING"
        assert op.read()["revision"] == op.rev

    reject_legacy("quote")
    op.invoke("withdraw", role="engineer", comment="非本人", status=403)
    op.invoke("withdraw", comment="报价范围变化")
    assert op.read()["approval"]["status"] == "CANCELLED"
    op.invoke("reopen", comment="重新核价")
    op.price()
    op.invoke("quote-submit")
    op.approve()
    op.invoke(
        "contract",
        name="测试合同",
        payment_terms="30/60/10",
        delivery_terms="交付60天",
        acceptance="连续运行8小时",
    )
    op.invoke("contract-submit")
    reject_legacy("contract")
    op.invoke("withdraw", comment="付款条款变化")
    assert op.read()["approval"]["status"] == "CANCELLED"
    op.invoke("reopen", comment="修改合同")
    assert op.read()["status"] == "CONTRACT"


def test_recheck_node_tenant_and_approved_version(client, db_session, flow_sample):
    from app.models.sales.quotes import QuoteVersion

    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    op.invoke("quote-submit")
    state = op.read()
    action = dict(
        role="approver",
        decision="approve",
        task_id=state["approval"]["steps"][0]["id"],
        comment="审批版本校验",
    )
    node = op.sample["nodes"]["QUOTE"]
    old_tid = node.tenant_id
    try:
        node.tenant_id = None
        db_session.commit()
        op.invoke("decision", status=422, **action)
    finally:
        node.tenant_id = old_tid
        db_session.commit()
    ver = db_session.get(QuoteVersion, state["refs"]["quote_version_id"])
    ver.cost_total += Decimal("1")
    db_session.commit()
    op.invoke("decision", status=422, **action)
    assert op.read()["approval"]["status"] == "PENDING"
    ver.cost_total -= Decimal("1")
    db_session.commit()
    op.invoke("decision", **action)
    assert op.read()["approval"]["status"] == "APPROVED"


def test_workspaces_match_minimum_authorizations(client, db_session, flow_sample):
    lib = "/api/v1/presale/project-library"
    cases = [
        (
            "pmotrial",
            ["cost:read", "project:read", "timesheet:read", "project:create"],
            {
                "tickets": True,
                "price": False,
                "cost": True,
                "archive": False,
                "intake": False,
                "library": True,
            },
        ),
        (
            "rep",
            ["quote:create", "opportunity:read"],
            {
                "intake": True,
                "opportunities": True,
                "plan": False,
                "cost": False,
                "review": False,
                "library": False,
            },
        ),
        (
            "technicaluser",
            ["presales:task:read", "presale:manage"],
            {"tickets": True, "review": True, "price": False, "inbox": False},
        ),
        (
            "observer",
            ["presales:task:read"],
            {"tickets": True, "intake": False, "review": False, "inbox": False},
        ),
        (
            "financeonly",
            ["contract:read", "approval:approve", "approval:read"],
            {"tickets": False, "inbox": True, "approve_contract": True, "cost": False},
        ),
        (
            "unassigned",
            [],
            {"tickets": False, "inbox": False, "cost": False, "library": False},
        ),
    ]
    for key, codes, expected in cases:
        person = _employee(db_session, client, flow_sample, key, codes)
        h = flow_sample["headers"][key]
        rights = entry_permissions(db_session, person)
        for name, flag in expected.items():
            assert rights[name] is flag, (name, key)
        info = client.get(lib + "/capabilities", headers=h)
        assert info.status_code == 200 and info.json()["cost"] is rights["cost"]
        assert client.get(PREFIX + "/tickets", headers=h).status_code == (
            200 if rights["tickets"] else 403
        )
        assert client.get(PREFIX + "/inbox", headers=h).status_code == (
            200 if rights["inbox"] else 403
        )
        assert client.get(lib + "/prices?source=standard", headers=h).status_code == (
            200 if rights["cost"] else 403
        )
        assert client.get(lib + "/projects", headers=h).status_code == (
            200 if rights["archive"] else 403
        )
        assert client.get(lib + "/tickets", headers=h).status_code == (
            200 if rights["price"] else 403
        )


def test_feedback_and_handover_require_distinct_access(client, db_session, flow_sample):
    op = Operator(client, flow_sample)
    op.intake()
    op.plan()
    op.price()
    state = op.commercial()
    assert state["permissions"]["pack"] and state["permissions"]["feedback"]
    limited = op.read(role="engineer")
    assert not limited["permissions"]["feedback"]
    assert not limited["permissions"]["pack"]
    assert client.get(op.url + "/feedback", headers=op.h["engineer"]).status_code == 403
    assert client.get(op.url + "/handover", headers=op.h["engineer"]).status_code == 403
    from app.models.project import Project

    participant = _employee(
        db_session, client, flow_sample, "projectmember", ["cost:read", "project:read"]
    )
    project = db_session.get(Project, state["refs"]["project_id"])
    project.pm_id = participant.id
    op.a["ticket"].pm_user_id = participant.id
    db_session.commit()
    p = op.read(role="projectmember")["permissions"]
    assert (
        p["project_visible"] and p["pack"] and not p["feedback"] and not p["knowledge"]
    )
    assert op.read("/handover", role="projectmember")["project_id"] == project.id
    assert (
        client.get(op.url + "/feedback", headers=op.h["projectmember"]).status_code
        == 403
    )


def test_no_acceptance_permission_means_no_matches_or_direct_plan(
    client, db_session, flow_sample
):
    seller = _employee(
        db_session,
        client,
        flow_sample,
        "partial",
        [p for p in SELLER if p != "acceptance:read"],
    )
    a = flow_sample["archive"]
    a["opp"].owner_id = seller.id
    a["ticket"].applicant_id = a["ticket"].created_by = seller.id
    a["p"].created_by = seller.id
    db_session.commit()
    flow_sample["headers"]["owner"] = flow_sample["headers"]["partial"]
    op = Operator(client, flow_sample)
    assert not entry_permissions(db_session, seller)["plan"]
    op.intake()
    caps = op.read()["permissions"]
    assert not caps["matches"] and not caps["plan"]
    assert client.get(op.url + "/matches", headers=op.h["owner"]).status_code == 403
    op.invoke("plan", status=403)
    op.invoke("plan", status=403, project_id=a["p"].id, module_ids=[a["line"].bom_id])
    assert op.read()["status"] == "CONFIRMED"


def test_disabled_modules_cannot_be_read_or_referenced(
    client, db_session, flow_sample, monkeypatch
):
    from app.services.tenant_module_service import TenantModuleService

    blocked = set()
    original = TenantModuleService.is_module_enabled
    monkeypatch.setattr(
        TenantModuleService,
        "is_module_enabled",
        lambda svc, tid, key: key not in blocked and original(svc, tid, key),
    )
    a = flow_sample["archive"]
    seller = _employee(db_session, client, flow_sample, "scoped", SELLER)
    a["opp"].owner_id = seller.id
    a["ticket"].applicant_id = a["ticket"].created_by = seller.id
    a["p"].created_by = seller.id
    db_session.commit()
    flow_sample["headers"]["owner"] = flow_sample["headers"]["scoped"]
    op = Operator(client, flow_sample)
    op.intake()
    lib = "/api/v1/presale/project-library"

    def get(path):
        return client.get(lib + path, headers=op.h["owner"])

    blocked.add("acceptance")
    assert not op.read()["permissions"]["matches"]
    op.invoke("plan", status=403)
    assert get("/projects/" + str(a["p"].id)).json()["issues"] is None
    blocked.clear()
    blocked.add("procurement")
    assert not op.read()["permissions"]["purchase"]
    assert get("/prices?source=purchase").status_code == 403
    assert get("/projects/" + str(a["p"].id)).json()["bom"][0]["purchase"] is None
    blocked.clear()
    blocked.add("bom-material")
    assert get("/projects/" + str(a["p"].id)).json()["bom"] == []
    assert (
        client.post(lib + "/preview", headers=op.h["owner"], json=a["body"]).status_code
        == 403
    )
    blocked.clear()
    op.plan()
    blocked.add("cost-finance")
    details = op.read()
    assert not details["permissions"]["price"] and "plan" not in details["data"]
    assert (
        get("/prices?source=standard").status_code == 403
        and get("/tickets").status_code == 403
    )
    op.invoke("cost", status=403, **op.cost_data)
    blocked.clear()
    op.price()
    state = op.commercial()
    blocked.add("performance-hr")
    assert not op.read()["permissions"]["feedback"] and op.read()["permissions"]["pack"]
    assert client.get(op.url + "/feedback", headers=op.h["owner"]).status_code == 403
    blocked.clear()
    blocked.add("project")
    assert not op.read()["permissions"]["pack"]
    assert "handover" not in op.read()["data"]
    assert client.get(op.url + "/handover", headers=op.h["owner"]).status_code == 403
    assert (
        client.get(
            op.url + "/exports/cost",
            params={"revision": state["revision"]},
            headers=op.h["owner"],
        ).status_code
        == 403
    )


def test_private_case_requires_source_scope_and_tenant(client, db_session, flow_sample):
    from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase

    op = Operator(client, flow_sample)
    private = PresaleKnowledgeCase(
        tenant_id=op.a["user"].tenant_id, case_name="无归属私有样例", is_public=False
    )
    db_session.add(private)
    db_session.commit()
    read = f"/api/v1/presale/ai/case/{private.id}"
    update = f"/api/v1/presale/ai/knowledge-base/case/{private.id}"
    assert client.get(read, headers=op.h["owner"]).status_code == 404
    assert (
        client.put(update, headers=op.h["owner"], json={"is_public": True}).status_code
        == 404
    )
    limited = _employee(
        db_session,
        client,
        flow_sample,
        "knowledgeonly",
        ["knowledge:read", "knowledge:write"],
    )
    private.source_project_id = op.a["p"].id
    op.a["p"].created_by = limited.id
    db_session.commit()
    assert client.get(read, headers=op.h["knowledgeonly"]).status_code == 404
    assert (
        client.put(
            update, headers=op.h["knowledgeonly"], json={"case_name": "不应写入"}
        ).status_code
        == 404
    )
    assert client.get(read, headers=op.h["owner"]).status_code == 200
    assert (
        client.put(update, headers=op.h["owner"], json={"is_public": True}).status_code
        == 409
    )
    other_tenant = Tenant(tenant_code=uuid4().hex, tenant_name="外租户隔离")
    db_session.add(other_tenant)
    db_session.flush()
    private.tenant_id = other_tenant.id
    db_session.commit()
    assert client.get(read, headers=op.h["owner"]).status_code == 404


def test_production_validation_reports_field_not_sensitive_payload(
    client, archive, monkeypatch
):
    from app.core.config import settings

    monkeypatch.setattr(settings, "DEBUG", False)
    headers = {**archive["headers"], "Origin": settings.CORS_ORIGINS[0]}
    root = "/api/v1/presale/project-library"
    bad_keyword = client.get(
        root + "/projects", headers=headers, params={"keyword": "A" * 121}
    )
    assert (
        bad_keyword.status_code == 422
        and "检索词" in bad_keyword.json()["message"]
        and "120" in bad_keyword.json()["message"]
    )
    assert "AAAA" not in bad_keyword.text
    bad_uuid = client.post(
        root + "/drafts",
        headers=headers,
        json={
            **archive["body"],
            "request_id": "test-customer-private",
            "confirmed": True,
        },
    )
    assert (
        bad_uuid.status_code == 422
        and "UUID" in bad_uuid.json()["message"]
        and "test-customer-private" not in bad_uuid.text
    )
    bad_qty = client.post(
        root + "/preview",
        headers=headers,
        json={
            **archive["body"],
            "items": [{**archive["body"]["items"][0], "quantity": "1.23456"}],
        },
    )
    assert (
        bad_qty.status_code == 422
        and "第 1 行的数量" in bad_qty.json()["message"]
        and "4 位小数" in bad_qty.json()["message"]
    )


def test_first_insert_can_be_rolled_back_with_snapshot(db_session, archive):
    """未发生其他 DML 时，SQLite 释放保存点也不能替外层提交。"""
    from app.modules.presale.models.presale_ai_quotation import QuotationVersion

    session = db_session
    request = costed_quote.SaveRequest(
        **archive["body"], request_id=uuid4(), confirmed=True
    )
    session.commit()
    saved = costed_quote.save_draft(session, archive["user"], request)
    assert session.get(PresaleAIQuotation, saved["id"])
    assert (
        session.query(QuotationVersion).filter_by(quotation_id=saved["id"]).count() == 1
    )
    session.rollback()
    assert (
        session.query(PresaleAIQuotation)
        .filter_by(quotation_number=saved["number"])
        .count()
        == 0
    )
    assert (
        not session.query(QuotationVersion).filter_by(quotation_id=saved["id"]).first()
    )
