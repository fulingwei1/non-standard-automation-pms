#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""CI 守卫：代码卫生硬规则（零误报、全量 app/ 目标 <5s）。

规则：
1. 单号生成反模式：`_next_*_no` / `generate_*_code|generate_*_no` 在冲突分支里
   仅拼接固定后缀（如 `-1` / `-dup`）且函数内无递增 while 循环 → 拦截。
   （源自「冲突只拼固定后缀，第 3 条再撞」类缺陷）
2. `extra="forbid"` 的 Pydantic Schema：若仓库 tests/ 中找不到对该类名的
   ValidationError/extra 覆盖，记入棘轮基线；严禁新增未覆盖项。

基线维护：
  python scripts/ci_guard_code_hygiene.py --update-baseline
"""
from __future__ import annotations

import ast
import json
import re
import sys
import time
from pathlib import Path
from typing import Iterable, Optional, Set

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
TESTS_DIR = ROOT / "tests"
BASELINE_FILE = ROOT / "scripts" / "code_hygiene_baseline.json"

CODE_GEN_NAME = re.compile(r"^(_next_\w+_no|generate_\w+_(code|no))$")
FIXED_SUFFIX = re.compile(r"^-(?:1|dup|copy|new|retry|2)$", re.IGNORECASE)


def _is_code_gen_func(name: str) -> bool:
    return bool(CODE_GEN_NAME.match(name))


def _return_fixed_suffix(node: ast.Return) -> bool:
    """Return 值是否为拼接了固定字面后缀的表达式。"""
    value = node.value
    if value is None:
        return False

    # f"{base}-1" / f"{base}-dup"
    if isinstance(value, ast.JoinedStr):
        for part in value.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                if FIXED_SUFFIX.search(part.value) or FIXED_SUFFIX.match(part.value.strip()):
                    # 整段常量里含 -1/-dup 等
                    if re.search(r"(?:^|[^{])-(?:1|dup|copy|new|retry|2)(?:$|[^0-9a-zA-Z_])", part.value, re.I):
                        return True
                    if FIXED_SUFFIX.match(part.value):
                        return True
        # 常见：JoinedStr 最后一段是 Constant("-1")
        constants = [p.value for p in value.values if isinstance(p, ast.Constant)]
        if constants and isinstance(constants[-1], str) and FIXED_SUFFIX.match(constants[-1]):
            return True
        return False

    # base + "-1"
    if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
        right = value.right
        if isinstance(right, ast.Constant) and isinstance(right.value, str):
            return bool(FIXED_SUFFIX.match(right.value))
    return False


def _has_increment_while(func: ast.AST) -> bool:
    """函数内是否存在 while 循环（用于递增消解冲突）。"""
    for n in ast.walk(func):
        if isinstance(n, ast.While):
            return True
    return False


def _display_rel(path: Path, anchor: Path) -> str:
    try:
        return path.resolve().relative_to(anchor.resolve()).as_posix()
    except ValueError:
        return path.name


def find_fixed_suffix_codegen_antipatterns(
    roots: Iterable[Path] = (APP_DIR,),
) -> list[str]:
    """返回 path::function 列表。"""
    findings: Set[str] = set()
    for base in roots:
        if not base.exists():
            continue
        base = base.resolve()
        # 生产扫描：相对仓库根；单测临时目录：相对扫描根
        anchor = ROOT if APP_DIR.resolve() == base or APP_DIR.resolve() in base.parents else base
        for path in base.rglob("*.py"):
            try:
                src = path.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if "def _next_" not in src and "def generate_" not in src:
                continue
            try:
                tree = ast.parse(src)
            except SyntaxError:
                continue
            rel = _display_rel(path, anchor)
            for func in ast.walk(tree):
                if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                if not _is_code_gen_func(func.name):
                    continue
                if _has_increment_while(func):
                    continue
                for node in ast.walk(func):
                    if not isinstance(node, ast.If):
                        continue
                    for child in ast.walk(node):
                        if isinstance(child, ast.Return) and _return_fixed_suffix(child):
                            findings.add(f"{rel}::{func.name}")
                            break
    return sorted(findings)


def collect_forbid_schemas(app_dir: Path = APP_DIR, root: Path = ROOT) -> list[str]:
    """返回 path::ClassName（含 extra=forbid 的 Pydantic 模型）。"""
    results: Set[str] = set()
    app_dir = app_dir.resolve()
    root = root.resolve()
    for path in app_dir.rglob("*.py"):
        try:
            src = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "forbid" not in src:
            continue
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        try:
            rel = path.resolve().relative_to(root).as_posix()
        except ValueError:
            try:
                rel = path.resolve().relative_to(app_dir.parent).as_posix()
            except ValueError:
                rel = path.name
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            if _class_has_extra_forbid(node):
                results.add(f"{rel}::{node.name}")
    return sorted(results)


def _class_has_extra_forbid(cls: ast.ClassDef) -> bool:
    for stmt in cls.body:
        # model_config = ConfigDict(extra="forbid")
        if isinstance(stmt, ast.Assign):
            if not any(isinstance(t, ast.Name) and t.id == "model_config" for t in stmt.targets):
                continue
            if _config_dict_has_forbid(stmt.value):
                return True
        # model_config: ConfigDict = ConfigDict(extra="forbid")
        if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
            if stmt.target.id == "model_config" and stmt.value is not None:
                if _config_dict_has_forbid(stmt.value):
                    return True
        # class Config: extra = "forbid"
        if isinstance(stmt, ast.ClassDef) and stmt.name == "Config":
            for inner in stmt.body:
                if isinstance(inner, ast.Assign):
                    if any(isinstance(t, ast.Name) and t.id == "extra" for t in inner.targets):
                        if isinstance(inner.value, ast.Constant) and inner.value.value == "forbid":
                            return True
    return False


def _config_dict_has_forbid(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    is_config = (isinstance(func, ast.Name) and func.id == "ConfigDict") or (
        isinstance(func, ast.Attribute) and func.attr == "ConfigDict"
    )
    if not is_config:
        return False
    for kw in node.keywords:
        if kw.arg == "extra" and isinstance(kw.value, ast.Constant) and kw.value.value == "forbid":
            return True
    return False


def find_untested_forbid_schemas(
    schemas: Optional[list[str]] = None,
    tests_dir: Optional[Path] = None,
) -> list[str]:
    """forbid schema 在 tests 中无类名+extra/ValidationError 证据则记入。"""
    items = schemas if schemas is not None else collect_forbid_schemas()
    search_dir = tests_dir if tests_dir is not None else TESTS_DIR
    # 预读测试文件，避免每个 schema 全量扫盘
    test_files: list[str] = []
    if search_dir.exists():
        for path in search_dir.rglob("*.py"):
            try:
                test_files.append(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError):
                continue

    untested: list[str] = []
    for item in items:
        class_name = item.split("::")[-1]
        covered = False
        for text in test_files:
            if class_name not in text:
                continue
            low = text.lower()
            if "validationerror" in low or "extra" in low or "forbid" in low:
                covered = True
                break
        if not covered:
            untested.append(item)
    return untested


def analyze() -> dict:
    antipatterns = find_fixed_suffix_codegen_antipatterns()
    untested_forbid = find_untested_forbid_schemas()
    return {
        "fixed_suffix_codegen": antipatterns,
        "untested_forbid_schemas": sorted(untested_forbid),
    }


def main(argv: Optional[list[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    started = time.perf_counter()
    current = analyze()
    elapsed = time.perf_counter() - started

    if "--update-baseline" in argv:
        payload = {
            "fixed_suffix_codegen": current["fixed_suffix_codegen"],
            "untested_forbid_schemas": current["untested_forbid_schemas"],
        }
        BASELINE_FILE.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(
            "基线已更新: "
            f"fixed_suffix={len(payload['fixed_suffix_codegen'])}, "
            f"untested_forbid={len(payload['untested_forbid_schemas'])} "
            f"（{elapsed:.2f}s）"
        )
        return 0

    # 硬规则：单号固定后缀反模式必须为 0（不允许基线豁免）
    failures: list[str] = []
    if current["fixed_suffix_codegen"]:
        failures.append(
            "单号生成固定后缀反模式: " + ", ".join(current["fixed_suffix_codegen"])
        )

    known_untested: Set[str] = set()
    if BASELINE_FILE.exists():
        data = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
        known_untested = set(data.get("untested_forbid_schemas", []))

    new_untested = [x for x in current["untested_forbid_schemas"] if x not in known_untested]
    resolved = [x for x in sorted(known_untested) if x not in current["untested_forbid_schemas"]]

    print(
        f"代码卫生: fixed_suffix={len(current['fixed_suffix_codegen'])}, "
        f"untested_forbid={len(current['untested_forbid_schemas'])} "
        f"（基线 {len(known_untested)}，{elapsed:.2f}s）"
    )
    if resolved:
        print(f"ℹ️ 已补测 {len(resolved)} 个 forbid schema（可 --update-baseline 收紧）")
    if new_untested:
        failures.append(
            "新增 extra=forbid Schema 缺少单测覆盖提示: " + ", ".join(new_untested[:20])
        )

    if elapsed >= 5.0:
        print(f"⚠️ 扫描耗时 {elapsed:.2f}s（目标 <5s）")

    if failures:
        print("❌ 代码卫生门禁失败:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("✅ 代码卫生门禁通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
