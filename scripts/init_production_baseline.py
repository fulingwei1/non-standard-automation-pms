#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键幂等生产基线初始化。

确保干净库在升级后具备：
- 9 大类岗位角色与权限（含 workbench:*）
- 默认公司/租户参数
- 默认费用分摊口径（STANDARD_SCIENTIFIC，可切换 SIMPLE_REVENUE）
- 基础审批流与 SOD 互斥规则
- 管理员账号

重复执行幂等：不覆盖用户已改过的线上配置（角色字段、分摊口径、管理员密码）。

用法:
  python scripts/init_production_baseline.py
  python scripts/init_production_baseline.py --with-upgrade
  ADMIN_PASSWORD=xxx python scripts/init_production_baseline.py
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("DEBUG", "true")
os.environ.setdefault("ENABLE_SCHEDULER", "false")


def main() -> int:
    parser = argparse.ArgumentParser(description="幂等生产基线数据初始化")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    parser.add_argument(
        "--with-upgrade",
        action="store_true",
        help="初始化前先执行 db_upgrade（建表+迁移）",
    )
    parser.add_argument("--tenant-code", default="DEFAULT", help="默认租户编码")
    parser.add_argument("--admin-username", default=None, help="管理员用户名")
    parser.add_argument("--admin-password", default=None, help="新管理员密码（仅新建时）")
    parser.add_argument(
        "--force-password-change",
        action="store_true",
        help="标记管理员 must_change_password（首次登录强制改密）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    args = parser.parse_args()

    from app.common.db_migration.baseline import run_production_baseline
    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.models.base import get_db_session, reset_engine

    engine, url = get_upgrade_engine(args.database_url)

    if args.with_upgrade:
        from app.common.db_migration.upgrade import run_upgrade

        upgrade_report = run_upgrade(engine, database_url=url)
        if not upgrade_report.to_dict()["ok"]:
            print("升级失败，中止初始化", file=sys.stderr)
            print(json.dumps(upgrade_report.to_dict(), ensure_ascii=False, indent=2))
            return 1

    # 使用项目会话工厂，保证与 ORM 事件一致
    reset_engine()
    get_upgrade_engine(url)

    with get_db_session() as db:
        report = run_production_baseline(
            db,
            tenant_code=args.tenant_code,
            admin_username=args.admin_username,
            admin_password=args.admin_password,
            force_password_change=args.force_password_change,
        )

    payload = report.to_dict()
    payload["database_url"] = url.split("@")[-1] if "@" in url else url

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"租户 ID: {payload['tenant_id']}")
        print(
            f"角色: 新建 {payload['roles_created']} / 已存在 {payload['roles_existing']}"
        )
        print(f"已覆盖岗位类别: {', '.join(payload['categories_covered'])}")
        print(f"新建权限: {payload['permissions_created']}")
        print(f"工作台权限: {', '.join(payload['workbench_permissions'])}")
        print(f"SOD 新建规则: {payload['sod_rules_created']}")
        print(f"审批种子: {payload['approval_summary']}")
        print(f"阶段模板新建: {payload['stage_templates_created']}")
        print(f"分摊口径新建: {payload['allocation_scheme_created']}")
        print(
            f"管理员: {payload['admin_username']} "
            f"({'新建' if payload['admin_created'] else '已存在'})"
        )
        print("结果: OK")

    missing_cats = {"sales", "project", "engineering", "production", "procurement",
                    "quality", "warehouse", "management", "service"} - set(
        payload["categories_covered"]
    )
    if missing_cats:
        print(f"警告: 未覆盖岗位类别 {sorted(missing_cats)}", file=sys.stderr)
        return 1
    expected_wb = {"workbench:pm", "workbench:engineer", "workbench:executive"}
    if not expected_wb.issubset(set(payload["workbench_permissions"])):
        print("警告: 缺少工作台权限", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
