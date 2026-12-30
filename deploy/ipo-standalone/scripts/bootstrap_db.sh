#!/usr/bin/env bash
# 首次冷启动后：执行 PostgreSQL 升级 + 创建/重置管理员（带租户）
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${ROOT_DIR}/.env"
ADMIN_USER="${ADMIN_USER:-admin}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-admin123}"
TENANT_CODE="${TENANT_CODE:-IPO_DEMO}"
TENANT_NAME="${TENANT_NAME:-IPO Demo Tenant}"

cd "${ROOT_DIR}"

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "缺少 ${ENV_FILE}"
  exit 1
fi

# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_load_env.sh"
# shellcheck disable=SC1091
source "${ROOT_DIR}/scripts/_compose.sh"

echo "==> 运行 PostgreSQL 一键升级（strict）"
compose exec -T backend python - <<'PY'
from app.common.db_migration.upgrade import run_upgrade
from app.common.db_migration.engine_utils import get_upgrade_engine
import json

engine, url = get_upgrade_engine()
report = run_upgrade(engine, database_url=url, strict=True)
payload = report.to_dict()
print(json.dumps({
    "ok": payload["ok"],
    "dialect": payload["dialect"],
    "created_tables": payload["created_tables"],
    "model_table_count": payload["model_table_count"],
    "applied_count": payload["applied_count"],
    "failed_count": len(payload["failed"]),
    "failed": payload["failed"][:10],
}, ensure_ascii=False, indent=2))
if not payload["ok"]:
    raise SystemExit(1)
PY

echo "==> 创建/重置管理员 ${ADMIN_USER}（租户 ${TENANT_CODE}）"
compose exec -T backend env \
  ADMIN_USER="${ADMIN_USER}" \
  ADMIN_PASSWORD="${ADMIN_PASSWORD}" \
  TENANT_CODE="${TENANT_CODE}" \
  TENANT_NAME="${TENANT_NAME}" \
  python - <<'PY'
import os
from sqlalchemy import text
from app.models.base import SessionLocal
from app.models.user import User, Role, UserRole
from app.core import security

admin_user = os.environ["ADMIN_USER"]
admin_password = os.environ["ADMIN_PASSWORD"]
tenant_code = os.environ["TENANT_CODE"]
tenant_name = os.environ["TENANT_NAME"]

db = SessionLocal()
try:
    tenant_id = db.execute(
        text("SELECT id FROM tenants WHERE tenant_code=:c"), {"c": tenant_code}
    ).scalar()
    if not tenant_id:
        db.execute(
            text(
                """
                INSERT INTO tenants (
                  tenant_code, tenant_name, status, plan_type,
                  max_users, max_roles, max_storage_gb, created_at, updated_at
                ) VALUES (
                  :c, :n, 'ACTIVE', 'ENTERPRISE', 100, 50, 100, NOW(), NOW()
                )
                """
            ),
            {"c": tenant_code, "n": tenant_name},
        )
        db.commit()
        tenant_id = db.execute(
            text("SELECT id FROM tenants WHERE tenant_code=:c"), {"c": tenant_code}
        ).scalar()

    role = db.query(Role).filter(Role.role_code == "ADMIN").first()
    if not role:
        role = Role(
            role_code="ADMIN",
            role_name="系统管理员",
            description="系统最高权限",
            data_scope="ALL",
            is_system=True,
            is_active=True,
            status="ACTIVE",
            role_type="SYSTEM",
            scope_type="GLOBAL",
            level=0,
        )
        db.add(role)
        db.flush()

    user = db.query(User).filter(User.username == admin_user).first()
    password_hash = security.get_password_hash(admin_password)
    if user:
        user.password_hash = password_hash
        user.is_superuser = True
        user.is_active = True
        user.tenant_id = tenant_id
        user.is_tenant_admin = True
        user.must_change_password = False
        if getattr(user, "solution_credits", None) is None:
            user.solution_credits = 0
    else:
        user = User(
            username=admin_user,
            password_hash=password_hash,
            real_name="Admin",
            email=f"{admin_user}@example.com",
            is_active=True,
            is_superuser=True,
            tenant_id=tenant_id,
            is_tenant_admin=True,
            auth_type="LOCAL",
            must_change_password=False,
            solution_credits=0,
        )
        db.add(user)
        db.flush()

    linked = (
        db.query(UserRole)
        .filter(UserRole.user_id == user.id, UserRole.role_id == role.id)
        .first()
    )
    if not linked:
        db.add(UserRole(user_id=user.id, role_id=role.id))
    db.commit()
    print(f"admin_ready user_id={user.id} tenant_id={tenant_id}")
finally:
    db.close()
PY

echo "==> bootstrap 完成"
