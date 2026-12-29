#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生产上线安全自检。

用法:
  python scripts/prod_preflight_check.py
  python scripts/prod_preflight_check.py --strict
  python scripts/prod_preflight_check.py --strict --skip-db --json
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

# 自检脚本不强制 DEBUG=true：让环境真实值参与检查
os.environ.setdefault("ENABLE_SCHEDULER", "false")


def main() -> int:
    parser = argparse.ArgumentParser(description="生产上线安全自检")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--strict", action="store_true", help="存在 CRITICAL 时返回非零")
    parser.add_argument("--skip-db", action="store_true", help="跳过数据库连通与弱口令检测")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    # 避免 Settings 在缺 SECRET_KEY 的生产模式下直接抛错阻断自检
    if not os.getenv("SECRET_KEY") and not os.getenv("DEBUG"):
        os.environ.setdefault("DEBUG", "true")

    from app.common.ops.preflight import run_preflight

    report = run_preflight(
        strict=args.strict,
        database_url=args.database_url,
        skip_db=args.skip_db,
    )
    payload = report.to_dict()
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in payload["items"]:
            print(f"[{item['level']}] {item['name']}: {item['message']}")
            if item.get("fix") and item["level"] != "PASS":
                print(f"         修复: {item['fix']}")
        print(
            f"汇总: CRITICAL={payload['critical_count']} "
            f"WARNING={payload['warning_count']} PASS={payload['pass_count']}"
        )
        print("结果:", "PASS" if payload["ok"] else "FAIL")

    if args.strict and not report.ok:
        return 1
    if not args.strict and payload["critical_count"] > 0:
        # 非 strict 仍以 0 退出，便于开发态浏览报告；CI/Docker 请加 --strict
        return 0
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
