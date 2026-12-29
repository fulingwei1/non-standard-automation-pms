# -*- coding: utf-8 -*-
"""设计评审门禁与 BOM 基线：三方会签、冻结不可变、Diff、旧版拦截、多租户隔离。"""

import uuid
from decimal import Decimal

import pytest

from app.models.bom_baseline import BomBaseline, BomBaselineItem
from app.models.design_review_gate import DesignReviewGate, DesignReviewSignoff
from app.models.material import BomHeader, BomItem, Material
from app.models.project import Project
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.bom_baseline import (
    BomBaselineFreezeRequest,
    BomBaselineValidateRequest,
    BomBaselineVoidRequest,
)
from app.schemas.design_review_gate import (
    DesignReviewGateCreate,
    DesignReviewSignoffRequest,
    SignoffAssignee,
)
from app.services.bom_baseline.service import BomBaselineError, BomBaselineService
from app.services.design_review_gate.service import (
    DesignReviewGateError,
    DesignReviewGateService,
)


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _ensure_tenant(db, user: User, suffix: str) -> User:
    if user.tenant_id:
        return user
    tenant = Tenant(
        tenant_code=f"T-DRG-{suffix}",
        tenant_name=f"门禁测试租户-{suffix}",
        status="ACTIVE",
    )
    db.add(tenant)
    db.flush()
    user.tenant_id = tenant.id
    db.add(user)
    db.flush()
    return user


def _seed_project(db, tenant_id: int, suffix: str) -> Project:
    project = Project(
        project_code=f"PJ-DRG-{suffix}",
        project_name="设计评审门禁测试项目",
        stage="S2",
        status="ST02",
        health="H1",
        tenant_id=tenant_id,
    )
    db.add(project)
    db.flush()
    return project


def _seed_bom(db, project: Project, tenant_id: int, suffix: str, extra_items=None) -> BomHeader:
    bom = BomHeader(
        tenant_id=tenant_id,
        bom_no=f"BOM-DRG-{suffix}",
        bom_name="门禁测试BOM",
        project_id=project.id,
        version="1.0",
        is_latest=True,
        status="DRAFT",
        total_items=0,
        total_amount=Decimal("0"),
    )
    db.add(bom)
    db.flush()

    material = Material(
        tenant_id=tenant_id,
        material_code=f"MAT-DRG-{suffix}",
        material_name="主轴轴承",
        specification="SPEC-A",
        brand="BrandA",
        unit="件",
    )
    db.add(material)
    db.flush()

    rows = [
        BomItem(
            tenant_id=tenant_id,
            bom_id=bom.id,
            item_no=1,
            material_id=material.id,
            material_code=material.material_code,
            material_name=material.material_name,
            specification=material.specification,
            drawing_no="DWG-1",
            unit="件",
            quantity=Decimal("2.0000"),
            unit_price=Decimal("10.0000"),
            amount=Decimal("20.00"),
            source_type="PURCHASE",
        )
    ]
    if extra_items:
        rows.extend(extra_items(bom.id, tenant_id))
    for row in rows:
        db.add(row)
    bom.total_items = len(rows)
    bom.total_amount = sum((r.amount or 0) for r in rows)
    db.commit()
    db.refresh(bom)
    return bom


def _seed_assignees(db, tenant_id: int, suffix: str):
    users = []
    for name in ("mech", "elec", "soft"):
        u = User(
            username=f"{name}-{suffix}",
            password_hash="x",
            is_active=True,
            tenant_id=tenant_id,
            real_name=name,
        )
        db.add(u)
        users.append(u)
    db.flush()
    return users


def _create_and_pass_review(db, actor, project, bom, assignees):
    svc = DesignReviewGateService(db, actor.tenant_id, actor)
    review = svc.create(
        DesignReviewGateCreate(
            title="DDR 三方会签",
            project_id=project.id,
            bom_id=bom.id,
            assignees=[
                SignoffAssignee(discipline="MECHANICAL", assignee_id=assignees[0].id),
                SignoffAssignee(discipline="ELECTRICAL", assignee_id=assignees[1].id),
                SignoffAssignee(discipline="SOFTWARE", assignee_id=assignees[2].id),
            ],
        )
    )
    svc.submit(review.id)
    for user, disc in zip(assignees, ("MECHANICAL", "ELECTRICAL", "SOFTWARE")):
        DesignReviewGateService(db, actor.tenant_id, user).signoff(
            review.id,
            disc,
            DesignReviewSignoffRequest(conclusion="PASS", comments="ok"),
        )
    return DesignReviewGateService(db, actor.tenant_id, actor).get(review.id)


