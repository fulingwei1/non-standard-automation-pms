#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
审计日志防篡改归档与验真。

用法:
  python scripts/archive_audit_logs.py --month 2026-03
  python scripts/archive_audit_logs.py --start 2026-03-01 --end 2026-03-31
  python scripts/archive_audit_logs.py --verify data/audit_archives/audit_...
  python scripts/archive_audit_logs.py --month 2026-03 --purge-archived --confirm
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
    parser = argparse.ArgumentParser(description="审计日志归档 / 验真")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--output-dir", default="data/audit_archives")
    parser.add_argument("--month", default=None, help="YYYY-MM")
    parser.add_argument("--start", default=None, help="起始日期 YYYY-MM-DD")
    parser.add_argument("--end", default=None, help="结束日期 YYYY-MM-DD")
    parser.add_argument("--verify", default=None, help="验真已有归档目录")
    parser.add_argument(
        "--purge-archived",
        action="store_true",
        help="归档成功后删除线上窗口内数据（危险）",
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="与 --purge-archived 联用，确认删除",
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    from app.common.ops.audit_archive import archive_audit_logs, verify_audit_archive

    if args.verify:
        result = verify_audit_archive(args.verify)
        payload = result.to_dict()
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"状态: {payload['status']}")
            print(f"信息: {payload['message']}")
            print("结果:", "PASS" if payload["ok"] else "TAMPERED/FAIL")
        return 0 if result.ok else 1

    from app.common.db_migration.engine_utils import get_upgrade_engine
    from app.models.base import get_db_session, reset_engine

    engine, url = get_upgrade_engine(args.database_url)
    reset_engine()
    get_upgrade_engine(url)

    with get_db_session() as db:
        result = archive_audit_logs(
            db,
            output_root=args.output_dir,
            start=args.start,
            end=args.end,
            year_month=args.month,
            purge_archived=args.purge_archived,
            confirm_purge=args.confirm,
        )

    payload = result.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"归档目录: {payload['archive_dir']}")
        print(f"状态: {payload['status']}")
        print(f"信息: {payload['message']}")
        if payload.get("purged_counts"):
            print(f"已 purge: {payload['purged_counts']}")
        print("结果:", "OK" if payload["ok"] else "FAIL")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
