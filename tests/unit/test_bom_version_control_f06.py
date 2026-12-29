# -*- coding: utf-8 -*-
"""F06: BOM 唯一生效版本、采购/领料拦截、在途采购影响扫描。"""

import uuid
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.bom.bom_release import release_bom
from app.api.v1.endpoints.bom.bom_versions import create_bom_revision
from app.models.material import BomHeader, BomItem
from app.models.project import Machine, Project
from app.models.purchase import PurchaseOrder, PurchaseOrderItem
from app.schemas.material import BomRevisionCreate
from app.services.bom_version_control import (
    assert_bom_active_for_procurement,
    list_purchase_impacts_for_bom,
)


def _suffix() -> str:
    return uuid.uuid4().hex[:8]


def _seed_project_machine(db_session, suffix: str):
    project = Project(
        project_code=f"PJ-F06-{suffix}",
        project_name="F06 BOM管控测试项目",
        stage="S4",
        status="ST04",
        health="H1",
    )
    db_session.add(project)
    db_session.flush()
    machine = Machine(
        project_id=project.id,
        machine_code=f"M-F06-{suffix}",
        machine_name="F06机台",
        machine_type="TEST",
        status="DESIGN",
    )
    db_session.add(machine)
    db_session.flush()
    return project, machine


def _seed_bom(db_session, project, machine, *, bom_no, version, status, material_code, qty="2"):
    bom = BomHeader(
        bom_no=bom_no,
        bom_name=f"BOM {version}",
        project_id=project.id,
        machine_id=machine.id,
        version=version,
        is_latest=status == "RELEASED",
        status=status,
        total_items=1,
        total_amount=Decimal("20.00"),
    )
    db_session.add(bom)
    db_session.flush()
    item = BomItem(
        bom_id=bom.id,
        item_no=1,
        material_code=material_code,
        material_name="测试物料",
        specification="SPEC-A",
        unit="件",
        quantity=Decimal(qty),
        unit_price=Decimal("10.0000"),
        amount=Decimal("20.00"),
        source_type="PURCHASE",
        purchased_qty=Decimal(qty),
        received_qty=Decimal("0"),
    )
    db_session.add(item)
    db_session.commit()
    db_session.refresh(bom)
    db_session.refresh(item)
    return bom, item


def test_release_obsoletes_previous_active_version(db_session, test_admin):
    suffix = _suffix()
    project, machine = _seed_project_machine(db_session, suffix)
    old_bom, _ = _seed_bom(
        db_session,
        project,
        machine,
        bom_no=f"BOM-F06-{suffix}",
        version="1.0",
        status="RELEASED",
        material_code=f"MAT-F06-{suffix}",
    )
    revision_resp = create_bom_revision(
        db=db_session,
        bom_id=old_bom.id,
        revision_in=BomRevisionCreate(version="2.0", change_note="换版"),
        current_user=test_admin,
    )
    revision = db_session.query(BomHeader).filter(BomHeader.id == revision_resp.id).first()
    item = db_session.query(BomItem).filter(BomItem.bom_id == revision.id).first()
    item.quantity = Decimal("1.0000")
    db_session.commit()

    released = release_bom(
        db=db_session,
        bom_id=revision.id,
        change_note="发布2.0",
        current_user=test_admin,
    )
    db_session.refresh(old_bom)
    assert old_bom.status == "OBSOLETE"
    assert old_bom.superseded_by_id == revision.id
    assert released.status == "RELEASED"
    assert released.is_latest is True


