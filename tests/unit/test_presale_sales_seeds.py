"""空库启动、公司晚于应用初始化的场景，不手工修补审批定义。"""

from uuid import uuid4

from app.models.approval import (
    ApprovalTemplate,
    ApprovalFlowDefinition,
    ApprovalNodeDefinition,
)
from app.models.organization import Employee
from app.models.user import User, RoleTemplate, Role, UserRole
from app.models.tenant import Tenant
from app.schemas.tenant import TenantCreate, TenantInitRequest
from app.services.tenant_service import TenantService
from app.utils.init_approval_data import init_approval_workflow_seeds


def test_sales_seeds_legacy_active_only_without_changing_company_status(db_session):
    """升级旧版 SQLite 时识别原有 active，只给启用中的公司准备销售审批。"""
    db = db_session
    companies = [
        Tenant(tenant_code=uuid4().hex, tenant_name=state, status=state)
        for state in ("active", "ACTIVE", "SUSPENDED", "deleted", "inactive")
    ]
    db.add_all(companies)
    db.flush()
    for _ in range(2):
        init_approval_workflow_seeds(db)
    flows = (
        db.query(ApprovalFlowDefinition)
        .join(
            ApprovalTemplate, ApprovalFlowDefinition.template_id == ApprovalTemplate.id
        )
        .filter(
            ApprovalTemplate.template_code.in_(
                ["SALES_QUOTE_APPROVAL", "SALES_CONTRACT_APPROVAL"]
            )
        )
        .all()
    )
    assert len(flows) == 8
    assert {flow.tenant_id for flow in flows} == {c.id for c in companies[:2]}
    assert sum(len(flow.nodes) for flow in flows) == 22
    assert all(n.tenant_id == f.tenant_id for f in flows for n in f.nodes)
    db.expire_all()
    assert [c.status for c in companies] == [
        "active",
        "ACTIVE",
        "SUSPENDED",
        "deleted",
        "inactive",
    ]


def test_empty_boot_then_tenant_init(db_session):
    db = db_session
    assert db.query(Tenant).count() == 0
    init_approval_workflow_seeds(db)
    heads = (
        db.query(ApprovalTemplate)
        .filter(
            ApprovalTemplate.template_code.in_(
                ["SALES_QUOTE_APPROVAL", "SALES_CONTRACT_APPROVAL"]
            )
        )
        .all()
    )
    assert len(heads) == 2
    service = TenantService(db)
    org = service.create_tenant(TenantCreate(tenant_name="模拟公司"))
    result = service.init_tenant(
        org.id,
        TenantInitRequest(
            admin_username="new_org_mgr",
            admin_password=uuid4().hex,
            admin_email="org@example.invalid",
        ),
    )
    user = db.get(User, result["admin_user_id"])
    employee = db.get(Employee, user.employee_id)
    assert user.tenant_id == org.id == employee.tenant_id
    assert employee.employee_code and employee.employee_code == user.employee_no
    assert user.is_tenant_admin and not user.is_superuser
    routes = (
        db.query(ApprovalFlowDefinition)
        .filter(ApprovalFlowDefinition.template_id.in_([h.id for h in heads]))
        .all()
    )
    assert len(routes) == 4 and all(f.tenant_id == org.id for f in routes)
    nodes = (
        db.query(ApprovalNodeDefinition)
        .filter(ApprovalNodeDefinition.flow_id.in_([f.id for f in routes]))
        .all()
    )
    assert len(nodes) == 11 and all(
        n.tenant_id == org.id and n.approver_config["user_ids"] == [user.id]
        for n in nodes
    )
    init_approval_workflow_seeds(db)
    assert (
        db.query(ApprovalNodeDefinition)
        .filter(ApprovalNodeDefinition.flow_id.in_([f.id for f in routes]))
        .count()
        == 11
    )


def test_tenant_setup_uses_real_template_fields_and_preserves_isolation(db_session):
    db = db_session
    setup = TenantService(db)
    init_approval_workflow_seeds(db)
    first = setup.create_tenant(TenantCreate(tenant_name="第一家公司"))
    second = setup.create_tenant(TenantCreate(tenant_name="第二家公司"))
    template = RoleTemplate(
        template_code="TENANT_ADMIN", template_name="租户管理员", is_active=True
    )
    db.add_all(
        [
            template,
            RoleTemplate(
                tenant_id=first.id,
                template_code="LOCAL_ONLY",
                template_name="本地测试角色",
                is_active=True,
            ),
        ]
    )
    db.commit()
    for org in (first, second):
        result = setup.init_tenant(
            org.id,
            TenantInitRequest(
                admin_username=f"company_{org.id}",
                admin_password=uuid4().hex,
                admin_email=f"org{org.id}@example.invalid",
            ),
        )
        admin = db.get(User, result["admin_user_id"])
        local = (
            db.query(Role)
            .filter_by(tenant_id=org.id, source_template_id=template.id)
            .one()
        )
        assert (
            db.query(UserRole)
            .filter_by(role_id=local.id, user_id=admin.id, tenant_id=org.id)
            .count()
            == 1
        )
        assert not admin.is_superuser
    assert (
        db.query(Role).filter_by(tenant_id=second.id, role_code="LOCAL_ONLY").count()
        == 0
    )


def test_admin_added_after_scoped_boot_is_resolved_without_cross_tenant_fallback(
    db_session,
):
    from app.services.approval_engine.router import ApprovalRouterService

    db = db_session
    setup = TenantService(db)
    company = setup.create_tenant(TenantCreate(tenant_name="晚于建表配置管理员"))
    unrelated = setup.create_tenant(TenantCreate(tenant_name="另一独立公司"))
    init_approval_workflow_seeds(db)
    head = (
        db.query(ApprovalTemplate).filter_by(template_code="SALES_QUOTE_APPROVAL").one()
    )
    router = ApprovalRouterService(db)
    router.sales_tenant_id = company.id
    flow = router.select_flow(
        head.id, {"form_data": {"total_price": 100, "gross_margin": 25}}
    )
    assert flow.tenant_id == company.id and flow.nodes[0].tenant_id == company.id
    db.add(
        User(
            tenant_id=unrelated.id,
            username="other_admin",
            password_hash="invalid",
            is_tenant_admin=True,
            is_active=True,
        )
    )
    db.commit()
    assert router.resolve_approvers(flow.nodes[0], {}) == []
    admin = setup.init_tenant(
        company.id,
        TenantInitRequest(
            admin_username="org_manager",
            admin_password=uuid4().hex,
            admin_email="manager@example.invalid",
            copy_role_templates=False,
        ),
    )
    assert router.resolve_approvers(flow.nodes[0], {}) == [admin["admin_user_id"]]