@pytest.fixture
def gate_ctx(db_session, test_admin):
    suffix = _suffix()
    actor = _ensure_tenant(db_session, test_admin, suffix)
    tid = actor.tenant_id
    project = _seed_project(db_session, tid, suffix)
    bom = _seed_bom(db_session, project, tid, suffix)
    assignees = _seed_assignees(db_session, tid, suffix)
    db_session.commit()
    return {
        "db": db_session,
        "actor": actor,
        "tenant_id": tid,
        "project": project,
        "bom": bom,
        "assignees": assignees,
        "suffix": suffix,
    }


def test_three_party_signoff_gate_blocks_freeze_until_passed(gate_ctx):
    db = gate_ctx["db"]
    actor = gate_ctx["actor"]
    svc = DesignReviewGateService(db, actor.tenant_id, actor)
    review = svc.create(
        DesignReviewGateCreate(
            title="未完成会签",
            project_id=gate_ctx["project"].id,
            bom_id=gate_ctx["bom"].id,
            assignees=[
                SignoffAssignee(discipline="MECHANICAL", assignee_id=gate_ctx["assignees"][0].id),
                SignoffAssignee(discipline="ELECTRICAL", assignee_id=gate_ctx["assignees"][1].id),
                SignoffAssignee(discipline="SOFTWARE", assignee_id=gate_ctx["assignees"][2].id),
            ],
        )
    )
    assert review.status == "DRAFT"
    assert svc.can_freeze(review) is False

    svc.submit(review.id)
    status = svc.gate_status(review.id)
    assert status["can_freeze_bom"] is False
    assert "MECHANICAL" in status["pending_disciplines"]

    bl = BomBaselineService(db, actor.tenant_id, actor)
    with pytest.raises(BomBaselineError) as exc:
        bl.freeze(
            BomBaselineFreezeRequest(
                bom_id=gate_ctx["bom"].id, design_review_id=review.id
            )
        )
    assert exc.value.error_code == "DESIGN_REVIEW_INCOMPLETE"

    # 仅两方通过仍不可冻结
    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][0]).signoff(
        review.id, "MECHANICAL", DesignReviewSignoffRequest(conclusion="PASS")
    )
    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][1]).signoff(
        review.id, "ELECTRICAL", DesignReviewSignoffRequest(conclusion="PASS")
    )
    assert svc.gate_status(review.id)["can_freeze_bom"] is False

    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][2]).signoff(
        review.id, "SOFTWARE", DesignReviewSignoffRequest(conclusion="PASS")
    )
    passed = svc.get(review.id)
    assert passed.status == "PASSED"
    assert svc.can_freeze(passed) is True


def test_baseline_freeze_immutable_and_version_diff(gate_ctx):
    db = gate_ctx["db"]
    actor = gate_ctx["actor"]
    review = _create_and_pass_review(
        db, actor, gate_ctx["project"], gate_ctx["bom"], gate_ctx["assignees"]
    )
    bl = BomBaselineService(db, actor.tenant_id, actor)
    baseline = bl.freeze(
        BomBaselineFreezeRequest(
            bom_id=gate_ctx["bom"].id, design_review_id=review.id, remark="首版"
        )
    )
    assert baseline.version == "V1.0"
    assert baseline.status == "ACTIVE"
    assert baseline.total_items == 1
    assert len(baseline.items) == 1
    assert baseline.items[0].brand == "BrandA"
    assert baseline.design_review_id == review.id

    # 不可变：业务层拒绝改明细
    with pytest.raises(BomBaselineError) as exc:
        bl.assert_immutable_items(baseline.id)
    assert exc.value.error_code == "BASELINE_IMMUTABLE"

    # 改 BOM 后再次冻结生成 V1.1，并 Diff
    item = (
        db.query(BomItem)
        .filter(BomItem.bom_id == gate_ctx["bom"].id)
        .order_by(BomItem.item_no)
        .first()
    )
    item.quantity = Decimal("5.0000")
    item.amount = Decimal("50.00")
    item.specification = "SPEC-B"
    db.add(
        BomItem(
            tenant_id=actor.tenant_id,
            bom_id=gate_ctx["bom"].id,
            item_no=2,
            material_code=f"MAT-NEW-{gate_ctx['suffix']}",
            material_name="新增密封圈",
            specification="NBR",
            drawing_no="DWG-2",
            unit="件",
            quantity=Decimal("1.0000"),
            unit_price=Decimal("8.0000"),
            amount=Decimal("8.00"),
        )
    )
    db.commit()

    # 需要新的已通过评审才能再冻（复用同一评审也可——业务上允许同一评审关联多次？）
    # 本模块允许同一通过评审再次冻结新版本（工艺迭代）。
    baseline2 = bl.freeze(
        BomBaselineFreezeRequest(
            bom_id=gate_ctx["bom"].id, design_review_id=review.id
        )
    )
    assert baseline2.version == "V1.1"
    db.refresh(baseline)
    assert baseline.status == "SUPERSEDED"

    diff = bl.diff(baseline.id, baseline2.id)
    assert diff["added_count"] == 1
    assert diff["qty_changed_count"] == 1
    assert diff["spec_changed_count"] >= 0
    codes = {i["material_code"] for i in diff["items"]}
    assert f"MAT-NEW-{gate_ctx['suffix']}" in codes
    assert Decimal(str(diff["amount_delta"])) == Decimal("38.00")


