# -*- coding: utf-8 -*-
"""多角色全链路 E2E 辅助：账号准备、登录、权限断言。"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import get_password_hash
from app.models.tenant import Tenant
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole

API = "/api/v1"

# 核心联调角色：管理员 / 高管 / 销售 / PM / 研发 / 采购 / 财务 / HR
PERSONAS: Dict[str, Dict[str, Any]] = {
    "admin": {
        "username": "e2e_admin",
        "password": "E2eAdmin#123",
        "real_name": "E2E管理员",
        "role_codes": ["ADMIN"],
        "is_superuser": True,
        "workbenches": ("pm", "engineer", "executive"),
        "home_hint": "/workstation/management",
    },
    "executive": {
        "username": "e2e_gm",
        "password": "E2eGm#123",
        "real_name": "E2E总经理",
        "role_codes": ["GM"],
        "workbenches": ("executive",),
        "deny_workbenches": ("pm", "engineer"),
    },
    "sales": {
        "username": "e2e_sales",
        "password": "E2eSales#123",
        "real_name": "E2E销售经理",
        "role_codes": ["SALES_DIR"],
        "workbenches": (),
        "deny_workbenches": ("pm", "engineer", "executive"),
    },
    "pm": {
        "username": "e2e_pm",
        "password": "E2ePm#123",
        "real_name": "E2E项目经理",
        "role_codes": ["PM"],
        "workbenches": ("pm",),
        "deny_workbenches": ("executive",),
    },
    "engineer": {
        "username": "e2e_eng",
        "password": "E2eEng#123",
        "real_name": "E2E研发工程师",
        "role_codes": ["ENGINEER"],
        "workbenches": ("engineer",),
        "deny_workbenches": ("pm", "executive"),
    },
    "procurement": {
        "username": "e2e_pu",
        "password": "E2ePu#123",
        "real_name": "E2E采购专员",
        "role_codes": ["PU"],
        "workbenches": (),
        "deny_workbenches": ("pm", "engineer", "executive"),
    },
    "finance": {
        "username": "e2e_fi",
        "password": "E2eFi#123",
        "real_name": "E2E财务经理",
        "role_codes": ["FINANCE_MANAGER"],
        "workbenches": (),
        "deny_workbenches": ("pm", "engineer", "executive"),
    },
    "hr": {
        "username": "e2e_hr",
        "password": "E2eHr#123",
        "real_name": "E2E人事经理",
        "role_codes": ["HR_MGR"],
        "workbenches": (),
        "deny_workbenches": ("pm", "engineer", "executive"),
    },
}

WORKBENCH_PATHS = {
    "pm": f"{API}/role-workbench/pm/projects",
    "engineer": f"{API}/role-workbench/engineer/inbox",
    "executive": f"{API}/role-workbench/executive/overview",
}


def ensure_default_tenant(db: Session) -> Tenant:
    tenant = db.query(Tenant).order_by(Tenant.id.asc()).first()
    if tenant:
        return tenant
    tenant = Tenant(tenant_code="DEFAULT", tenant_name="E2E默认租户", status="ACTIVE")
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def ensure_role(db: Session, role_code: str, role_name: Optional[str] = None) -> Role:
    role = db.query(Role).filter(Role.role_code == role_code).first()
    if role:
        return role
    role = Role(
        role_code=role_code,
        role_name=role_name or role_code,
        description=f"{role_code}（E2E）",
        is_system=True,
        is_active=True,
        status="ACTIVE",
    )
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


def ensure_permission(db: Session, perm_code: str) -> ApiPermission:
    perm = db.query(ApiPermission).filter(ApiPermission.perm_code == perm_code).first()
    if perm:
        return perm
    module, _, action = perm_code.partition(":")
    perm = ApiPermission(
        perm_code=perm_code,
        perm_name=perm_code,
        module=(module or "E2E").upper(),
        action=(action or "READ").upper(),
        permission_type="API",
        is_active=True,
        is_system=True,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)
    return perm


def grant_role_permissions(
    db: Session, role: Role, perm_codes: Sequence[str]
) -> None:
    changed = False
    for code in perm_codes:
        perm = ensure_permission(db, code)
        exists = (
            db.query(RoleApiPermission)
            .filter(
                RoleApiPermission.role_id == role.id,
                RoleApiPermission.permission_id == perm.id,
            )
            .first()
        )
        if not exists:
            db.add(RoleApiPermission(role_id=role.id, permission_id=perm.id))
            changed = True
    if changed:
        db.commit()


def assign_roles(db: Session, user: User, roles: Iterable[Role]) -> None:
    for role in roles:
        exists = (
            db.query(UserRole)
            .filter(UserRole.user_id == user.id, UserRole.role_id == role.id)
            .first()
        )
        if not exists:
            db.add(
                UserRole(
                    user_id=user.id,
                    role_id=role.id,
                    tenant_id=user.tenant_id,
                )
            )
    db.commit()


def ensure_persona_user(db: Session, key: str) -> User:
    """创建或复用联调角色账号，并绑定生产角色码。"""
    spec = PERSONAS[key]
    tenant = ensure_default_tenant(db)
    user = db.query(User).filter(User.username == spec["username"]).first()
    if not user:
        user = User(
            username=spec["username"],
            password_hash=get_password_hash(spec["password"]),
            real_name=spec["real_name"],
            department="E2E",
            tenant_id=tenant.id,
            is_active=True,
            is_superuser=bool(spec.get("is_superuser", False)),
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        user.password_hash = get_password_hash(spec["password"])
        user.is_active = True
        user.tenant_id = tenant.id
        user.is_superuser = bool(spec.get("is_superuser", False))
        user.real_name = spec["real_name"]
        db.commit()
        db.refresh(user)

    roles = [ensure_role(db, code) for code in spec["role_codes"]]
    # 关键权限兜底：保证联调账号能调用对应写接口（即使基线映射尚未刷到测试库）
    if key == "hr":
        grant_role_permissions(
            db,
            roles[0],
            [
                "performance:loop:config",
                "performance:goal:read",
                "performance:goal:write",
                "performance:coaching:read",
                "performance:coaching:write",
                "performance:distribution:manage",
                "performance:interview:read",
                "performance:interview:write",
                "performance:pip:manage",
                "hr:read",
            ],
        )
    if key == "pm":
        grant_role_permissions(
            db,
            roles[0],
            [
                "workbench:pm",
                "project:read",
                "project:create",
                "project:update",
                "bom:read",
                "bom:approve",
            ],
        )
    if key == "engineer":
        grant_role_permissions(db, roles[0], ["workbench:engineer", "project:read"])
    if key == "executive":
        grant_role_permissions(
            db,
            roles[0],
            ["workbench:executive", "performance:loop:config", "project:read"],
        )
    if key == "admin":
        grant_role_permissions(
            db,
            roles[0],
            ["user:update", "user:read", "role:read", "role:assign", "role:update"],
        )
    if key == "finance":
        grant_role_permissions(
            db,
            roles[0],
            ["finance:read", "finance:view", "cost:read", "project:read"],
        )
    assign_roles(db, user, roles)
    return user


def login(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        f"{API}/auth/login",
        data={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"login failed for {username}: {resp.text}"
    token = resp.json().get("access_token")
    assert token, f"missing access_token for {username}: {resp.text}"
    return token


def auth_headers(token: str) -> Dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_me(client: TestClient, token: str) -> Dict[str, Any]:
    resp = client.get(f"{API}/auth/me", headers=auth_headers(token))
    assert resp.status_code == 200, resp.text
    return resp.json()


def role_codes_from_me(me: Dict[str, Any]) -> List[str]:
    codes: List[str] = []
    for item in me.get("roles") or []:
        if isinstance(item, dict):
            code = item.get("role_code") or item.get("code")
        else:
            code = item
        if code:
            codes.append(str(code))
    return codes


def unique_code(prefix: str = "E2E") -> str:
    return f"{prefix}{uuid4().hex[:8].upper()}"


def ensure_project(db: Session, *, tenant_id: int, owner_id: int) -> Any:
    """创建最小可用项目，满足 BOM/门禁外键。"""
    from app.models.project import Customer, Project

    customer = db.query(Customer).order_by(Customer.id.asc()).first()
    if not customer:
        customer = Customer(
            customer_code=unique_code("CUST"),
            customer_name="E2E客户",
            tenant_id=tenant_id,
            status="ACTIVE",
        )
        db.add(customer)
        db.flush()

    project = Project(
        tenant_id=tenant_id,
        project_code=unique_code("PJ"),
        project_name="E2E IPO 项目",
        customer_id=customer.id,
        customer_name=customer.customer_name,
        stage="S1",
        status="ST01",
        health="H1",
        pm_id=owner_id,
        created_by=owner_id,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def ensure_vendor(db: Session, *, tenant_id: int) -> Any:
    """创建最小供应商，满足 AVL 外键。"""
    from app.models.vendor import Vendor

    vendor = Vendor(
        tenant_id=tenant_id,
        supplier_code=unique_code("VN"),
        supplier_name="E2E供应商",
        vendor_type="MATERIAL",
        status="ACTIVE",
    )
    db.add(vendor)
    db.commit()
    db.refresh(vendor)
    return vendor


def ensure_extra_users(db: Session, tenant_id: int, count: int) -> List[User]:
    """创建强制分布大样本所需的附加用户。"""
    users: List[User] = []
    for idx in range(count):
        marker = uuid4().hex[:6]
        user = User(
            username=f"e2e_cal_{marker}_{idx}",
            password_hash=get_password_hash("E2eCal#123"),
            real_name=f"校准样本{idx}",
            department="E2E",
            tenant_id=tenant_id,
            is_active=True,
            is_superuser=False,
        )
        db.add(user)
        users.append(user)
    db.commit()
    for user in users:
        db.refresh(user)
    return users


def detail_error_code(payload: Any) -> Optional[str]:
    """从 FastAPI / 统一异常包装中提取 error_code / FEATURE_DISABLED。"""
    if not isinstance(payload, dict):
        return None
    if payload.get("error_code"):
        return payload.get("error_code")
    # 业务码 FEATURE_DISABLED 优先于外层 HTTP_ERROR
    if payload.get("code") and payload.get("code") != "HTTP_ERROR":
        return payload.get("code")
    detail = payload.get("detail")
    if isinstance(detail, dict):
        nested = detail_error_code(detail)
        if nested:
            return nested
        return detail.get("error_code") or detail.get("code")
    if isinstance(detail, str):
        return detail
    if payload.get("code") == "HTTP_ERROR":
        return None
    return payload.get("code")


def assert_feature_disabled(resp) -> None:
    assert resp.status_code == 409, resp.text
    body = resp.json()
    code = detail_error_code(body)
    assert code == "FEATURE_DISABLED", body
