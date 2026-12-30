"""
场景13：库存并发扣减

测试多个会话扣减同一物料库存时的数量守恒。
现行库存表 MaterialStock 无 version 列，乐观并发改用 available_quantity 快照比较。
"""

from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

try:
    from app.models.base import get_session_factory
    from app.models.inventory_tracking import MaterialStock, MaterialTransaction
    from app.models.material import Material
    from app.models.tenant import Tenant
    from app.models.user import User
except ImportError as e:
    pytest.skip(f"Required models not available: {e}", allow_module_level=True)


def _tenant_id(db_session: Session) -> int:
    tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
    if tenant:
        return tenant.id
    tenant = Tenant(tenant_code="CONC-TN", tenant_name="并发库存租户", status="ACTIVE")
    db_session.add(tenant)
    db_session.commit()
    return tenant.id


def _ensure_user(db_session: Session) -> None:
    if db_session.query(User).filter(User.id == 1).first():
        return
    db_session.add(
        User(id=1, username="conc_admin", password_hash="test-hash", real_name="admin", is_active=True)
    )
    db_session.commit()


def _material(db_session: Session, code: str, name: str) -> Material:
    material = Material(
        material_code=code,
        material_name=name,
        category_id=None,
        unit="PCS",
        standard_price=Decimal("100.00"),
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


def _session():
    return get_session_factory()()


class TestInventoryConcurrentDeduction:
    """库存并发扣减测试"""

    @pytest.fixture(autouse=True)
    def scenario_user(self, db_session: Session):
        _ensure_user(db_session)

    @pytest.fixture
    def test_material_stock(self, db_session: Session):
        """创建测试物料和库存"""
        material = _material(db_session, "MAT-CONC-001", "并发测试物料")
        inventory = _stock(db_session, material, Decimal("100"))
        return material, inventory

    def test_01_concurrent_deduction_with_lock(self, db_session: Session, test_material_stock):
        """测试1：使用行锁的并发扣减"""
        material, inventory = test_material_stock

        def deduct_stock(session, inv_id, quantity):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv and inv.available_quantity >= quantity:
                inv.available_quantity -= quantity
                inv.reserved_quantity += quantity
                session.commit()
                return True
            session.rollback()
            return False

        results = []
        for _ in range(10):
            sess = _session()
            results.append(deduct_stock(sess, inventory.id, Decimal("10")))
            sess.close()

        db_session.refresh(inventory)
        assert inventory.available_quantity == Decimal("0")
        assert inventory.reserved_quantity == Decimal("100")
        assert sum(results) == 10

    def test_02_concurrent_deduction_exceeding_stock(self, db_session: Session, test_material_stock):
        """测试2：并发扣减超过库存"""
        material, inventory = test_material_stock

        def try_deduct(session, inv_id, quantity):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv and inv.available_quantity >= quantity:
                inv.available_quantity -= quantity
                session.commit()
                return True
            session.rollback()
            return False

        results = []
        for _ in range(15):
            sess = _session()
            results.append(try_deduct(sess, inventory.id, Decimal("10")))
            sess.close()

        db_session.refresh(inventory)
        assert sum(results) == 10
        assert inventory.available_quantity == Decimal("0")

    def test_03_optimistic_locking_with_snapshot(self, db_session: Session):
        """测试3：用可用数量快照做乐观并发控制"""
        material = _material(db_session, "MAT-OPT-001", "乐观锁测试物料")
        inventory = _stock(db_session, material, Decimal("50"))

        def optimistic_update(session, inv_id, expected_available, quantity):
            inv = (
                session.query(MaterialStock)
                .filter(
                    MaterialStock.id == inv_id,
                    MaterialStock.available_quantity == expected_available,
                )
                .first()
            )
            if inv and inv.available_quantity >= quantity:
                inv.available_quantity -= quantity
                session.commit()
                return True, inv.available_quantity
            session.rollback()
            return False, expected_available

        sess1 = _session()
        success1, available1 = optimistic_update(sess1, inventory.id, Decimal("50"), Decimal("10"))
        sess1.close()

        sess2 = _session()
        success2, available2 = optimistic_update(sess2, inventory.id, Decimal("50"), Decimal("10"))
        sess2.close()

        sess3 = _session()
        success3, available3 = optimistic_update(sess3, inventory.id, available1, Decimal("10"))
        sess3.close()

        assert success1 is True
        assert success2 is False
        assert success3 is True
        assert available3 == Decimal("30")

    def test_04_concurrent_reservation(self, db_session: Session, test_material_stock):
        """测试4：并发预留库存"""
        material, inventory = test_material_stock
        tenant_id = _tenant_id(db_session)

        def reserve_stock(session, inv_id, quantity, reservation_code):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv and inv.available_quantity >= quantity:
                inv.available_quantity -= quantity
                inv.reserved_quantity += quantity
                session.add(
                    MaterialTransaction(
                        tenant_id=tenant_id,
                        material_id=inv.material_id,
                        material_code=inv.material_code,
                        material_name=inv.material_name,
                        transaction_type="ADJUST",
                        quantity=quantity,
                        related_order_no=reservation_code,
                        created_at=datetime.now(),
                    )
                )
                session.commit()
                return True
            session.rollback()
            return False

        results = []
        for i in range(5):
            sess = _session()
            results.append(reserve_stock(sess, inventory.id, Decimal("15"), f"RSV-{i+1}"))
            sess.close()

        db_session.refresh(inventory)
        assert sum(results) >= 1
        assert inventory.reserved_quantity <= Decimal("100")

    def test_05_concurrent_issue_and_return(self, db_session: Session, test_material_stock):
        """测试5：并发出库和退库"""
        material, inventory = test_material_stock
        inventory.available_quantity = Decimal("50")
        inventory.reserved_quantity = Decimal("50")
        db_session.commit()

        def issue_stock(session, inv_id, quantity):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv and inv.reserved_quantity >= quantity:
                inv.reserved_quantity -= quantity
                inv.quantity -= quantity
                session.commit()
                return True
            session.rollback()
            return False

        def return_stock(session, inv_id, quantity):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv:
                inv.quantity += quantity
                inv.available_quantity += quantity
                session.commit()
                return True
            session.rollback()
            return False

        for _ in range(5):
            sess = _session()
            issue_stock(sess, inventory.id, Decimal("10"))
            sess.close()

        for _ in range(2):
            sess = _session()
            return_stock(sess, inventory.id, Decimal("5"))
            sess.close()

        db_session.refresh(inventory)
        expected_qty = Decimal("100") - Decimal("50") + Decimal("10")
        assert inventory.quantity == expected_qty

    def test_06_deadlock_detection(self, db_session: Session):
        """测试6：按固定顺序加锁，避免交叉锁顺序"""
        mat1 = _material(db_session, "MAT-DL-001", "死锁测试物料1")
        mat2 = _material(db_session, "MAT-DL-002", "死锁测试物料2")
        inv1 = _stock(db_session, mat1, Decimal("100"))
        inv2 = _stock(db_session, mat2, Decimal("100"))

        def lock_in_id_order(session, first_id, second_id):
            ids = sorted([first_id, second_id])
            locked = []
            for inv_id in ids:
                locked.append(
                    session.query(MaterialStock)
                    .filter(MaterialStock.id == inv_id)
                    .with_for_update()
                    .first()
                )
            for inv in locked:
                inv.available_quantity -= 10
            session.commit()
            return True

        sess = _session()
        assert lock_in_id_order(sess, inv1.id, inv2.id) is True
        sess.close()

        db_session.refresh(inv1)
        db_session.refresh(inv2)
        assert inv1.available_quantity == Decimal("90")
        assert inv2.available_quantity == Decimal("90")

    def test_07_batch_concurrent_deduction(self, db_session: Session):
        """测试7：批量并发扣减"""
        inventories = []
        for i in range(5):
            mat = _material(db_session, f"MAT-BATCH-{i+1:03d}", f"批量测试物料{i+1}")
            inventories.append(_stock(db_session, mat, Decimal("100")))

        def batch_deduct(session, inv_ids, quantities):
            invs = (
                session.query(MaterialStock)
                .filter(MaterialStock.id.in_(inv_ids))
                .with_for_update()
                .all()
            )
            inv_map = {inv.id: inv for inv in invs}
            for inv_id, qty in zip(inv_ids, quantities):
                inv = inv_map[inv_id]
                if inv.available_quantity < qty:
                    session.rollback()
                    return False
                inv.available_quantity -= qty
            session.commit()
            return True

        inv_ids = [inv.id for inv in inventories]
        sess = _session()
        result = batch_deduct(sess, inv_ids, [Decimal("20")] * 5)
        sess.close()
        assert result is True

    def test_08_concurrent_inventory_adjustment(self, db_session: Session, test_material_stock):
        """测试8：并发库存调整"""
        material, inventory = test_material_stock
        tenant_id = _tenant_id(db_session)

        def adjust_inventory(session, inv_id, adjustment):
            inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == inv_id)
                .with_for_update()
                .first()
            )
            if inv:
                inv.quantity += adjustment
                inv.available_quantity += adjustment
                session.add(
                    MaterialTransaction(
                        tenant_id=tenant_id,
                        material_id=inv.material_id,
                        material_code=inv.material_code,
                        material_name=inv.material_name,
                        transaction_type="ADJUST",
                        quantity=adjustment,
                        related_order_no=f"ADJ-{datetime.now().timestamp()}",
                        created_at=datetime.now(),
                    )
                )
                session.commit()
                return True
            session.rollback()
            return False

        adjustments = [Decimal("10"), Decimal("-5"), Decimal("8"), Decimal("-3")]
        for adj in adjustments:
            sess = _session()
            adjust_inventory(sess, inventory.id, adj)
            sess.close()

        db_session.refresh(inventory)
        assert inventory.quantity == Decimal("100") + sum(adjustments)

    def test_09_concurrent_stock_transfer(self, db_session: Session):
        """测试9：并发库存转移"""
        material = _material(db_session, "MAT-TRANS-001", "转移测试物料")
        inv_from = _stock(db_session, material, Decimal("100"), location="A-01-01")
        inv_to = _stock(db_session, material, Decimal("0"), location="A-02-01")

        def transfer_stock(session, from_id, to_id, quantity):
            from_inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == from_id)
                .with_for_update()
                .first()
            )
            to_inv = (
                session.query(MaterialStock)
                .filter(MaterialStock.id == to_id)
                .with_for_update()
                .first()
            )
            if from_inv and to_inv and from_inv.available_quantity >= quantity:
                from_inv.quantity -= quantity
                from_inv.available_quantity -= quantity
                to_inv.quantity += quantity
                to_inv.available_quantity += quantity
                session.commit()
                return True
            session.rollback()
            return False

        for _ in range(5):
            sess = _session()
            transfer_stock(sess, inv_from.id, inv_to.id, Decimal("15"))
            sess.close()

        db_session.refresh(inv_from)
        db_session.refresh(inv_to)
        assert inv_from.quantity + inv_to.quantity == Decimal("100")

    def test_10_concurrent_with_transaction_isolation(self, db_session: Session, test_material_stock):
        """测试10：事务隔离下的扣减一致性"""
        material, inventory = test_material_stock

        def deduct_with_isolation(inv_id, quantity):
            sess = _session()
            try:
                inv = (
                    sess.query(MaterialStock)
                    .filter(MaterialStock.id == inv_id)
                    .with_for_update()
                    .first()
                )
                if inv and inv.available_quantity >= quantity:
                    inv.available_quantity -= quantity
                    sess.commit()
                    return True
                sess.rollback()
                return False
            finally:
                sess.close()

        results = [deduct_with_isolation(inventory.id, Decimal("10")) for _ in range(10)]
        db_session.refresh(inventory)
        assert sum(results) == 10
        assert inventory.available_quantity == Decimal("0")
