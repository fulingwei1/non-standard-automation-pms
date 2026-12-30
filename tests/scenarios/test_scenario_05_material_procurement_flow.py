"""
场景5：物料需求 → 采购 → 入库 → 领用流程

测试物料从需求提出到实际使用的完整流程
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

try:
    from app.models.inventory_tracking import MaterialStock
    from app.models.material import Material
    from app.models.production.material import MaterialRequisition, MaterialRequisitionItem
    from app.models.purchase import PurchaseOrder, PurchaseRequest
    from app.models.tenant import Tenant
    from app.models.user import User
    from app.models.vendor import Vendor
except ImportError as e:
    pytest.skip(f"Required models not available: {e}", allow_module_level=True)


def _tenant_id(db_session: Session) -> int:
    tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
    if tenant:
        return tenant.id
    tenant = Tenant(tenant_code="MAT-FLOW-TN", tenant_name="物料流程租户", status="ACTIVE")
    db_session.add(tenant)
    db_session.commit()
    return tenant.id


def _ensure_users(db_session: Session) -> None:
    for user_id, username in ((1, "mat_admin"), (2, "mat_buyer")):
        if db_session.query(User).filter(User.id == user_id).first():
            continue
        db_session.add(
            User(
                id=user_id,
                username=username,
                password_hash="test-hash",
                real_name=username,
                is_active=True,
            )
        )
    db_session.commit()


def _material(db_session: Session, code: str, name: str, price: Decimal = Decimal("0")) -> Material:
    material = Material(
        material_code=code,
        material_name=name,
        category_id=None,
        unit="PCS",
        standard_price=price,
        is_active=True,
        created_by=1,
    )
    db_session.add(material)
    db_session.commit()
    db_session.refresh(material)
    return material


def _stock(
    db_session: Session,
    material: Material,
    quantity: Decimal,
    reserved: Decimal = Decimal("0"),
    location: str = "WH-001",
) -> MaterialStock:
    stock = MaterialStock(
        tenant_id=_tenant_id(db_session),
        material_id=material.id,
        material_code=material.material_code,
        material_name=material.material_name,
        location=location,
        quantity=quantity,
        available_quantity=quantity - reserved,
        reserved_quantity=reserved,
    )
    db_session.add(stock)
    db_session.commit()
    db_session.refresh(stock)
    return stock


class TestMaterialProcurementFlow:
    """物料采购流程测试"""

    @pytest.fixture(autouse=True)
    def scenario_users(self, db_session: Session):
        _ensure_users(db_session)

    @pytest.fixture
    def test_vendor(self, db_session: Session):
        vendor = Vendor(
            supplier_code="SUP-MAT-001",
            supplier_name="物料供应商",
            vendor_type="MATERIAL",
            contact_person="供应商联系人",
            contact_phone="13700137000",
            status="ACTIVE",
            created_by=1,
        )
        db_session.add(vendor)
        db_session.commit()
        db_session.refresh(vendor)
        return vendor

    def test_01_create_material_requisition(self, db_session: Session):
        """测试1：创建物料需求"""
        material = _material(db_session, "MAT-REQ-001", "需求测试物料")

        req = MaterialRequisition(
            requisition_no="MR-001",
            applicant_id=2,
            apply_reason="生产使用",
            status="PENDING",
        )
        db_session.add(req)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                requisition_id=req.id,
                material_id=material.id,
                request_qty=Decimal("50"),
                unit="PCS",
            )
        )
        db_session.commit()

        assert req.id is not None
        assert req.status == "PENDING"

    def test_02_approve_material_requisition(self, db_session: Session):
        """测试2：审批物料需求"""
        material = _material(db_session, "MAT-REQ-002", "审批测试物料")

        req = MaterialRequisition(
            requisition_no="MR-002",
            applicant_id=2,
            status="PENDING",
        )
        db_session.add(req)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                requisition_id=req.id,
                material_id=material.id,
                request_qty=Decimal("30"),
                unit="PCS",
            )
        )
        db_session.commit()

        req.status = "APPROVED"
        req.approved_by = 1
        db_session.commit()

        assert req.status == "APPROVED"

    def test_03_create_purchase_request_from_requisition(self, db_session: Session):
        """测试3：从物料需求创建采购申请"""
        material = _material(db_session, "MAT-PR-001", "采购申请测试物料", Decimal("200.00"))

        req = MaterialRequisition(
            requisition_no="MR-003",
            applicant_id=2,
            status="APPROVED",
        )
        db_session.add(req)
        db_session.flush()
        item = MaterialRequisitionItem(
            requisition_id=req.id,
            material_id=material.id,
            request_qty=Decimal("40"),
            unit="PCS",
        )
        db_session.add(item)
        db_session.commit()

        pr = PurchaseRequest(
            request_no="PR-MAT-001",
            requested_by=2,
            total_amount=item.request_qty * material.standard_price,
            status="DRAFT",
            source_type="REQUISITION",
            source_id=req.id,
            created_by=2,
        )
        db_session.add(pr)
        db_session.commit()

        assert pr.source_id == req.id
        assert pr.total_amount == Decimal("8000.00")

    def test_04_create_purchase_order(self, db_session: Session, test_vendor: Vendor):
        """测试4：创建采购订单"""
        _material(db_session, "MAT-PO-001", "采购订单测试物料", Decimal("150.00"))

        po = PurchaseOrder(
            order_no="PO-MAT-001",
            supplier_id=test_vendor.id,
            order_date=date.today(),
            required_date=date.today() + timedelta(days=20),
            total_amount=Decimal("6000.00"),
            status="CONFIRMED",
            created_by=1,
        )
        db_session.add(po)
        db_session.commit()

        assert po.status == "CONFIRMED"

    def test_05_receive_materials(self, db_session: Session):
        """测试5：物料入库"""
        material = _material(db_session, "MAT-RCV-001", "入库测试物料")
        inventory = _stock(db_session, material, Decimal("50"))
        assert inventory.quantity == Decimal("50")

    def test_06_issue_materials_for_production(self, db_session: Session):
        """测试6：物料领用"""
        material = _material(db_session, "MAT-ISS-001", "领用测试物料")
        inventory = _stock(db_session, material, Decimal("100"))

        issue_qty = Decimal("30")
        inventory.quantity -= issue_qty
        inventory.available_quantity -= issue_qty
        db_session.commit()

        assert inventory.quantity == Decimal("70")

    def test_07_return_unused_materials(self, db_session: Session):
        """测试7：退料"""
        material = _material(db_session, "MAT-RET-001", "退料测试物料")
        inventory = _stock(db_session, material, Decimal("50"))

        return_qty = Decimal("10")
        inventory.quantity += return_qty
        inventory.available_quantity += return_qty
        db_session.commit()

        assert inventory.quantity == Decimal("60")

    def test_08_reserve_materials(self, db_session: Session):
        """测试8：物料预留"""
        material = _material(db_session, "MAT-RSV-001", "预留测试物料")
        inventory = _stock(db_session, material, Decimal("80"))

        reserve_qty = Decimal("20")
        inventory.available_quantity -= reserve_qty
        inventory.reserved_quantity += reserve_qty
        db_session.commit()

        assert inventory.available_quantity == Decimal("60")
        assert inventory.reserved_quantity == Decimal("20")

    def test_09_cancel_reservation(self, db_session: Session):
        """测试9：取消预留"""
        material = _material(db_session, "MAT-CNCL-001", "取消预留测试物料")
        inventory = _stock(db_session, material, Decimal("100"), reserved=Decimal("30"))

        cancel_qty = Decimal("15")
        inventory.available_quantity += cancel_qty
        inventory.reserved_quantity -= cancel_qty
        db_session.commit()

        assert inventory.available_quantity == Decimal("85")
        assert inventory.reserved_quantity == Decimal("15")

    def test_10_complete_material_flow(self, db_session: Session, test_vendor: Vendor):
        """测试10：完整物料流程"""
        material = _material(db_session, "MAT-FULL-001", "完整流程测试物料", Decimal("100.00"))

        req = MaterialRequisition(
            requisition_no="MR-FULL-001",
            applicant_id=2,
            status="APPROVED",
        )
        db_session.add(req)
        db_session.flush()
        db_session.add(
            MaterialRequisitionItem(
                requisition_id=req.id,
                material_id=material.id,
                request_qty=Decimal("100"),
                unit="PCS",
            )
        )
        db_session.commit()

        po = PurchaseOrder(
            order_no="PO-FULL-001",
            supplier_id=test_vendor.id,
            order_date=date.today(),
            total_amount=Decimal("10000.00"),
            status="CONFIRMED",
            created_by=1,
        )
        db_session.add(po)
        db_session.commit()

        inventory = _stock(db_session, material, Decimal("100"))

        inventory.available_quantity -= Decimal("50")
        inventory.reserved_quantity += Decimal("50")
        db_session.commit()

        inventory.quantity -= Decimal("50")
        inventory.reserved_quantity -= Decimal("50")
        db_session.commit()

        assert inventory.quantity == Decimal("50")
        assert inventory.available_quantity == Decimal("50")
        assert inventory.reserved_quantity == Decimal("0")
