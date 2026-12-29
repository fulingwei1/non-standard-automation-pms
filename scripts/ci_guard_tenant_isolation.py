#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 守卫：租户隔离遗漏棘轮（只许减不许增）。

扫描 app/services、app/api、app/modules 中对「带 tenant_id 字段的 ORM 模型」
发起的 `db.query(Model)` / `select(Model)`：若所在函数体内完全未出现
tenant_id（或 apply_tenant 等辅助函数），记为一条遗漏。

键格式稳定：`path::function::Model`（不绑行号，避免插入代码误伤棘轮）。
基线维护：python scripts/ci_guard_tenant_isolation.py --update-baseline
"""
from __future__ import annotations

import ast
import json
import sys
import time
from pathlib import Path
from typing import Iterable, Optional, Set

ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = ROOT / "app" / "models"
SCAN_DIRS = (
    ROOT / "app" / "services",
    ROOT / "app" / "api",
    ROOT / "app" / "modules",
)
BASELINE_FILE = ROOT / "scripts" / "tenant_isolation_baseline.json"

# 身份/权限类查询通常按主键解析，不作为多租户数据泄露棘轮目标
EXCLUDE_MODELS = frozenset(
    {
        "User",
        "Role",
        "Tenant",
        "ApiPermission",
        "RoleApiPermission",
        "PermissionGroup",
        "MenuPermission",
        "RoleMenu",
    }
)

TENANT_HELPERS = frozenset(
    {
        "apply_tenant",
        "require_tenant",
        "resolve_tenant_id",
        "get_tenant_id",
        "tenant_filter",
        "filter_by_tenant",
        "ensure_tenant",
        "scoped_to_tenant",
    }
)

_QUERY_HINT = (".query(", "select(")


def collect_tenant_models(models_dir: Path = MODELS_DIR) -> Set[str]:
    """收集定义了 tenant_id 与 __tablename__ 的 ORM 模型类名。"""
    models: Set[str] = set()
    for path in models_dir.rglob("*.py"):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            has_tenant = False
            has_table = False
            for stmt in node.body:
                if isinstance(stmt, ast.Assign):
                    names = [t.id for t in stmt.targets if isinstance(t, ast.Name)]
                    if "tenant_id" in names:
                        has_tenant = True
                    if "__tablename__" in names:
                        has_table = True
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                    if stmt.target.id == "tenant_id":
                        has_tenant = True
                    if stmt.target.id == "__tablename__":
                        has_table = True
            if has_tenant and has_table:
                models.add(node.name)
    return models


def _func_mentions_tenant(func_node: ast.AST) -> bool:
    for n in ast.walk(func_node):
        if isinstance(n, ast.Attribute) and n.attr == "tenant_id":
            return True
        if isinstance(n, ast.Name) and n.id == "tenant_id":
            return True
        if isinstance(n, ast.keyword) and n.arg == "tenant_id":
            return True
        if isinstance(n, ast.Call):
            func = n.func
            if isinstance(func, ast.Name) and func.id in TENANT_HELPERS:
                return True
            if isinstance(func, ast.Attribute) and func.attr in TENANT_HELPERS:
                return True
    return False


def _query_model_name(call: ast.Call) -> Optional[str]:
    func = call.func
    is_query = isinstance(func, ast.Attribute) and func.attr == "query"
    is_select = isinstance(func, ast.Name) and func.id == "select"
    if not (is_query or is_select) or not call.args:
        return None
    arg0 = call.args[0]
    if isinstance(arg0, ast.Name):
        return arg0.id
    if isinstance(arg0, ast.Attribute) and isinstance(arg0.value, ast.Name):
        return arg0.value.id
    return None


def _iter_scan_files(scan_dirs: Iterable[Path] = SCAN_DIRS) -> Iterable[Path]:
    for base in scan_dirs:
        if not base.exists():
            continue
        for path in base.rglob("*.py"):
            yield path


def find_unscoped_queries(
    tenant_models: Optional[Set[str]] = None,
    scan_dirs: Iterable[Path] = SCAN_DIRS,
    root: Path = ROOT,
) -> list[str]:
    """返回稳定键列表 path::function::Model。"""
    models = tenant_models if tenant_models is not None else collect_tenant_models()
    findings: Set[str] = set()

    for path in _iter_scan_files(scan_dirs):
        try:
            src = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if not any(h in src for h in _QUERY_HINT):
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue

        rel = path.relative_to(root).as_posix()
        for func in ast.walk(tree):
            if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if _func_mentions_tenant(func):
                continue
            hit_models: Set[str] = set()
            for node in ast.walk(func):
                if not isinstance(node, ast.Call):
                    continue
                model = _query_model_name(node)
                if model and model in models and model not in EXCLUDE_MODELS:
                    hit_models.add(model)
            for model in hit_models:
                findings.add(f"{rel}::{func.name}::{model}")

    return sorted(findings)


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    started = time.perf_counter()
    current = find_unscoped_queries()
    elapsed = time.perf_counter() - started

    if "--update-baseline" in argv:
        BASELINE_FILE.write_text(
            json.dumps({"known_unscoped": current}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"基线已更新: {len(current)} 条未隔离查询（{elapsed:.2f}s）")
        return 0

    known: Set[str] = set()
    if BASELINE_FILE.exists():
        known = set(json.loads(BASELINE_FILE.read_text(encoding="utf-8")).get("known_unscoped", []))

    new_items = [item for item in current if item not in known]
    resolved = [item for item in sorted(known) if item not in current]

    print(f"租户隔离遗漏: 当前 {len(current)}，基线 {len(known)}（{elapsed:.2f}s）")
    if resolved:
        print(f"ℹ️ 已消除 {len(resolved)} 条（可 --update-baseline 收紧）: {resolved[:5]}")
    if new_items:
        print("❌ 新增未带 tenant_id 过滤的查询（请补过滤或不要扩大无隔离面）:")
        for item in new_items[:30]:
            print(f"  - {item}")
        if len(new_items) > 30:
            print(f"  ... 另有 {len(new_items) - 30} 条")
        return 1
    print("✅ 租户隔离门禁通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
