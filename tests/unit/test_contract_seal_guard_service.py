# -*- coding: utf-8 -*-
"""合同用印守卫服务单元测试。"""

from datetime import date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.models.contract_seal_guard import CsgSealAsset
from app.models.tenant import Tenant
from app.models.user import User
from app.services.contract_seal_guard import ContractSealGuardService
from app.services.contract_seal_guard.rules import (
    build_node_plan,
    needs_gm_upgrade,
    sha256_bytes,
)


def _seed_tenant_user(db_session, tenant_id: int = 1, user_id: int = 1):
    tenant = db_session.get(Tenant, tenant_id)
    if not tenant:
        tenant = Tenant(
            id=tenant_id,
            tenant_code=f"T{tenant_id:04d}",
            tenant_name="CSG Test Tenant",
            status="ACTIVE",
        )
        db_session.add(tenant)
        db_session.flush()
    user = db_session.get(User, user_id)
    if not user:
        user = User(
            id=user_id,
            tenant_id=tenant.id,
            username=f"csg_user_{user_id}",
            password_hash="x",
            email=f"csg{user_id}@example.com",
            is_active=True,
            is_superuser=True,
        )
        db_session.add(user)
        db_session.flush()
    db_session.commit()
    return user


def _actor(user_id: int = 1, tenant_id: int = 1, superuser: bool = True):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=superuser)


@pytest.mark.unit
def test_gm_upgrade_rules():
    assert needs_gm_upgrade(Decimal("100"), Decimal("20"), False) is False
    assert needs_gm_upgrade(Decimal("600000"), Decimal("20"), False) is True
    assert needs_gm_upgrade(Decimal("100"), Decimal("10"), False) is True
    assert needs_gm_upgrade(Decimal("100"), Decimal("20"), True) is True
    plan = build_node_plan(Decimal("600000"), Decimal("10"), True)
    types = [p["node_type"] for p in plan]
    assert "GM_FINAL" in types
    assert types.count("TECH_ENGINEERING") == 1


@pytest.mark.unit
def test_create_case_and_block_seal_until_countersign(db_session):
    _seed_tenant_user(db_session)
    actor = _actor()
    svc = ContractSealGuardService(db_session, tenant_id=1)
    case = svc.create_case(
        {
            "contract_ref": "HT-UT-001",
            "contract_title": "测试合同",
            "amount": "600000",
            "gross_margin_pct": "12",
            "is_non_standard": True,
            "signed_date": date(2026, 1, 1),
        },
        actor,
    )
    assert case.status == "COUNTERSIGNING"
    assert any(n.node_type == "GM_FINAL" and n.auto_upgraded for n in case.nodes)

    check = svc.check({"case_id": case.id, "action": "START_SEAL_APPLICATION"})
    assert check["allowed"] is False
    assert "会签" in check["reason"]

    for node in list(case.nodes):
        case = svc.decide_node(node.id, "PASS", "同意", actor)

    assert case.status == "COUNTERSIGN_PASSED"
    assert case.backdate_risk is True
    check2 = svc.check({"case_id": case.id, "action": "START_SEAL_APPLICATION"})
    assert check2["allowed"] is True


@pytest.mark.unit
def test_seal_register_evidence_and_hash_verify(db_session):
    _seed_tenant_user(db_session)
    actor = _actor()
    svc = ContractSealGuardService(db_session, tenant_id=1)
    seal = svc.create_seal_asset(
        {
            "seal_code": "YZ-HT-1",
            "seal_name": "合同专用章",
            "seal_type": "CONTRACT",
            "custodian_user_id": actor.id,
        },
        actor,
    )
    case = svc.create_case(
        {
            "contract_ref": "HT-UT-002",
            "contract_title": "存证合同",
            "amount": "10000",
            "gross_margin_pct": "25",
            "is_non_standard": False,
        },
        actor,
    )
    for node in list(case.nodes):
        case = svc.decide_node(node.id, "PASS", None, actor)

    app = svc.create_seal_application(
        {
            "case_id": case.id,
            "seal_asset_id": seal.id,
            "copies": 2,
            "purpose": "双签用印",
            "take_out": False,
        },
        actor,
    )
    app = svc.approve_seal_application(app.id, True, None, actor)
    log = svc.register_seal_usage(
        app.id,
        {
            "used_by_user_id": actor.id,
            "anti_fake_serial": "AF-UT-001",
            "copies_used": 2,
        },
        actor,
    )
    assert log.anti_fake_serial == "AF-UT-001"
    case = svc._get_case(case.id)
    assert case.status == "EVIDENCE_PENDING"
    assert case.dual_sign_due_at is not None

    body = "dual-sign-scan-content"
    evidence = svc.seal_evidence(
        {
            "case_id": case.id,
            "file_type": "DUAL_SIGN_SCAN",
            "file_name": "scan.pdf",
            "content_text": body,
            "archive_no": "AR-001",
            "archive_location": "A-01",
        },
        actor,
    )
    assert evidence.sha256_hex == sha256_bytes(body.encode("utf-8"))
    ok = svc.verify_hash({"evidence_id": evidence.id, "content_text": body})
    assert ok["matched"] is True
    bad = svc.verify_hash({"evidence_id": evidence.id, "content_text": "tampered"})
    assert bad["matched"] is False
    assert bad["tampered"] is True

    csv_text = svc.export_audit_csv(case_id=case.id)
    assert "EVIDENCE_SEALED" in csv_text or "SEAL_USAGE_REGISTERED" in csv_text


@pytest.mark.unit
def test_overdue_dual_sign_flag(db_session):
    _seed_tenant_user(db_session)
    actor = _actor()
    svc = ContractSealGuardService(db_session, tenant_id=1)
    seal = (
        db_session.query(CsgSealAsset)
        .filter(CsgSealAsset.tenant_id == 1)
        .first()
    )
    if not seal:
        seal = svc.create_seal_asset(
            {
                "seal_code": "YZ-HT-2",
                "seal_name": "公章",
                "seal_type": "COMPANY",
                "custodian_user_id": actor.id,
            },
            actor,
        )
    case = svc.create_case(
        {
            "contract_ref": "HT-UT-003",
            "contract_title": "逾期测试",
            "amount": "1000",
            "gross_margin_pct": "30",
        },
        actor,
    )
    for node in list(case.nodes):
        case = svc.decide_node(node.id, "PASS", None, actor)
    app = svc.create_seal_application(
        {
            "case_id": case.id,
            "seal_asset_id": seal.id,
            "copies": 1,
            "purpose": "用印",
        },
        actor,
    )
    svc.approve_seal_application(app.id, True, None, actor)
    svc.register_seal_usage(
        app.id,
        {"used_by_user_id": actor.id, "anti_fake_serial": "AF-OVERDUE-1"},
        actor,
    )
    case = svc._get_case(case.id)
    case.dual_sign_due_at = datetime.now() - timedelta(days=1)
    db_session.commit()
    changed = svc.refresh_overdue_flags()
    assert changed >= 1
    case = svc._get_case(case.id)
    assert case.dual_sign_overdue is True
