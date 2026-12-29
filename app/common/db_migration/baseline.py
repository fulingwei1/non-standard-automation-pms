# -*- coding: utf-8 -*-
"""生产基线数据幂等初始化。"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.common.db_migration.baseline_roles import BASELINE_ROLES, ROLE_CATEGORIES
from app.services.project_profit_accounting.constants import DEFAULT_ALLOCATION_SCHEME
from app.services.sod_access_review.seed import seed_system_rules
from app.utils.init_approval_data import init_approval_workflow_seeds
from app.utils.init_data import init_api_permissions, init_preset_stage_templates
from app.utils.init_permissions_data import ensure_admin_permissions

logger = logging.getLogger(__name__)


@dataclass
class BaselineReport:
    tenant_id: Optional[int] = None
    roles_created: int = 0
    roles_existing: int = 0
    categories_covered: list = field(default_factory=list)
    permissions_created: int = 0
    workbench_permissions: list = field(default_factory=list)
    sod_rules_created: int = 0
    approval_summary: Dict[str, int] = field(default_factory=dict)
    stage_templates_created: int = 0
    allocation_scheme_created: bool = False
    admin_username: Optional[str] = None
    admin_created: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tenant_id": self.tenant_id,
            "roles_created": self.roles_created,
            "roles_existing": self.roles_existing,
            "categories_covered": self.categories_covered,
            "permissions_created": self.permissions_created,
            "workbench_permissions": self.workbench_permissions,
            "sod_rules_created": self.sod_rules_created,
            "approval_summary": self.approval_summary,
            "stage_templates_created": self.stage_templates_created,
            "allocation_scheme_created": self.allocation_scheme_created,
            "admin_username": self.admin_username,
            "admin_created": self.admin_created,
        }


def ensure_default_tenant(db: Session, tenant_code: str = "DEFAULT") -> Any:
    """确保默认租户存在，返回 Tenant。"""
    from app.models.tenant import Tenant, TenantPlan, TenantStatus

    tenant = db.query(Tenant).filter(Tenant.tenant_code == tenant_code).first()
    if tenant:
        return tenant
    tenant = Tenant(
        tenant_code=tenant_code,
        tenant_name="默认公司",
        status=TenantStatus.ACTIVE.value,
        plan_type=TenantPlan.ENTERPRISE.value,
        max_users=9999,
        max_roles=9999,
        max_storage_gb=100,
    )
    db.add(tenant)
    db.flush()
    return tenant


def seed_baseline_roles(db: Session) -> tuple[int, int, list]:
    """幂等写入基线角色；已存在则不覆盖用户改过的字段。"""
    from app.models.user import Role

    created = 0
    existing = 0
    for item in BASELINE_ROLES:
        role = db.query(Role).filter(Role.role_code == item["role_code"]).first()
        if role:
            # 仅回填空的 role_category，不覆盖已有分类配置
            if not role.role_category and item.get("role_category"):
                role.role_category = item["role_category"]
            existing += 1
            continue
        db.add(
            Role(
                role_code=item["role_code"],
                role_name=item["role_name"],
                description=item.get("description"),
                data_scope=item.get("data_scope", "OWN"),
                is_system=bool(item.get("is_system", False)),
                is_active=True,
                role_type=item.get("role_type", "BUSINESS"),
                scope_type=item.get("scope_type", "GLOBAL"),
                level=item.get("level", 2),
                status="ACTIVE",
                role_category=item.get("role_category"),
            )
        )
        created += 1
    db.flush()

    covered = sorted(
        {
            r.role_category
            for r in db.query(Role).filter(Role.role_category.isnot(None)).all()
            if r.role_category in ROLE_CATEGORIES
        }
    )
    return created, existing, covered


def ensure_allocation_scheme(
    db: Session, tenant_id: int, fiscal_year: Optional[int] = None
) -> bool:
    """
    若当年无分摊口径配置则写入默认科学分摊；已存在则不覆盖。
    """
    from app.models.project_profit_accounting import AllocationSchemeSetting

    year = fiscal_year or date.today().year
    row = (
        db.query(AllocationSchemeSetting)
        .filter(
            AllocationSchemeSetting.tenant_id == tenant_id,
            AllocationSchemeSetting.fiscal_year == year,
        )
        .first()
    )
    if row:
        return False
    db.add(
        AllocationSchemeSetting(
            tenant_id=tenant_id,
            fiscal_year=year,
            default_scheme=DEFAULT_ALLOCATION_SCHEME,
            remark="生产基线初始化默认口径（STANDARD_SCIENTIFIC）",
        )
    )
    db.flush()
    return True


def ensure_admin_account(
    db: Session,
    *,
    username: Optional[str] = None,
    password: Optional[str] = None,
    tenant_id: Optional[int] = None,
    force_password_change: bool = False,
) -> tuple[str, bool]:
    """
    幂等确保管理员账号。

    - 已存在用户：不覆盖密码（除非显式传入 ADMIN_PASSWORD 且 FORCE_ADMIN_PASSWORD）
    - 新用户：使用环境变量或默认开发口令
    - force_password_change / 默认弱口令：标记 must_change_password（不破坏已有测试默认 False）
    """
    from app.core import security
    from app.models.organization import Employee
    from app.models.user import Role, User, UserRole

    username = username or os.getenv("ADMIN_USERNAME", "admin")
    password = password or os.getenv("ADMIN_PASSWORD", "admin123")
    force_password = os.getenv("FORCE_ADMIN_PASSWORD", "").lower() in {"1", "true", "yes"}
    env_force_change = os.getenv("FORCE_PASSWORD_CHANGE", "").lower() in {
        "1",
        "true",
        "yes",
    }
    weak_defaults = {"admin", "admin123", "password", "123456", "12345678"}
    # 开发/测试默认 False，避免破坏既有断言；生产可用 --force-password-change
    # 或 FORCE_PASSWORD_CHANGE=1；非 DEBUG 且仍用弱默认口令时自动标示。
    debug_mode = os.getenv("DEBUG", "").lower() in {"1", "true", "yes"}
    should_force_change = bool(
        force_password_change
        or env_force_change
        or (not debug_mode and password.lower() in weak_defaults)
    )
    if password.lower() in weak_defaults and not should_force_change:
        logger.warning(
            "管理员使用弱默认口令；生产请加 --force-password-change 或更换强密码"
        )

    admin_role = db.query(Role).filter(Role.role_code == "ADMIN").first()
    if not admin_role:
        raise RuntimeError("ADMIN 角色不存在，请先执行角色种子")

    user = db.query(User).filter(User.username == username).first()
    created = False
    if not user:
        employee = db.query(Employee).filter(Employee.employee_code == "E0001").first()
        if not employee:
            employee = Employee(
                tenant_id=None,
                employee_code="E0001",
                name="系统管理员",
                department="IT",
                role="系统管理员",
                is_active=True,
                employment_status="active",
            )
            db.add(employee)
            db.flush()
        user = User(
            tenant_id=None,
            username=username,
            employee_id=employee.id,
            password_hash=security.get_password_hash(password),
            real_name="系统管理员",
            employee_no="E0001",
            department="IT",
            position="系统管理员",
            is_active=True,
            is_superuser=True,
            auth_type="password",
            must_change_password=should_force_change,
        )
        db.add(user)
        db.flush()
        created = True
    elif force_password:
        user.password_hash = security.get_password_hash(password)
        user.is_superuser = True
        user.is_active = True
        if should_force_change:
            user.must_change_password = True
    elif force_password_change or env_force_change:
        # 不改密码，仅标示下次登录强制改密
        user.must_change_password = True

    mapping = (
        db.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role_id == admin_role.id)
        .first()
    )
    if not mapping:
        db.add(UserRole(tenant_id=user.tenant_id, user_id=user.id, role_id=admin_role.id))
    db.flush()
    return username, created


def run_production_baseline(
    db: Session,
    *,
    tenant_code: str = "DEFAULT",
    admin_username: Optional[str] = None,
    admin_password: Optional[str] = None,
    force_password_change: bool = False,
) -> BaselineReport:
    """按序幂等初始化生产基线数据。"""
    report = BaselineReport()

    tenant = ensure_default_tenant(db, tenant_code=tenant_code)
    report.tenant_id = tenant.id

    created, existing, covered = seed_baseline_roles(db)
    report.roles_created = created
    report.roles_existing = existing
    report.categories_covered = covered

    # 管理员先于审批种子，便于租户作用域审批流绑定审批人
    username, admin_created = ensure_admin_account(
        db,
        username=admin_username,
        password=admin_password,
        tenant_id=tenant.id,
        force_password_change=force_password_change,
    )
    report.admin_username = username
    report.admin_created = admin_created

    perm_created = init_api_permissions(db)
    report.permissions_created = perm_created
    ensure_admin_permissions(db)

    from app.models.user import ApiPermission

    wb = (
        db.query(ApiPermission.perm_code)
        .filter(ApiPermission.perm_code.like("workbench:%"))
        .all()
    )
    report.workbench_permissions = sorted({row[0] for row in wb})

    report.sod_rules_created = seed_system_rules(db, tenant_id=None)
    report.approval_summary = init_approval_workflow_seeds(db)
    templates = init_preset_stage_templates(db)
    report.stage_templates_created = len(templates)

    report.allocation_scheme_created = ensure_allocation_scheme(db, tenant.id)

    db.commit()
    return report
