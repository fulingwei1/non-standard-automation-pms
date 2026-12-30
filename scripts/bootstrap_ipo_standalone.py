#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IPO 轻模式数据库初始化（幂等，由 deploy/ipo-standalone/scripts/bootstrap_db.sh 调用）。

步骤：建表 → 写入基线角色 → 严格模式执行迁移 → 校验模型与表结构 → 初始化管理员并绑定租户。
基线角色先于迁移写入，迁移脚本中的角色授权才能在空库上生效。

用法:
  python scripts/bootstrap_ipo_standalone.py --migrate-only
  ADMIN_PASSWORD=xxx python scripts/bootstrap_ipo_standalone.py
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

MIN_PASSWORD_LENGTH = 8


def migrate() -> None:
    """建表、预置角色、执行迁移并校验结构；任一失败即退出。"""
    from app.common.db_migration.baseline import seed_baseline_roles
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.db_migration.upgrade import _create_missing_tables, run_upgrade
    from app.common.db_migration.verify import verify_schema
    from app.models.base import get_db_session

    engine, url = get_upgrade_engine()
    created, _ = _create_missing_tables(engine)
    with get_db_session() as db:
        roles_created, _, _ = seed_baseline_roles(db)

    report = run_upgrade(engine, database_url=url, strict=True)
    print(
        f"迁移({report.dialect}): 新建表 {created + report.created_tables}，"
        f"新建角色 {roles_created}，本次应用 {len(report.applied)}，"
        f"已应用跳过 {len(report.skipped_existing)}"
    )
    for item in report.failed:
        print(f"  失败 {item['file']}: {item['error']}", file=sys.stderr)
    if report.failed:
        raise SystemExit(1)

    schema = verify_schema(engine)
    if not schema.ok:
        print(f"结构不一致: 缺表={schema.missing_tables} 缺列={schema.missing_columns}", file=sys.stderr)
        raise SystemExit(1)
    print(f"结构校验通过: {schema.model_table_count} 张模型表")


def _validate_new_password(password: Optional[str]) -> None:
    if not password or len(password) < MIN_PASSWORD_LENGTH or password.startswith("CHANGE_ME"):
        print(
            f"首次创建管理员需设置至少 {MIN_PASSWORD_LENGTH} 位的 ADMIN_PASSWORD",
            file=sys.stderr,
        )
        raise SystemExit(1)


def init_admin(username: str, password: Optional[str], tenant_code: str) -> None:
    """初始化生产基线，并把管理员绑定到租户；已有管理员的密码保持不变。"""
    from app.common.db_migration.baseline import run_production_baseline
    from app.models.base import get_db_session
    from app.models.user import User

    with get_db_session() as db:
        if not db.query(User).filter(User.username == username).first():
            _validate_new_password(password)
        report = run_production_baseline(
            db,
            tenant_code=tenant_code,
            admin_username=username,
            admin_password=password,
        )
        # 基线创建的平台超管没有租户，而 IPO 合规接口都要求租户上下文
        user = db.query(User).filter(User.username == username).one()
        if user.tenant_id is None:
            user.tenant_id = report.tenant_id
            user.is_tenant_admin = True
        state = "新建" if report.admin_created else "已存在，密码未改动"
        print(f"管理员 {username}（{state}），tenant_id={user.tenant_id}")


def main() -> int:
    parser = argparse.ArgumentParser(description="IPO 轻模式数据库初始化")
    parser.add_argument("--migrate-only", action="store_true", help="仅执行迁移与结构校验")
    args = parser.parse_args()

    migrate()
    if not args.migrate_only:
        init_admin(
            os.getenv("ADMIN_USER") or "admin",
            os.getenv("ADMIN_PASSWORD"),
            os.getenv("TENANT_CODE") or "DEFAULT",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
