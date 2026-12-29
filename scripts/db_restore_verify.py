#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
备份恢复演练：SHA-256 校验 → 隔离临时库恢复 → verify_db_schema。

默认绝不覆盖线上库。显式覆盖需同时传入:
  --target <URL> --i-understand-overwrite

用法:
  python scripts/db_restore_verify.py --backup-dir data/backups/pms_sqlite_YYYYMMDD_HHMMSS
  python scripts/db_restore_verify.py --backup-dir ... --json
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
    parser = argparse.ArgumentParser(description="备份恢复演练与结构校验")
    parser.add_argument("--backup-dir", required=True, help="备份目录（含 manifest.json）")
    parser.add_argument(
        "--target",
        default=None,
        help="恢复目标库 URL（默认使用隔离临时 SQLite）",
    )
    parser.add_argument(
        "--i-understand-overwrite",
        action="store_true",
        help="确认允许写入 --target（可能覆盖已有数据）",
    )
    parser.add_argument("--skip-schema", action="store_true", help="跳过 verify_schema")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    from app.common.ops.restore_core import restore_and_verify

    report = restore_and_verify(
        args.backup_dir,
        target_url=args.target,
        allow_overwrite=args.i_understand_overwrite,
        run_schema_verify=not args.skip_schema,
    )
    payload = report.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"完整性: {'PASS' if payload['integrity_ok'] else 'FAIL'}")
        print(f"结构校验: {'PASS' if payload['schema_ok'] else 'FAIL'}")
        print(f"目标: {payload['target_url_redacted']}")
        if payload["missing_tables"]:
            print(f"缺表({len(payload['missing_tables'])}): {payload['missing_tables'][:10]}")
        if payload["missing_columns"]:
            print(f"缺列表现: {list(payload['missing_columns'].items())[:5]}")
        print(f"结果: {payload['message']}")
        print("总体:", "PASS" if payload["ok"] else "FAIL")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
