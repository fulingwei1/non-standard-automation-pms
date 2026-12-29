"""测试里解析公司租户：系统超管 tenant_id 为空时落到默认公司。"""

from app.models.tenant import Tenant


def resolve_company_tenant_id(db, user=None):
    if user is not None and getattr(user, "tenant_id", None):
        return user.tenant_id
    tenant = db.query(Tenant).order_by(Tenant.id.asc()).first()
    assert tenant is not None
    return tenant.id


def ensure_company_admin(db, username="company_admin"):
    """创建本公司租户管理员，并赋予 ALL 数据范围。系统超管不能代替公司账号。"""
    from app.core.security import get_password_hash
    from app.models.user import Role, User, UserRole

    tenant_id = resolve_company_tenant_id(db)
    user = db.query(User).filter_by(username=username).first()
    if user is None:
        user = User(
            username=username,
            password_hash=get_password_hash("admin123"),
            real_name="公司管理员",
            is_active=True,
            is_superuser=False,
            is_tenant_admin=True,
            tenant_id=tenant_id,
        )
        db.add(user)
        db.flush()
    else:
        user.tenant_id = tenant_id
        user.is_superuser = False
        user.is_tenant_admin = True
        user.is_active = True

    role = db.query(Role).filter_by(role_code="TEST_COMPANY_ADMIN").first()
    if role is None:
        role = Role(
            role_code="TEST_COMPANY_ADMIN",
            role_name="测试公司管理员",
            data_scope="ALL",
            tenant_id=tenant_id,
            is_active=True,
        )
        db.add(role)
        db.flush()
    else:
        role.data_scope = "ALL"
        role.tenant_id = tenant_id

    linked = (
        db.query(UserRole)
        .filter_by(user_id=user.id, role_id=role.id)
        .first()
    )
    if linked is None:
        db.add(UserRole(user_id=user.id, role_id=role.id, tenant_id=tenant_id))
    db.commit()
    db.refresh(user)
    return user
