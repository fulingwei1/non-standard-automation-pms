# -*- coding: utf-8 -*-
"""代码卫生 CI 守卫：正例放行 + 反例精准拦下。"""

from __future__ import annotations

import textwrap
from pathlib import Path

from scripts import ci_guard_code_hygiene as guard


def _write(tmp: Path, rel: str, source: str) -> Path:
    path = tmp / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")
    return path


def test_fixed_suffix_collision_antipattern_is_flagged(tmp_path: Path):
    app = tmp_path / "app"
    # Patch ROOT-relative discovery by writing under real structure expectation:
    # find_* uses ROOT / "app" — so we call the finder with roots override.
    _write(
        tmp_path,
        "svc.py",
        """
        def _next_rfq_no(db):
            base = "RFQ"
            if db.query(X).filter(X.no == base).first():
                return f"{base}-1"
            return base
        """,
    )
    findings = guard.find_fixed_suffix_codegen_antipatterns(roots=[tmp_path])
    assert any(f.endswith("::_next_rfq_no") for f in findings)


def test_while_increment_pattern_is_allowed(tmp_path: Path):
    _write(
        tmp_path,
        "ok.py",
        """
        def _next_rfq_no(db):
            base = "RFQ"
            existing = {"RFQ", "RFQ-1"}
            if base not in existing:
                return base
            seq = 1
            while f"{base}-{seq}" in existing:
                seq += 1
            return f"{base}-{seq}"
        """,
    )
    findings = guard.find_fixed_suffix_codegen_antipatterns(roots=[tmp_path])
    assert findings == []


def test_generate_code_dup_suffix_flagged(tmp_path: Path):
    _write(
        tmp_path,
        "dup.py",
        """
        def generate_widget_code(db):
            code = "W1"
            if taken(code):
                return code + "-dup"
            return code
        """,
    )
    findings = guard.find_fixed_suffix_codegen_antipatterns(roots=[tmp_path])
    assert any(f.endswith("::generate_widget_code") for f in findings)


def test_collect_forbid_schemas(tmp_path: Path):
    app_dir = tmp_path / "app"
    _write(
        tmp_path,
        "app/schemas/demo.py",
        """
        from pydantic import BaseModel, ConfigDict

        class DemoIn(BaseModel):
            name: str
            model_config = ConfigDict(extra="forbid")

        class DemoLoose(BaseModel):
            name: str
        """,
    )
    items = guard.collect_forbid_schemas(app_dir=app_dir, root=tmp_path)
    assert any(i.endswith("::DemoIn") for i in items)
    assert not any(i.endswith("::DemoLoose") for i in items)


def test_untested_forbid_schema_detected(tmp_path: Path):
    tests_dir = tmp_path / "tests"
    _write(
        tmp_path,
        "tests/unit/test_other.py",
        """
        def test_something():
            assert True
        """,
    )
    schemas = ["app/schemas/demo.py::StrictIn"]
    untested = guard.find_untested_forbid_schemas(schemas=schemas, tests_dir=tests_dir)
    assert "app/schemas/demo.py::StrictIn" in untested


def test_tested_forbid_schema_not_flagged(tmp_path: Path):
    tests_dir = tmp_path / "tests"
    _write(
        tmp_path,
        "tests/unit/test_strict.py",
        """
        from pydantic import ValidationError
        from app.schemas.demo import StrictIn

        def test_extra_forbidden():
            try:
                StrictIn(name="a", extra="nope")
            except ValidationError:
                pass
        """,
    )
    schemas = ["app/schemas/demo.py::StrictIn"]
    untested = guard.find_untested_forbid_schemas(schemas=schemas, tests_dir=tests_dir)
    assert untested == []
