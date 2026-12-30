"""历史项目→核价→销售报价，所有来源均为隔离库内的合成原单。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4
import pytest
from app.models.project import Project, ProjectCost, Customer
from app.models.project.document import ProjectDocument
from app.models.timesheet import Timesheet
from app.models.acceptance import AcceptanceOrder, AcceptanceIssue
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.models.material import BomHeader, BomItem
from app.models.standard_cost import StandardCost
from app.models.sales.leads import Opportunity
from app.models.sales.quotes import Quote, QuoteVersion, QuoteItem
from app.models.tenant import Tenant
from app.models.user import User
from app.modules.presale.models.core import PresaleSolution, PresaleSupportTicket
from app.modules.presale.models.presale_knowledge_case import PresaleKnowledgeCase
from app.modules.presale.models.presale_ai_quotation import (
    PresaleAIQuotation,
    QuotationVersion,
    QuotationType,
)
from app.modules.presale.services.ammo_library_service import AmmoLibraryService

BASE = "/api/v1/presale/project-library"
AI = "/api/v1/presale/ai"


@pytest.fixture
def archive_headers(archive):
    return archive["headers"]


@pytest.fixture
def archive(db_session):
    db = db_session
    admin = db.query(User).filter_by(username="admin").one()
    # 系统超管 tenant_id 必须为空；售前业务由公司租户账号操作。
    from app.core.security import create_access_token
    from app.models.user import UserRole
    from tests.conftest import _assign_role_to_user, _ensure_role

    company_tenant_id = admin.tenant_id
    if company_tenant_id is None:
        tenant = db.query(Tenant).order_by(Tenant.id.asc()).first()
        assert tenant is not None
        company_tenant_id = tenant.id

    from app.utils.init_approval_data import init_sales_approval_seeds

    init_sales_approval_seeds(db, tenant_id=company_tenant_id)

    user = db.query(User).filter_by(username="presale_company_owner").first()
    if user is None:
        user = User(
            username="presale_company_owner",
            password_hash=admin.password_hash,
            real_name="售前公司账号",
            is_active=True,
            is_superuser=False,
            is_tenant_admin=True,
            tenant_id=company_tenant_id,
        )
        db.add(user)
        db.flush()
    role = _ensure_role(db, "PRESALE_COMPANY_OWNER", "售前公司账号")
    role.data_scope = "ALL"
    role.tenant_id = company_tenant_id
    if not db.query(UserRole).filter_by(user_id=user.id, role_id=role.id).first():
        _assign_role_to_user(db, user, role)
    db.commit()
    db.refresh(user)
    headers = {
        "Authorization": "Bearer " + create_access_token(data={"sub": str(user.id)})
    }

    def save(model, **kw):
        obj = model(tenant_id=company_tenant_id, **kw)
        db.add(obj)
        db.flush()
        return obj

    suffix = uuid4().hex[:7]
    customer = save(Customer, customer_code="QC" + suffix, customer_name="模拟设备客户")
    opp = save(
        Opportunity,
        opp_code="OP" + suffix,
        customer_id=customer.id,
        opp_name="模拟工站",
        owner_id=user.id,
    )
    ticket = save(
        PresaleSupportTicket,
        ticket_no="PS" + suffix,
        title="工站扩容",
        ticket_type="QUOTATION",
        customer_id=customer.id,
        opportunity_id=opp.id,
        applicant_id=user.id,
        created_by=user.id,
    )
    p = save(
        Project,
        project_code="PJ" + suffix,
        project_name="FCT 双工位功能测试站",
        product_category="FCT",
        industry="汽车电子",
        stage="S9",
        status="ST30",
        customer_id=customer.id,
        opportunity_id=opp.id,
    )
    save(
        Project,
        project_code="OLD" + suffix,
        project_name="同商机另一机台",
        customer_id=customer.id,
        opportunity_id=opp.id,
    )
    save(
        PresaleKnowledgeCase,
        case_name="治具定位" + suffix,
        technical_highlights="双工位并测",
        source_project_id=p.id,
        lessons_learned="增加防呆互锁",
        is_public=True,
    )
    save(
        PresaleKnowledgeCase,
        case_name="不公开",
        source_project_id=p.id,
        is_public=False,
    )
    save(
        PresaleSolution,
        project_id=p.id,
        solution_no="SL" + suffix,
        author_id=user.id,
        name="并测方案",
        solution_overview="并行采集",
        review_status="APPROVED",
    )
    save(
        ProjectDocument,
        project_id=p.id,
        doc_name="夹具图",
        doc_type="DRAWING",
        file_name="fixture.pdf",
        file_path="/test/fixture.pdf",
    )
    save(
        ProjectCost,
        project_id=p.id,
        cost_basis="ACTUAL",
        cost_type="MATERIAL",
        amount=5000,
    )
    save(
        ProjectCost,
        project_id=p.id,
        cost_basis="PLAN",
        cost_type="MATERIAL",
        amount=10000,
    )
    for status, hours in [("APPROVED", 8), ("DRAFT", 4)]:
        save(
            Timesheet,
            project_id=p.id,
            user_id=user.id,
            work_date=date.today(),
            hours=hours,
            status=status,
        )
    order = save(
        AcceptanceOrder,
        project_id=p.id,
        order_no="AC" + suffix,
        acceptance_type="FINAL",
    )
    save(
        AcceptanceIssue,
        order_id=order.id,
        issue_no="IS" + suffix,
        issue_type="DEFECT",
        severity="MINOR",
        title="扫码失败",
        description="反光",
        solution="增加偏光片",
        status="CLOSED",
    )
    for v in [1, 2]:
        bom = save(
            BomHeader,
            bom_no="BOM" + suffix,
            bom_name="工装",
            project_id=p.id,
            status="RELEASED",
            is_latest=v == 2,
            version=str(v),
        )
        line = save(
            BomItem,
            bom_id=bom.id,
            item_no=1,
            material_code="FX" + suffix,
            material_name="定位夹具",
            unit="套",
            specification="双工位",
            quantity=v,
        )
    for status, price in [("CANCELLED", 1), ("RECEIVED", 1200)]:
        po = save(
            PurchaseOrder,
            project_id=p.id,
            order_no=status + suffix,
            supplier_id=1,
            currency="CNY",
            status=status,
            order_date=date.today(),
        )
        purchase = save(
            PurchaseOrderItem,
            order_id=po.id,
            item_no=1,
            material_code=line.material_code,
            material_name=line.material_name,
            quantity=2,
            received_qty=2,
            unit="套",
            specification="双工位",
            unit_price=price,
        )
    standard = save(
        StandardCost,
        cost_code="LAB" + suffix,
        cost_category="LABOR",
        cost_name="装配工时",
        unit="小时",
        currency="CNY",
        standard_cost=100,
        cost_source="HISTORICAL_AVG",
        effective_date=date.today(),
        is_active=True,
    )
    body = dict(
        ticket_id=ticket.id,
        margin_pct="20",
        tax_pct="13",
        items=[
            dict(
                name="定位夹具",
                unit="套",
                quantity=2,
                source="purchase",
                source_id=purchase.id,
                unit_cost=1200,
                bom_item_id=line.id,
            ),
            dict(
                name="装配工时",
                unit="小时",
                quantity=8,
                source="standard",
                source_id=standard.id,
                unit_cost=100,
                category="人工",
            ),
            dict(
                name="现场调试",
                unit="项",
                quantity=1,
                source="estimate",
                unit_cost=800,
                reason="按工艺评审确认的调试工作量测算",
                category="服务",
            ),
        ],
    )
    db.commit()
    return dict(
        p=p,
        ticket=ticket,
        line=line,
        purchase=purchase,
        standard=standard,
        body=body,
        user=user,
        headers=headers,
        opp=opp,
        customer=customer,
        suffix=suffix,
    )


def test_dossier(client, archive_headers, archive):
    h = archive_headers
    path = BASE + "/projects"
    res = client.get(
        path,
        headers=h,
        params=dict(keyword="治具定位" + archive["suffix"], completed=True),
    )
    assert res.status_code == 200, res.text
    assert res.json()["total"] == 1
    pid = archive["p"].id
    assert res.json()["items"][0]["id"] == pid
    doc = client.get(f"{path}/{pid}", headers=h).json()
    assert len(doc["cases"]) == len(doc["solutions"]) == len(doc["bom"]) == 1
    assert doc["documents"][0]["name"] == "夹具图"
    assert doc["issues"][0]["solution"] == "增加偏光片"
    assert Decimal(doc["hours"]) == 8 and Decimal(doc["actual_cost"]) == 5000
    assert doc["bom"][0]["version"] == "2"
    assert doc["bom"][0]["purchase"]["id"] == archive["purchase"].id
    assert len(doc["purchases"]) == 1
    assert (
        client.get(
            BASE + "/prices",
            params={"source": "standard", "keyword": archive["standard"].cost_code},
            headers=h,
        ).json()["total"]
        == 1
    )


def test_cost_to_sales(client, archive_headers, db_session, archive):
    h = archive_headers
    body = archive["body"]
    preview = client.post(BASE + "/preview", json=body, headers=h)
    assert preview.status_code == 200, preview.text
    calc = preview.json()
    assert [
        calc[k] for k in ["cost_total", "subtotal", "tax", "total", "gross_margin"]
    ] == ["4000.00", "5000.00", "650.00", "5650.00", "20.00"]
    data = dict(**body, request_id=str(uuid4()), confirmed=True)
    save = client.post(BASE + "/drafts", json=data, headers=h)
    assert save.status_code == 201, save.text
    qid = save.json()["id"]
    assert client.post(BASE + "/drafts", json=data, headers=h).json()["id"] == qid
    assert (
        client.post(
            BASE + "/drafts", json=dict(data, margin_pct=30), headers=h
        ).status_code
        == 409
    )
    assert db_session.query(QuotationVersion).filter_by(quotation_id=qid).count() == 1
    assert (
        client.get(
            BASE + "/drafts", params={"ticket_id": body["ticket_id"]}, headers=h
        ).json()["items"][0]["cost_total"]
        == "4000.00"
    )
    path = f"{AI}/quotation/{qid}"
    assert client.put(path, json={"discount_rate": 1}, headers=h).status_code == 422
    assert (
        client.post(
            path + "/promote-to-sales-quote", json={"opportunity_id": 999999}, headers=h
        ).status_code
        == 400
    )
    promote = client.post(path + "/promote-to-sales-quote", json={}, headers=h)
    assert promote.status_code == 200, promote.text
    assert (
        client.post(path + "/promote-to-sales-quote", json={}, headers=h).json()
        == promote.json()
    )
    quote = db_session.get(Quote, promote.json()["quote_id"])
    v = db_session.get(QuoteVersion, quote.current_version_id)
    assert (
        v.cost_total == 4000 and v.gross_margin == 20 and v.amount_without_tax == 5000
    )
    assert v.total_price == 5650 and v.tax_rate == 13 and quote.status == "DRAFT"
    rows = db_session.query(QuoteItem).filter_by(quote_version_id=v.id).all()
    assert {r.cost_source for r in rows} == {"MANUAL", "HISTORY", "TEMPLATE"}
    assert sum(r.cost * r.qty for r in rows) == 4000
    assert (
        db_session.query(Quote).filter_by(opportunity_id=archive["opp"].id).count() == 1
    )
    assert (
        AmmoLibraryService(db_session).quote_range()["sample_count"]
        == db_session.query(QuoteVersion)
        .filter(QuoteVersion.total_price > 0)
        .join(Quote, Quote.id == QuoteVersion.quote_id)
        .join(Opportunity, Opportunity.id == Quote.opportunity_id)
        .join(Customer, Customer.id == Opportunity.customer_id)
        .count()
    )


def test_missing_stale_cross_scope(client, archive_headers, db_session, archive):
    h = archive_headers
    body = archive["body"]

    def bad(**value):
        r = client.post(
            BASE + "/preview",
            json=dict(body, items=[dict(body["items"][0], **value)]),
            headers=h,
        )
        assert r.status_code == 422, r.text

    bad(unit_cost=0)
    bad(unit_cost=100)
    bad(unit="小时")
    bad(source="estimate", source_id=None, reason="")
    bad(source_id=9999999)
    assert client.post(BASE + "/drafts", json=body, headers=h).status_code == 422
    draft = client.post(
        BASE + "/drafts",
        json=dict(body, request_id=str(uuid4()), confirmed=True),
        headers=h,
    ).json()
    archive["standard"].expiry_date = date.today() - timedelta(days=1)
    db_session.commit()
    assert client.post(BASE + "/preview", json=body, headers=h).status_code == 422
    assert (
        client.post(
            f"{AI}/quotation/{draft['id']}/promote-to-sales-quote", json={}, headers=h
        ).status_code
        == 400
    )
    other = Tenant(
        tenant_code="X" + archive["suffix"],
        tenant_name="跨租户隔离",
        status="ACTIVE",
    )
    db_session.add(other)
    db_session.flush()
    archive["p"].tenant_id = other.id
    db_session.commit()
    assert (
        client.get(BASE + f"/projects/{archive['p'].id}", headers=h).status_code == 404
    )
    assert client.post(BASE + "/preview", json=body, headers=h).status_code == 404


def test_legacy_cannot_promote_or_export(
    client, archive_headers, db_session, archive
):
    old = PresaleAIQuotation(
        quotation_number="DEMO" + archive["suffix"],
        quotation_type=QuotationType.STANDARD,
        created_by=archive["user"].id,
        tenant_id=archive["user"].tenant_id,
        presale_ticket_id=archive["ticket"].id,
        items=[{"name": "假设价格"}],
        subtotal=100,
        total=100,
    )
    db_session.add(old)
    db_session.commit()
    for route, code in [
        (f"/quotation/{old.id}/promote-to-sales-quote", 400),
        (f"/export-quotation-pdf/{old.id}", 409),
    ]:
        assert (
            client.post(AI + route, json={}, headers=archive_headers).status_code
            == code
        )
    assert (
        client.put(
            f"{AI}/quotation/{old.id}",
            headers=archive_headers,
            json={"status": "approved"},
        ).status_code
        == 422
    )


def test_access_policy(client, auth_headers, archive):
    assert client.get(BASE + "/projects", headers=auth_headers).status_code == 403
    assert (
        client.post(
            BASE + "/preview", headers=auth_headers, json=archive["body"]
        ).status_code
        == 403
    )


def test_explicit_case_binding(client, archive_headers, db_session, archive):
    h = archive_headers
    case = PresaleKnowledgeCase(
        case_name="未关联" + archive["suffix"],
        is_public=True,
        tenant_id=archive["user"].tenant_id,
    )
    db_session.add(case)
    db_session.commit()
    pid = archive["p"].id
    target = f"{BASE}/projects/{pid}/cases/{case.id}"
    assert (
        client.get(
            BASE + "/unlinked-cases", params={"keyword": case.case_name}, headers=h
        ).json()["total"]
        == 1
    )
    assert client.post(target, headers=h).json()["linked"] is True
    assert client.post(target, headers=h).json()["linked"] is False
    other = (
        db_session.query(Project)
        .filter(Project.opportunity_id == archive["opp"].id, Project.id != pid)
        .one()
    )
    assert (
        client.post(
            f"{BASE}/projects/{other.id}/cases/{case.id}", headers=h
        ).status_code
        == 409
    )
    db_session.refresh(case)
    assert case.source_project_id == pid
    assert (
        client.get(
            BASE + "/unlinked-cases", params={"keyword": case.case_name}, headers=h
        ).json()["total"]
        == 0
    )
    assert len(client.get(f"{BASE}/projects/{pid}", headers=h).json()["cases"]) == 2


def test_legacy_project_and_unassigned_prices(
    client, archive_headers, db_session, archive
):
    from sqlalchemy import update

    p = archive["p"]
    db_session.execute(update(Project).where(Project.id == p.id).values(is_active=None))
    db_session.execute(
        update(StandardCost)
        .where(StandardCost.id == archive["standard"].id)
        .values(tenant_id=None)
    )
    db_session.commit()
    doc = client.get(f"{BASE}/projects/{p.id}", headers=archive_headers)
    assert doc.status_code == 200 and doc.json()["project"]["legacy"]
    assert (
        client.post(
            f"{BASE}/preview", headers=archive_headers, json=archive["body"]
        ).status_code
        == 422
    )
    p.is_active = False
    db_session.commit()
    assert (
        client.get(f"{BASE}/projects/{p.id}", headers=archive_headers).status_code
        == 404
    )


def test_ai_job_returns_unverified_suggestion(
    client, archive_headers, db_session, archive, monkeypatch
):
    from app.services.ai_job_service import _handle_three_tier_quotation
    from app.modules.presale.services.presale_ai_quotation_service import (
        AIQuotationGeneratorService,
    )
    from app.schemas.presale_ai_quotation import QuotationItem

    monkeypatch.setattr(
        AIQuotationGeneratorService,
        "_generate_items_with_ai",
        lambda *a, **kw: [
            QuotationItem(
                name="模拟清单", quantity=1, unit="套", unit_price=500, total_price=500
            )
        ],
    )
    monkeypatch.setattr(
        AIQuotationGeneratorService, "_generate_payment_terms", lambda *a, **kw: "未定"
    )
    result = _handle_three_tier_quotation(
        db_session,
        {
            "presale_ticket_id": archive["ticket"].id,
            "base_requirements": "测试工站，待核对工时",
        },
        archive["user"].id,
    )
    for tier in ("basic", "standard", "premium"):
        url = f"{AI}/quotation/{result[tier]['id']}"
        resp = client.get(url, headers=archive_headers)
        assert resp.status_code == 200 and resp.json()["items"][0]["name"] == "模拟清单"
        assert (
            client.post(
                url + "/promote-to-sales-quote", json={}, headers=archive_headers
            ).status_code
            == 400
        )


def test_changed_purchase_and_unavailable_bom(
    client, archive_headers, db_session, archive
):
    from app.models.material import BomHeader

    h = archive_headers
    body = archive["body"]
    assert client.post(BASE + "/preview", json=body, headers=h).status_code == 200
    archive["purchase"].unit_price = 1300
    db_session.commit()
    assert client.post(BASE + "/preview", json=body, headers=h).status_code == 422
    archive["purchase"].unit_price = 1200
    header = db_session.get(BomHeader, archive["line"].bom_id)
    header.is_latest = False
    db_session.commit()
    assert client.post(BASE + "/preview", json=body, headers=h).status_code == 422
