#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据库自动备份（SQLite / MySQL 8 / PostgreSQL）。

用法:
  python scripts/db_backup.py
  python scripts/db_backup.py --backup-dir data/backups --retain-days 7 --retain-count 14
  python scripts/db_backup.py --database-url sqlite:///./data/app.db --json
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
    parser = argparse.ArgumentParser(description="多方言数据库备份与轮转")
    parser.add_argument("--database-url", default=None, help="覆盖 DATABASE_URL")
    parser.add_argument(
        "--backup-dir",
        default=os.getenv("BACKUP_DIR", "data/backups"),
        help="备份根目录",
    )
    parser.add_argument("--retain-days", type=int, default=int(os.getenv("RETENTION_DAYS", "7")))
    parser.add_argument("--retain-count", type=int, default=int(os.getenv("RETENTION_COUNT", "14")))
    parser.add_argument("--no-pack", action="store_true", help="不生成 tar.gz 归档")
    parser.add_argument("--json", action="store_true", help="JSON 输出")
    args = parser.parse_args()

    from app.common.ops.backup_core import create_backup

    result = create_backup(
        database_url=args.database_url,
        backup_root=args.backup_dir,
        retain_days=args.retain_days,
        retain_count=args.retain_count,
        pack_archive=not args.no_pack,
    )
    payload = result.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        m = payload["manifest"]
        print(f"方言: {m['dialect']}")
        print(f"备份目录: {payload['backup_dir']}")
        print(f"表数量: {m['table_count']}")
        print(f"payload SHA-256: {m['payload_sha256']}")
        if m.get("archive_file"):
            print(f"归档: {m['archive_file']} ({m['archive_sha256']})")
        if payload["rotated_removed"]:
            print(f"轮转清理: {len(payload['rotated_removed'])} 个旧备份")
        print("结果: OK" if payload["ok"] else "结果: FAIL")
    return 0 if result.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