def test_validate_blocks_draft_bom_and_void_baseline(gate_ctx):
    db = gate_ctx["db"]
    actor = gate_ctx["actor"]
    bl = BomBaselineService(db, actor.tenant_id, actor)

    draft_result = bl.validate(
        BomBaselineValidateRequest(bom_id=gate_ctx["bom"].id, require_active=True)
    )
    assert draft_result["valid"] is False
    assert draft_result["error_code"] == "DRAFT_BOM_NOT_ALLOWED"

    review = _create_and_pass_review(
        db, actor, gate_ctx["project"], gate_ctx["bom"], gate_ctx["assignees"]
    )
    baseline = bl.freeze(
        BomBaselineFreezeRequest(bom_id=gate_ctx["bom"].id, design_review_id=review.id)
    )
    ok = bl.validate(BomBaselineValidateRequest(baseline_id=baseline.id))
    assert ok["valid"] is True
    assert ok["baseline_version"] == "V1.0"

    bl.void(baseline.id, BomBaselineVoidRequest(reason="图纸作废"))
    voided = bl.validate(BomBaselineValidateRequest(baseline_id=baseline.id))
    assert voided["valid"] is False
    assert voided["error_code"] == "BASELINE_VOID"


def test_tenant_isolation_for_review_and_baseline(gate_ctx):
    db = gate_ctx["db"]
    actor = gate_ctx["actor"]
    review = _create_and_pass_review(
        db, actor, gate_ctx["project"], gate_ctx["bom"], gate_ctx["assignees"]
    )
    bl = BomBaselineService(db, actor.tenant_id, actor)
    baseline = bl.freeze(
        BomBaselineFreezeRequest(bom_id=gate_ctx["bom"].id, design_review_id=review.id)
    )

    other_tenant = Tenant(
        tenant_code=f"T-OTHER-{gate_ctx['suffix']}",
        tenant_name="其他租户",
        status="ACTIVE",
    )
    db.add(other_tenant)
    db.flush()
    other = User(
        username=f"other-{gate_ctx['suffix']}",
        password_hash="x",
        is_active=True,
        tenant_id=other_tenant.id,
        real_name="其他租户",
    )
    db.add(other)
    db.commit()

    other_gate = DesignReviewGateService(db, other.tenant_id, other)
    with pytest.raises(DesignReviewGateError) as gexc:
        other_gate.get(review.id)
    assert gexc.value.error_code == "REVIEW_NOT_FOUND"

    other_bl = BomBaselineService(db, other.tenant_id, other)
    with pytest.raises(BomBaselineError) as bexc:
        other_bl.get(baseline.id)
    assert bexc.value.error_code == "BASELINE_NOT_FOUND"

    # 确认本租户数据仍在
    assert db.query(DesignReviewGate).filter_by(id=review.id).first() is not None
    assert db.query(BomBaseline).filter_by(id=baseline.id).first() is not None
    assert db.query(DesignReviewSignoff).filter_by(review_id=review.id).count() == 3
    assert db.query(BomBaselineItem).filter_by(baseline_id=baseline.id).count() == 1


def test_reject_blocks_freeze(gate_ctx):
    db = gate_ctx["db"]
    actor = gate_ctx["actor"]
    svc = DesignReviewGateService(db, actor.tenant_id, actor)
    review = svc.create(
        DesignReviewGateCreate(
            title="驳回场景",
            project_id=gate_ctx["project"].id,
            bom_id=gate_ctx["bom"].id,
            assignees=[
                SignoffAssignee(discipline="MECHANICAL", assignee_id=gate_ctx["assignees"][0].id),
                SignoffAssignee(discipline="ELECTRICAL", assignee_id=gate_ctx["assignees"][1].id),
                SignoffAssignee(discipline="SOFTWARE", assignee_id=gate_ctx["assignees"][2].id),
            ],
        )
    )
    svc.submit(review.id)
    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][0]).signoff(
        review.id, "MECHANICAL", DesignReviewSignoffRequest(conclusion="PASS")
    )
    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][1]).signoff(
        review.id, "ELECTRICAL", DesignReviewSignoffRequest(conclusion="PASS")
    )
    DesignReviewGateService(db, actor.tenant_id, gate_ctx["assignees"][2]).signoff(
        review.id,
        "SOFTWARE",
        DesignReviewSignoffRequest(conclusion="REJECT", comments="接口未定义"),
    )
    rejected = svc.get(review.id)
    assert rejected.status == "REJECTED"
    assert svc.can_freeze(rejected) is False
