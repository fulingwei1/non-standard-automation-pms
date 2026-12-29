#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模型-数据库一致性校验。

比对 Base.metadata.tables 与实际库表/关键列；缺表或缺列返回非零退出码。

用法:
  python scripts/verify_db_schema.py
  python scripts/verify_db_schema.py --database-url sqlite:///./data/app.db
  python scripts/verify_db_schema.py --check-extra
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
    parser = argparse.ArgumentParser(description="校验模型与数据库结构一致性")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    parser.add_argument(
        "--check-extra",
        action="store_true",
        help="将多余表也视为失败（默认仅警告）",
    )
    parser.add_argument("--json", action="store_true", help="以 JSON 输出报告")
    args = parser.parse_args()

    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.common.db_migration.verify import verify_schema

    engine, url = get_upgrade_engine(args.database_url)
    report = verify_schema(engine, check_extra=args.check_extra)
    payload = report.to_dict()
    payload["database_url"] = url.split("@")[-1] if "@" in url else url

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"模型表数: {payload['model_table_count']}")
        print(f"数据库表数: {payload['db_table_count']}")
        print(f"缺表: {payload['missing_table_count']}")
        for name in payload["missing_tables"][:30]:
            print(f"  - {name}")
        if payload["missing_table_count"] > 30:
            print(f"  ... 另有 {payload['missing_table_count'] - 30} 张")
        print(f"缺列表数: {payload['missing_column_table_count']}")
        for table, cols in list(payload["missing_columns"].items())[:20]:
            print(f"  - {table}: {', '.join(cols)}")
        if payload["extra_tables"]:
            print(f"多余表(忽略系统表后): {len(payload['extra_tables'])}")
            for name in payload["extra_tables"][:20]:
                print(f"  ~ {name}")
        print("结果:", "OK" if payload["ok"] else "FAILED")

    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