def test_procurement_blocks_obsolete_and_allows_active(db_session, test_admin):
    suffix = _suffix()
    project, machine = _seed_project_machine(db_session, suffix)
    old_bom, _ = _seed_bom(
        db_session,
        project,
        machine,
        bom_no=f"BOM-F06B-{suffix}",
        version="1.0",
        status="RELEASED",
        material_code=f"MAT-F06B-{suffix}",
    )
    # 未启用版本管控时兼容放行
    assert assert_bom_active_for_procurement(db_session, bom=old_bom)["allowed"] is True

    revision_resp = create_bom_revision(
        db=db_session,
        bom_id=old_bom.id,
        revision_in=BomRevisionCreate(version="1.1", change_note="换版"),
        current_user=test_admin,
    )
    release_bom(
        db=db_session, bom_id=revision_resp.id, change_note="发布", current_user=test_admin
    )
    db_session.refresh(old_bom)
    revision = db_session.query(BomHeader).filter(BomHeader.id == revision_resp.id).first()

    with pytest.raises(HTTPException) as exc:
        assert_bom_active_for_procurement(db_session, bom=old_bom, skip_if_inactive=False)
    assert exc.value.status_code == 400
    detail = exc.value.detail
    assert detail["error_code"] == "BOM_VERSION_OBSOLETE"
    assert detail["latest_version"] == "1.1"

    ok = assert_bom_active_for_procurement(db_session, bom=revision, skip_if_inactive=False)
    assert ok["allowed"] is True


def test_in_transit_purchase_impact_scan(db_session, test_admin):
    suffix = _suffix()
    project, machine = _seed_project_machine(db_session, suffix)
    material_code = f"MAT-F06C-{suffix}"
    old_bom, old_item = _seed_bom(
        db_session,
        project,
        machine,
        bom_no=f"BOM-F06C-{suffix}",
        version="1.0",
        status="RELEASED",
        material_code=material_code,
        qty="5",
    )
    # 在途采购单挂旧 BOM 行
    from app.models.vendor import Vendor

    vendor = Vendor(
        supplier_code=f"V-F06-{suffix}",
        supplier_name="F06供应商",
        vendor_type="MATERIAL",
        status="ACTIVE",
    )
    db_session.add(vendor)
    db_session.flush()
    order = PurchaseOrder(
        order_no=f"PO-F06-{suffix}",
        supplier_id=vendor.id,
        project_id=project.id,
        status="APPROVED",
        total_amount=Decimal("50.00"),
    )
    db_session.add(order)
    db_session.flush()
    db_session.add(
        PurchaseOrderItem(
            order_id=order.id,
            item_no=1,
            bom_item_id=old_item.id,
            material_code=material_code,
            material_name="测试物料",
            quantity=Decimal("5"),
            unit_price=Decimal("10"),
            amount=Decimal("50"),
            received_qty=Decimal("0"),
        )
    )
    db_session.commit()

    revision_resp = create_bom_revision(
        db=db_session,
        bom_id=old_bom.id,
        revision_in=BomRevisionCreate(version="2.0", change_note="删料"),
        current_user=test_admin,
    )
    revision = db_session.query(BomHeader).filter(BomHeader.id == revision_resp.id).first()
    # 删除新版本全部明细 → REMOVED
    for item in db_session.query(BomItem).filter(BomItem.bom_id == revision.id).all():
        db_session.delete(item)
    revision.total_items = 0
    db_session.commit()

    # 新版本需要至少有明细才能发布；加一个完全不同的物料
    db_session.add(
        BomItem(
            bom_id=revision.id,
            item_no=1,
            material_code=f"MAT-NEW-{suffix}",
            material_name="新物料",
            quantity=Decimal("1"),
            unit_price=Decimal("1"),
            amount=Decimal("1"),
            source_type="PURCHASE",
        )
    )
    revision.total_items = 1
    db_session.commit()

    release_bom(
        db=db_session, bom_id=revision.id, change_note="发布2.0", current_user=test_admin
    )
    impacts = list_purchase_impacts_for_bom(db_session, revision.id)
    assert len(impacts) >= 1
    assert any(i["impact_action"] == "NEED_CANCEL" for i in impacts)
    assert any(i["purchase_order_no"] == order.order_no for i in impacts)
