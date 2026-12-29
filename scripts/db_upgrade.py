#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键幂等数据库升级。

用法:
  python scripts/db_upgrade.py
  python scripts/db_upgrade.py --database-url sqlite:///./data/app.db
  python scripts/db_upgrade.py --dry-run
  python scripts/db_upgrade.py --include-seeds --allow-destructive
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
    parser = argparse.ArgumentParser(description="幂等一键数据库升级")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    parser.add_argument("--include-seeds", action="store_true", help="同时执行 *seed* SQL")
    parser.add_argument(
        "--allow-destructive",
        action="store_true",
        help="允许执行 drop/cleanup 类脚本",
    )
    parser.add_argument("--dry-run", action="store_true", help="仅列出将执行的迁移")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="将遗留 SQL 硬错误视为失败（默认尽力执行，由 verify_db_schema 做硬门禁）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    args = parser.parse_args()

    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.db_migration.upgrade import run_upgrade

    engine, url = get_upgrade_engine(args.database_url)
    report = run_upgrade(
        engine,
        database_url=url,
        include_seeds=args.include_seeds,
        allow_destructive=args.allow_destructive,
        dry_run=args.dry_run,
        strict=args.strict,
        stop_on_error=args.strict,
    )
    payload = report.to_dict()
    payload["database_url"] = url.split("@")[-1] if "@" in url else url

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"方言: {payload['dialect']}")
        print(f"模型表数: {payload['model_table_count']}")
        print(f"新建表: {payload['created_tables']}")
        print(f"本次应用迁移: {payload['applied_count']}")
        for name in payload["applied"][:20]:
            print(f"  + {name}")
        if payload["applied_count"] > 20:
            print(f"  ... 另有 {payload['applied_count'] - 20} 个")
        print(f"已跳过(历史已应用): {payload['skipped_existing_count']}")
        print(f"忽略语句数: {payload['skipped_statements']}")
        if payload.get("warnings"):
            print(f"SQL 告警文件: {len(payload['warnings'])}")
            for item in payload["warnings"][:10]:
                print(f"  ~ {item['file']}: {item['error'][:160]}")
        if payload["failed"]:
            print("失败:")
            for item in payload["failed"]:
                print(f"  ! {item['file']}: {item['error']}")
        print("结果:", "OK" if payload["ok"] else "FAILED")
        if payload["ok"] and not args.dry_run:
            print("建议接着执行: python3 scripts/verify_db_schema.py")

    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
