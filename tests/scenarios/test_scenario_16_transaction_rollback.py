"""
场景16：事务回滚

测试各种异常情况下的事务回滚机制
"""

from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

try:
    from app.models.approval.flow import ApprovalFlowDefinition
    from app.models.approval.instance import ApprovalInstance
    from app.models.approval.template import ApprovalTemplate
    from app.models.base import get_session_factory
    from app.models.inventory_tracking import MaterialStock
    from app.models.material import Material
    from app.models.project import Customer, Project
    from app.models.tenant import Tenant
    from app.models.user import User
except ImportError as e:
    pytest.skip(f"Required models not available: {e}", allow_module_level=True)


def _tenant_id(db_session: Session) -> int:
    tenant = db_session.query(Tenant).order_by(Tenant.id.asc()).first()
    if tenant:
        return tenant.id
    tenant = Tenant(tenant_code="TXN-TN", tenant_name="事务租户", status="ACTIVE")
    db_session.add(tenant)
    db_session.commit()
    return tenant.id


def _ensure_user(db_session: Session) -> None:
    if db_session.query(User).filter(User.id == 1).first():
        return
    db_session.add(
        User(id=1, username="txn_admin", password_hash="test-hash", real_name="admin", is_active=True)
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


def _stock(db_session: Session, material: Material, quantity: Decimal) -> MaterialStock:
    stock = MaterialStock(
        tenant_id=_tenant_id(db_session),
        material_id=material.id,
        material_code=material.material_code,
        material_name=material.material_name,
        location="WH-001",
        quantity=quantity,
        available_quantity=quantity,
        reserved_quantity=Decimal("0"),
    )
    db_session.add(stock)
    db_session.commit()
    db_session.refresh(stock)
    return stock


def _approval_refs(db_session: Session, suffix: str):
    template = ApprovalTemplate(
        template_code=f"TPL-TXN-{suffix}",
        template_name=f"事务模板{suffix}",
        entity_type="PROJECT",
    )
    db_session.add(template)
    db_session.flush()
    flow = ApprovalFlowDefinition(
        template_id=template.id,
        flow_name=f"事务流程{suffix}",
        is_default=True,
    )
    db_session.add(flow)
    db_session.flush()
    return template, flow


class TestTransactionRollback:
    """事务回滚测试"""

    @pytest.fixture(autouse=True)
    def scenario_user(self, db_session: Session):
        _ensure_user(db_session)

    @pytest.fixture
    def test_customer(self, db_session: Session):
        """创建测试客户"""
        customer = Customer(
            customer_code="CUST-TXN-001",
            customer_name="事务测试客户",
            contact_person="测试联系人",
            contact_phone="13800138000",
            status="ACTIVE",
        )
        db_session.add(customer)
        db_session.commit()
        db_session.refresh(customer)
        return customer

    def test_01_rollback_on_constraint_violation(self, db_session: Session, test_customer: Customer):
        """测试1：约束违反时回滚"""
        project1 = Project(
            project_code="PJ-UNIQUE-001",
            project_name="唯一性测试项目1",
            customer_id=test_customer.id,
            customer_name=test_customer.customer_name,
            stage="S1",
            status="ST01",
            created_by=1,
        )
        db_session.add(project1)
        db_session.commit()

        try:
            project2 = Project(
                project_code="PJ-UNIQUE-001",
                project_name="唯一性测试项目2",
                customer_id=test_customer.id,
                customer_name=test_customer.customer_name,
                stage="S1",
                status="ST01",
                created_by=1,
            )
            db_session.add(project2)
            db_session.commit()
            assert False, "应该抛出唯一性约束异常"
        except IntegrityError:
            db_session.rollback()
            proj = db_session.query(Project).filter(Project.project_code == "PJ-UNIQUE-001").first()
            assert proj is not None
            assert proj.project_name == "唯一性测试项目1"

    def test_02_rollback_on_business_rule_violation(self, db_session: Session):
        """测试2：业务规则违反时回滚"""
        material = _material(db_session, "MAT-TXN-001", "事务测试物料")
        inventory = _stock(db_session, material, Decimal("10"))

        try:
            if inventory.available_quantity < Decimal("20"):
                raise ValueError("库存不足")
            inventory.available_quantity -= Decimal("20")
            db_session.commit()
        except ValueError:
            db_session.rollback()
            db_session.refresh(inventory)
            assert inventory.available_quantity == Decimal("10")

    def test_03_rollback_on_partial_operation_failure(self, db_session: Session):
        """测试3：部分操作失败时回滚"""
        materials = [
            _material(db_session, f"MAT-BATCH-{i+1:03d}", f"批量物料{i+1}") for i in range(3)
        ]

        try:
            for i, mat in enumerate(materials):
                if i == 1:
                    raise Exception("库位不存在")
                db_session.add(
                    MaterialStock(
                        tenant_id=_tenant_id(db_session),
                        material_id=mat.id,
                        material_code=mat.material_code,
                        material_name=mat.material_name,
                        location="WH-001",
                        quantity=Decimal("100"),
                        available_quantity=Decimal("100"),
                    )
                )
            db_session.commit()
        except Exception:
            db_session.rollback()
            inv_count = (
                db_session.query(MaterialStock)
                .filter(MaterialStock.material_id.in_([m.id for m in materials]))
                .count()
            )
            assert inv_count == 0

    def test_04_nested_transaction_rollback(self, db_session: Session, test_customer: Customer):
        """测试4：嵌套事务回滚"""
        template, flow = _approval_refs(db_session, "NEST")
        db_session.commit()

        try:
            project = Project(
                project_code="PJ-NESTED-001",
                project_name="嵌套事务测试",
                customer_id=test_customer.id,
                customer_name=test_customer.customer_name,
                stage="S1",
                status="ST01",
                created_by=1,
            )
            db_session.add(project)
            db_session.flush()

            try:
                approval = ApprovalInstance(
                    template_id=template.id,
                    flow_id=flow.id,
                    entity_type="PROJECT",
                    entity_id=project.id,
                    instance_no=project.project_code,
                    initiator_id=1,
                    status="PENDING",
                )
                db_session.add(approval)
                db_session.flush()
                raise Exception("审批创建失败")
            except Exception:
                db_session.rollback()
                raise
        except Exception:
            db_session.rollback()

        proj = db_session.query(Project).filter(Project.project_code == "PJ-NESTED-001").first()
        assert proj is None

    def test_05_rollback_with_savepoint(self, db_session: Session, test_customer: Customer):
        """测试5：使用保存点回滚"""
        project1 = Project(
            project_code="PJ-SAVE-001",
            project_name="保存点测试1",
            customer_id=test_customer.id,
            customer_name=test_customer.customer_name,
            stage="S1",
            status="ST01",
            created_by=1,
        )
        db_session.add(project1)
        db_session.commit()

        nested = db_session.begin_nested()
        try:
            project2 = Project(
                project_code="PJ-SAVE-001",
                project_name="保存点测试2",
                customer_id=test_customer.id,
                customer_name=test_customer.customer_name,
                stage="S1",
                status="ST01",
                created_by=1,
            )
            db_session.add(project2)
            db_session.flush()
            nested.commit()
        except Exception:
            nested.rollback()

        proj1 = db_session.query(Project).filter(Project.project_code == "PJ-SAVE-001").first()
        assert proj1 is not None
        projects = db_session.query(Project).filter(Project.project_code == "PJ-SAVE-001").all()
        assert len(projects) == 1
        assert projects[0].project_name == "保存点测试1"

    def test_06_rollback_on_concurrent_modification(self, db_session: Session):
        """测试6：并发修改冲突回滚"""
        material = _material(db_session, "MAT-CONC-001", "并发测试物料")
        inventory = _stock(db_session, material, Decimal("50"))

        sess1 = get_session_factory()()
        inv1 = sess1.query(MaterialStock).filter(MaterialStock.id == inventory.id).first()
        original_available = inv1.available_quantity

        sess2 = get_session_factory()()
        inv2 = (
            sess2.query(MaterialStock)
            .filter(
                MaterialStock.id == inventory.id,
                MaterialStock.available_quantity == original_available,
            )
            .first()
        )
        inv2.available_quantity -= 10
        sess2.commit()
        sess2.close()

        try:
            inv1_update = (
                sess1.query(MaterialStock)
                .filter(
                    MaterialStock.id == inventory.id,
                    MaterialStock.available_quantity == original_available,
                )
                .first()
            )
            if not inv1_update:
                raise Exception("库存快照冲突")
            inv1_update.available_quantity -= 20
            sess1.commit()
        except Exception:
            sess1.rollback()
        finally:
            sess1.close()

        db_session.refresh(inventory)
        assert inventory.available_quantity == Decimal("40")

    def test_07_rollback_on_cascading_delete_failure(
        self, db_session: Session, test_customer: Customer
    ):
        """测试7：级联删除失败回滚"""
        project = Project(
            project_code="PJ-CASCADE-001",
            project_name="级联测试项目",
            customer_id=test_customer.id,
            customer_name=test_customer.customer_name,
            stage="S1",
            status="ST01",
            created_by=1,
        )
        db_session.add(project)
        db_session.commit()

        template, flow = _approval_refs(db_session, "CASC")
        approval = ApprovalInstance(
            template_id=template.id,
            flow_id=flow.id,
            entity_type="PROJECT",
            entity_id=project.id,
            instance_no=project.project_code,
            initiator_id=1,
            status="PENDING",
        )
        db_session.add(approval)
        db_session.commit()

        try:
            db_session.delete(project)
            db_session.commit()
        except Exception:
            db_session.rollback()
            proj = db_session.query(Project).filter(Project.id == project.id).first()
            appr = (
                db_session.query(ApprovalInstance)
                .filter(ApprovalInstance.id == approval.id)
                .first()
            )
            assert proj is not None or appr is not None

    def test_08_rollback_on_complex_operation(self, db_session: Session, test_customer: Customer):
        """测试8：复杂操作失败回滚"""
        try:
            project = Project(
                project_code="PJ-COMPLEX-001",
                project_name="复杂操作测试",
                customer_id=test_customer.id,
                customer_name=test_customer.customer_name,
                stage="S1",
                status="ST01",
                created_by=1,
            )
            db_session.add(project)
            db_session.flush()

            material = Material(
                material_code="MAT-COMPLEX-001",
                material_name="复杂操作物料",
                category_id=None,
                unit="PCS",
                is_active=True,
                created_by=1,
            )
            db_session.add(material)
            db_session.flush()

            inventory = MaterialStock(
                tenant_id=_tenant_id(db_session),
                material_id=material.id,
                material_code=material.material_code,
                material_name=material.material_name,
                location="WH-001",
                quantity=Decimal("100"),
                available_quantity=Decimal("100"),
            )
            db_session.add(inventory)
            db_session.flush()

            if inventory.available_quantity >= Decimal("150"):
                inventory.available_quantity -= Decimal("150")
            else:
                raise ValueError("库存不足")

            db_session.commit()
        except Exception:
            db_session.rollback()
            proj = (
                db_session.query(Project).filter(Project.project_code == "PJ-COMPLEX-001").first()
            )
            mat = (
                db_session.query(Material)
                .filter(Material.material_code == "MAT-COMPLEX-001")
                .first()
            )
            assert proj is None
            assert mat is None

    def test_09_rollback_with_trigger_side_effects(self, db_session: Session):
        """测试9：触发器副作用回滚"""
        material = _material(db_session, "MAT-TRIGGER-001", "触发器测试物料", Decimal("100.00"))

        try:
            material.standard_price = Decimal("120.00")
            db_session.flush()
            raise Exception("后续操作失败")
        except Exception:
            db_session.rollback()
            db_session.refresh(material)
            assert material.standard_price == Decimal("100.00")

    def test_10_verify_transaction_atomicity(self, db_session: Session, test_customer: Customer):
        """测试10：验证事务原子性"""
        initial_project_count = db_session.query(Project).count()
        initial_material_count = db_session.query(Material).count()

        try:
            for i in range(5):
                db_session.add(
                    Project(
                        project_code=f"PJ-ATOM-{i+1:03d}",
                        project_name=f"原子性测试{i+1}",
                        customer_id=test_customer.id,
                        customer_name=test_customer.customer_name,
                        stage="S1",
                        status="ST01",
                        created_by=1,
                    )
                )
                db_session.add(
                    Material(
                        material_code=f"MAT-ATOM-{i+1:03d}",
                        material_name=f"原子性测试物料{i+1}",
                        category_id=None,
                        unit="PCS",
                        is_active=True,
                        created_by=1,
                    )
                )
                if i == 2:
                    raise Exception("中途失败")
            db_session.commit()
        except Exception:
            db_session.rollback()

        assert db_session.query(Project).count() == initial_project_count
        assert db_session.query(Material).count() == initial_material_count
