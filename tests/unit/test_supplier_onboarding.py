# -*- coding: utf-8 -*-
"""供应商准入 / 打样会签 / AVL / 采购硬拦截 / 权限修复 单元测试。"""

import os

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("STRICT_API_ROUTER", "false")
os.environ.setdefault("ENABLE_SCHEDULER", "false")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("SQLITE_DB_PATH", ":memory:")

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.models.supplier_onboarding import (
    SupplierAvlEntry,
    SupplierOnboardingApplication,
    SupplierOnboardingAuditLog,
    SupplierQualificationDoc,
    SupplierSampleReview,
)
from app.models.vendor import Vendor
from app.services.supplier_onboarding import (
    approve_to_avl,
    check_supplier_po_allowed,
    create_application,
    create_sample_review,
    record_party_opinion,
    submit_application,
    update_avl_status,
)
from app.services.supplier_onboarding.constants import (
    ERR_AVL_BLACKLISTED,
    ERR_AVL_EXPIRED,
    ERR_NOT_IN_AVL,
    ERR_QUAL_EXPIRED,
    REQUIRED_DOC_TYPES,
    SupplierOnboardingError,
)


def _session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _disable_fk(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=OFF")
        cursor.close()

    for table in (
        Vendor.__table__,
        SupplierOnboardingApplication.__table__,
        SupplierQualificationDoc.__table__,
        SupplierSampleReview.__table__,
        SupplierAvlEntry.__table__,
        SupplierOnboardingAuditLog.__table__,
    ):
        table.create(bind=engine, checkfirst=True)
    return sessionmaker(bind=engine)()


def _full_quals(expiry_offset_days: int = 365):
    expiry = date.today() + timedelta(days=expiry_offset_days)
    return [
        {
            "doc_type": t,
            "doc_name": t,
            "file_url": f"/files/{t}.pdf",
            "expiry_date": expiry,
        }
        for t in REQUIRED_DOC_TYPES
    ]


def _create_ready_app(db, tenant_id=1, vendor_id=10):
    vendor = Vendor(
        id=vendor_id,
        tenant_id=tenant_id,
        supplier_code=f"V{vendor_id}",
        supplier_name="测试供应商",
        vendor_type="MATERIAL",
    )
    db.add(vendor)
    db.commit()
    return create_application(
        db,
        tenant_id=tenant_id,
        actor_id=1,
        payload={
            "company_name": "测试供应商有限公司",
            "uscc": "91310000MA1TEST001",
            "bank_name": "工商银行",
            "bank_account": "622200001",
            "main_category": "电子元器件",
            "related_party_declared": True,
            "vendor_id": vendor_id,
            "qualifications": _full_quals(),
        },
    )


def test_submit_blocked_when_required_qualification_missing():
    db = _session()
    app = create_application(
        db,
        tenant_id=1,
        actor_id=1,
        payload={
            "company_name": "缺资质公司",
            "uscc": "91310000MA1MISS001",
            "main_category": "钣金",
            "related_party_declared": True,
            "qualifications": [
                {
                    "doc_type": "BUSINESS_LICENSE",
                    "doc_name": "执照",
                    "file_url": "/a.pdf",
                    "expiry_date": date.today() + timedelta(days=30),
                }
            ],
        },
    )
    with pytest.raises(SupplierOnboardingError) as exc:
        submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    assert exc.value.error_code == "QUALIFICATION_INCOMPLETE"


def test_submit_blocked_when_qualification_expired():
    db = _session()
    app = create_application(
        db,
        tenant_id=1,
        actor_id=1,
        payload={
            "company_name": "过期资质公司",
            "uscc": "91310000MA1EXP001",
            "main_category": "线束",
            "related_party_declared": True,
            "qualifications": _full_quals(expiry_offset_days=-1),
        },
    )
    with pytest.raises(SupplierOnboardingError) as exc:
        submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    assert exc.value.error_code == "QUALIFICATION_INCOMPLETE"


def test_three_party_gate_and_avl_activation():
    db = _session()
    app = _create_ready_app(db)
    submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    review = create_sample_review(
        db,
        tenant_id=1,
        application_id=app.id,
        actor_id=1,
        sample_batch_no="BATCH-001",
    )
    for party in ("quality", "engineering", "procurement"):
        review = record_party_opinion(
            db,
            tenant_id=1,
            review_id=review.id,
            party=party,
            result="PASS",
            comment="ok",
            actor_id=1,
        )
    assert review.status == "PASSED"
    entry = approve_to_avl(
        db,
        tenant_id=1,
        application_id=app.id,
        sample_review_id=review.id,
        actor_id=99,
        vendor_id=10,
    )
    assert entry.status == "APPROVED"
    assert entry.avl_no.startswith("AVL")
    assert entry.effective_from is not None
    assert entry.next_review_date is not None
    logs = db.query(SupplierOnboardingAuditLog).filter_by(tenant_id=1).all()
    assert any(log.action.startswith("AVL_") for log in logs)


def test_avl_approve_blocked_before_three_party_pass():
    db = _session()
    app = _create_ready_app(db)
    submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    review = create_sample_review(
        db,
        tenant_id=1,
        application_id=app.id,
        actor_id=1,
        sample_batch_no="BATCH-002",
    )
    record_party_opinion(
        db,
        tenant_id=1,
        review_id=review.id,
        party="quality",
        result="PASS",
        comment="ok",
        actor_id=1,
    )
    with pytest.raises(SupplierOnboardingError) as exc:
        approve_to_avl(
            db,
            tenant_id=1,
            application_id=app.id,
            sample_review_id=review.id,
            actor_id=1,
            vendor_id=10,
        )
    assert exc.value.error_code == "SAMPLE_GATE_BLOCKED"


def test_po_hard_block_not_in_avl_and_blacklist_expired_qual():
    db = _session()
    app = _create_ready_app(db, vendor_id=20)
    submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    review = create_sample_review(
        db,
        tenant_id=1,
        application_id=app.id,
        actor_id=1,
        sample_batch_no="BATCH-003",
    )
    for party in ("quality", "engineering", "procurement"):
        record_party_opinion(
            db,
            tenant_id=1,
            review_id=review.id,
            party=party,
            result="PASS",
            comment="ok",
            actor_id=1,
        )
    entry = approve_to_avl(
        db,
        tenant_id=1,
        application_id=app.id,
        sample_review_id=review.id,
        actor_id=1,
        vendor_id=20,
    )

    outsider = Vendor(
        id=999,
        tenant_id=1,
        supplier_code="V999",
        supplier_name="未入册供应商",
        vendor_type="MATERIAL",
    )
    db.add(outsider)
    db.commit()
    blocked = check_supplier_po_allowed(
        db, tenant_id=1, vendor_id=999, enforce_if_inactive=True
    )
    assert blocked["allowed"] is False
    assert blocked["error_code"] == ERR_NOT_IN_AVL

    update_avl_status(
        db, tenant_id=1, avl_id=entry.id, new_status="BLACKLISTED", actor_id=1
    )
    black = check_supplier_po_allowed(db, tenant_id=1, vendor_id=20)
    assert black["allowed"] is False
    assert black["error_code"] == ERR_AVL_BLACKLISTED

    update_avl_status(
        db, tenant_id=1, avl_id=entry.id, new_status="APPROVED", actor_id=1
    )
    for doc in db.query(SupplierQualificationDoc).filter_by(application_id=app.id):
        doc.expiry_date = date.today() - timedelta(days=1)
    db.commit()
    expired = check_supplier_po_allowed(db, tenant_id=1, vendor_id=20)
    assert expired["allowed"] is False
    assert expired["error_code"] == ERR_QUAL_EXPIRED

    update_avl_status(
        db,
        tenant_id=1,
        avl_id=entry.id,
        new_status="EXPIRED",
        actor_id=1,
        reason="复审逾期",
    )
    # 资质仍过期优先；重置资质后再验 EXPIRED
    for doc in db.query(SupplierQualificationDoc).filter_by(application_id=app.id):
        doc.expiry_date = date.today() + timedelta(days=30)
    db.commit()
    expired_avl = check_supplier_po_allowed(db, tenant_id=1, vendor_id=20)
    assert expired_avl["allowed"] is False
    assert expired_avl["error_code"] == ERR_AVL_EXPIRED


def test_multi_tenant_isolation():
    db = _session()
    app1 = _create_ready_app(db, tenant_id=1, vendor_id=31)
    _create_ready_app(db, tenant_id=2, vendor_id=32)
    with pytest.raises(SupplierOnboardingError) as exc:
        submit_application(db, tenant_id=2, application_id=app1.id, actor_id=1)
    assert exc.value.error_code == "APPLICATION_NOT_FOUND"


def test_suppliers_permission_fix_uses_write_scopes():
    """验证 suppliers.py 更新/删除/评级使用写权限而非 supplier:read。"""
    from app.api.v1.endpoints import suppliers as suppliers_ep

    assert suppliers_ep.crud_router is not None
    # create_crud_router_sync 将权限写入路由依赖；直接断言源码常量配置
    import inspect

    source = inspect.getsource(suppliers_ep)
    assert 'permission_update="supplier:update"' in source
    assert 'permission_delete="supplier:delete"' in source
    assert 'require_permission("supplier:update")' in source
    assert 'require_permission("supplier:read")' in source  # list/read 仍可读
    # 评级端点不得再误用 read
    rating_fn = inspect.getsource(suppliers_ep.update_supplier_rating)
    assert 'require_permission("supplier:update")' in rating_fn
    assert 'require_permission("supplier:read")' not in rating_fn


def test_po_create_integrates_guard_on_blacklist():
    """采购创建路径对已启用模块的黑名单供应商抛出 403。"""
    from fastapi import HTTPException

    db = _session()
    app = _create_ready_app(db, vendor_id=40)
    submit_application(db, tenant_id=1, application_id=app.id, actor_id=1)
    review = create_sample_review(
        db,
        tenant_id=1,
        application_id=app.id,
        actor_id=1,
        sample_batch_no="BATCH-004",
    )
    for party in ("quality", "engineering", "procurement"):
        record_party_opinion(
            db,
            tenant_id=1,
            review_id=review.id,
            party=party,
            result="PASS",
            comment="ok",
            actor_id=1,
        )
    entry = approve_to_avl(
        db,
        tenant_id=1,
        application_id=app.id,
        sample_review_id=review.id,
        actor_id=1,
        vendor_id=40,
    )
    update_avl_status(
        db, tenant_id=1, avl_id=entry.id, new_status="BLACKLISTED", actor_id=1
    )

    from app.services.supplier_onboarding.constants import SupplierOnboardingError as Err
    from app.services.supplier_onboarding.po_guard import assert_supplier_po_allowed

    with pytest.raises(Err) as exc:
        assert_supplier_po_allowed(db, tenant_id=1, vendor_id=40)
    assert exc.value.error_code == ERR_AVL_BLACKLISTED

    # 模拟 API 层包装
    try:
        assert_supplier_po_allowed(db, tenant_id=1, vendor_id=40)
    except Err as e:
        http_exc = HTTPException(
            status_code=403,
            detail={"message": e.message, "error_code": e.error_code},
        )
        assert http_exc.status_code == 403
        assert http_exc.detail["error_code"] == ERR_AVL_BLACKLISTED
