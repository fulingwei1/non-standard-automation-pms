#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""展开路由函数依赖的本地/导入 helper，供权限覆盖审计识别间接鉴权。"""

from __future__ import annotations

import ast
from functools import lru_cache
from pathlib import Path

MAX_DEPTH = 6
SKIP_NAMES = {
    "Depends",
    "Session",
    "User",
    "Optional",
    "List",
    "Dict",
    "Any",
    "Query",
    "Path",
    "Body",
    "HTTPException",
    "Request",
    "Response",
    "True",
    "False",
    "None",
}


def expand_dependency_text(
    func_node: ast.AST,
    filepath: str,
    source: str,
    tree: ast.AST,
) -> str:
    """返回路由函数所依赖 helper / 别名的源码文本。"""
    current_file = Path(filepath).resolve()
    root = _project_root(current_file)
    chunks: list[str] = []
    visited: set[tuple[str, str]] = set()
    ctx = _ModuleCtx(current_file, source, tree)
    for name in _dependency_names(func_node):
        _resolve_name(name, ctx, root, 0, visited, chunks)
    return "\n".join(chunks)


class _ModuleCtx:
    def __init__(self, path: Path, source: str, tree: ast.AST):
        self.path = path
        self.source = source
        self.tree = tree
        self.symbols = _local_symbols(source, tree)
        self.imports = _import_map(tree)


def _project_root(start: Path) -> Path:
    for parent in [start, *start.parents]:
        if (parent / "app" / "api").is_dir() and (parent / "scripts").is_dir():
            return parent
    return Path.cwd()


def _local_symbols(source: str, tree: ast.AST) -> dict[str, str]:
    symbols: dict[str, str] = {}
    for node in getattr(tree, "body", []):
        segment = ast.get_source_segment(source, node) or ""
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols[node.name] = segment
        elif isinstance(node, ast.Assign) and segment:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    symbols[target.id] = segment
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
            and segment
        ):
            symbols[node.target.id] = segment
    return symbols


def _import_map(tree: ast.AST) -> dict[str, tuple[str, str, int]]:
    mapping: dict[str, tuple[str, str, int]] = {}
    for node in getattr(tree, "body", []):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            for alias in node.names:
                if alias.name == "*":
                    continue
                mapping[alias.asname or alias.name] = (module, alias.name, node.level or 0)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                mapping[alias.asname or alias.name.split(".")[0]] = (alias.name, "", 0)
    return mapping


def _dependency_names(func_node: ast.AST) -> list[str]:
    names: list[str] = []
    args = getattr(func_node, "args", None)
    if args is not None:
        defaults = list(args.defaults) + [d for d in args.kw_defaults if d is not None]
        for default in defaults:
            names.extend(_names_in_default(default))
    for dec in getattr(func_node, "decorator_list", []):
        if isinstance(dec, ast.Call):
            for kw in dec.keywords:
                if kw.arg == "dependencies":
                    names.extend(_names_in_default(kw.value))
    return names


def _names_in_default(node: ast.AST) -> list[str]:
    names: list[str] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and child.id not in SKIP_NAMES:
            names.append(child.id)
    return names


def _resolve_name(
    name: str,
    ctx: _ModuleCtx,
    root: Path,
    depth: int,
    visited: set[tuple[str, str]],
    chunks: list[str],
) -> None:
    key = (str(ctx.path), name)
    if name in SKIP_NAMES or key in visited or depth > MAX_DEPTH:
        return
    visited.add(key)

    snippet = ctx.symbols.get(name)
    next_ctx = ctx
    if snippet is None:
        loaded = _load_imported_symbol(name, ctx, root)
        if loaded is None:
            return
        snippet, next_ctx, symbol_name = loaded
        visited.add((str(next_ctx.path), symbol_name))

    chunks.append(snippet)
    for nested in _nested_dependency_names(snippet):
        _resolve_name(nested, next_ctx, root, depth + 1, visited, chunks)


def _load_imported_symbol(
    name: str, ctx: _ModuleCtx, root: Path
) -> tuple[str, _ModuleCtx, str] | None:
    imported = ctx.imports.get(name)
    if imported is None:
        return None
    module, orig_name, level = imported
    if not orig_name:
        return None
    target = _module_file(module, level, ctx.path, root)
    if target is None:
        return None
    loaded = _parse_module(str(target))
    if loaded is None:
        return None
    source, tree = loaded
    next_ctx = _ModuleCtx(target, source, tree)
    snippet = next_ctx.symbols.get(orig_name)
    if not snippet:
        return None
    return snippet, next_ctx, orig_name


@lru_cache(maxsize=256)
def _parse_module(path: str) -> tuple[str, ast.AST] | None:
    try:
        source = Path(path).read_text(encoding="utf-8")
        return source, ast.parse(source)
    except (OSError, SyntaxError):
        return None


def _module_file(module: str, level: int, current_file: Path, root: Path) -> Path | None:
    if level:
        base = current_file.parent
        for _ in range(level - 1):
            base = base.parent
        candidate = base.joinpath(*module.split(".")) if module else base
    else:
        if not module:
            return None
        candidate = root.joinpath(*module.split("."))
    file_candidate = Path(str(candidate) + ".py")
    if file_candidate.is_file():
        return file_candidate
    init_candidate = candidate / "__init__.py"
    if init_candidate.is_file():
        return init_candidate
    return None


def _nested_dependency_names(snippet: str) -> list[str]:
    try:
        tree = ast.parse(snippet)
    except SyntaxError:
        return []
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.extend(_dependency_names(node))
        elif isinstance(node, ast.Assign) and node.value is not None:
            names.extend(_names_in_default(node.value))
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            names.extend(_names_in_default(node.value))
    return names
