# -*- coding: utf-8 -*-
"""安全回归：权限缺口 / IDOR / 敏感字段门禁（本批次修复）。

不修改 tests/conftest.py；复用既有 client/db_session fixtures。
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.models.bonus import BonusAllocationSheet
from app.models.culture_wall import CultureWallContent
from app.models.user import ApiPermission, Role, RoleApiPermission, User, UserRole


def _headers(user: User) -> dict[str, str]:
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def _ensure_permission(db: Session, code: str, name: str) -> ApiPermission:
    permission = db.query(ApiPermission).filter(ApiPermission.perm_code == code).first()
    if permission:
        return permission
    permission = ApiPermission(
        perm_code=code,
        perm_name=name,
        module=code.split(":", 1)[0],
        action=code.split(":", 1)[1] if ":" in code else "read",
        permission_type="API",
        is_system=True,
        is_active=True,
    )
    db.add(permission)
    db.flush()
    return permission


def _create_user(
    db: Session,
    username: str,
    *,
    permissions: list[ApiPermission] | None = None,
    is_tenant_admin: bool = False,
) -> User:
    user = User(
        username=username,
        password_hash="not-used",
        auth_type="password",
        real_name=f"安全测试-{username}",
        is_active=True,
        is_superuser=False,
        is_tenant_admin=is_tenant_admin,
        tenant_id=1,
    )
    db.add(user)
    db.flush()

    if permissions:
        role = Role(
            role_code=f"SEC_ROLE_{username.upper()[:24]}",
            role_name=f"安全测试角色-{username}",
            is_active=True,
            tenant_id=1,
        )
        db.add(role)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=role.id))
        for permission in permissions:
            db.add(RoleApiPermission(role_id=role.id, permission_id=permission.id))
    db.flush()
    return user


def test_bonus_allocation_download_requires_bonus_read(
    client: TestClient, db_session: Session
):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_bonus_dl_{suffix}")
    sheet = BonusAllocationSheet(
        sheet_code=f"SHEET-{suffix}",
        sheet_name="安全测试分配表",
        file_path=f"bonus/{suffix}.xlsx",
        file_name=f"{suffix}.xlsx",
        status="UPLOADED",
        uploaded_by=user.id,
        tenant_id=1,
    )
    db_session.add(sheet)
    db_session.commit()

    response = client.get(
        f"{settings.API_V1_PREFIX}/allocation-sheets/{sheet.id}/download",
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_bonus_calculation_requires_bonus_manage(client: TestClient, db_session: Session):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_bonus_calc_{suffix}")
    db_session.commit()

    response = client.post(
        f"{settings.API_V1_PREFIX}/bonus/calculation/calculate/performance",
        json={"period_id": 1},
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_production_workshops_require_production_permission(
    client: TestClient, db_session: Session
):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_prod_{suffix}")
    db_session.commit()
    headers = _headers(user)
    base = settings.API_V1_PREFIX

    for method, path in (
        ("get", f"{base}/production/workshops"),
        ("post", f"{base}/production/workshops"),
        ("get", f"{base}/production/work-orders"),
    ):
        if method == "get":
            response = client.get(path, headers=headers)
        else:
            response = client.post(
                path,
                json={
                    "workshop_code": f"WS-{suffix}",
                    "workshop_name": "无权车间",
                    "workshop_type": "OTHER",
                },
                headers=headers,
            )
        assert response.status_code == 403, f"{method.upper()} {path}: {response.text}"


def test_department_timesheet_requires_timesheet_read(
    client: TestClient, db_session: Session
):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_dept_{suffix}")
    db_session.commit()

    response = client.get(
        f"{settings.API_V1_PREFIX}/departments/1/timesheet",
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_scheduler_config_list_requires_admin(client: TestClient, db_session: Session):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_sched_{suffix}")
    db_session.commit()

    response = client.get(
        f"{settings.API_V1_PREFIX}/scheduler/configs",
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_culture_wall_update_forbidden_for_non_author(
    client: TestClient, db_session: Session
):
    suffix = uuid.uuid4().hex[:8]
    author = _create_user(db_session, f"sec_cw_author_{suffix}")
    other = _create_user(db_session, f"sec_cw_other_{suffix}")
    content = CultureWallContent(
        content_type="ANNOUNCEMENT",
        title=f"安全测试内容-{suffix}",
        content="body",
        is_published=False,
        created_by=author.id,
        tenant_id=1,
    )
    db_session.add(content)
    db_session.commit()

    response = client.put(
        f"{settings.API_V1_PREFIX}/culture-wall/contents/{content.id}",
        json={"title": "劫持修改"},
        headers=_headers(other),
    )
    assert response.status_code == 403, response.text


def test_culture_wall_config_write_requires_admin(client: TestClient, db_session: Session):
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_cw_cfg_{suffix}")
    db_session.commit()

    response = client.post(
        f"{settings.API_V1_PREFIX}/culture-wall-config/",
        json={
            "config_name": f"非法配置-{suffix}",
            "description": "should fail",
            "is_enabled": True,
            "is_default": False,
        },
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_issue_template_mutation_requires_issue_update(
    client: TestClient, db_session: Session
):
    suffix = uuid.uuid4().hex[:8]
    read_only = _ensure_permission(db_session, "issue:read", "查看问题")
    user = _create_user(db_session, f"sec_issue_tpl_{suffix}", permissions=[read_only])
    db_session.commit()

    response = client.post(
        f"{settings.API_V1_PREFIX}/issue-templates/",
        json={
            "template_name": f"无权模板-{suffix}",
            "category": "QUALITY",
            "issue_type": "BUG",
            "title_template": "标题",
        },
        headers=_headers(user),
    )
    assert response.status_code == 403, response.text


def test_project_list_include_cost_masked_without_cost_read(
    client: TestClient, db_session: Session
):
    """无权 cost:read 时 include_cost 不得返回成本摘要。"""
    suffix = uuid.uuid4().hex[:8]
    user = _create_user(db_session, f"sec_cost_list_{suffix}")
    db_session.commit()

    response = client.get(
        f"{settings.API_V1_PREFIX}/projects/",
        params={"include_cost": True, "page": 1, "page_size": 5},
        headers=_headers(user),
    )
    # 登录用户可读项目列表；关键是成本字段被门禁
    assert response.status_code in (200, 403), response.text
    if response.status_code != 200:
        return

    body = response.json()
    items = body.get("items") or body.get("data", {}).get("items") or []
    for item in items:
        assert item.get("cost_summary") in (None, {}), item
