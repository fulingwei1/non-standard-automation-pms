# -*- coding: utf-8 -*-
"""租户隔离 CI 守卫：正例放行 + 反例拦截。"""

from __future__ import annotations

import textwrap
from pathlib import Path

from scripts import ci_guard_tenant_isolation as guard


def _write(tmp: Path, rel: str, source: str) -> Path:
    path = tmp / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(source), encoding="utf-8")
    return path


def test_collect_tenant_models_detects_tenant_column(tmp_path: Path):
    models_dir = tmp_path / "app" / "models"
    _write(
        tmp_path,
        "app/models/demo.py",
        """
        class DemoThing:
            __tablename__ = "demo_things"
            id = Column(Integer, primary_key=True)
            tenant_id = Column(Integer)
        class NoTenant:
            __tablename__ = "no_tenant"
            id = Column(Integer, primary_key=True)
        """,
    )
    models = guard.collect_tenant_models(models_dir)
    assert "DemoThing" in models
    assert "NoTenant" not in models


def test_unscoped_query_is_flagged(tmp_path: Path):
    tenant_models = {"DemoThing"}
    services = tmp_path / "app" / "services"
    _write(
        tmp_path,
        "app/services/leak.py",
        """
        def list_things(db):
            return db.query(DemoThing).all()
        """,
    )
    findings = guard.find_unscoped_queries(
        tenant_models=tenant_models,
        scan_dirs=[services],
        root=tmp_path,
    )
    assert "app/services/leak.py::list_things::DemoThing" in findings


def test_scoped_query_is_not_flagged(tmp_path: Path):
    tenant_models = {"DemoThing"}
    services = tmp_path / "app" / "services"
    _write(
        tmp_path,
        "app/services/safe.py",
        """
        def list_things(db, tenant_id):
            return db.query(DemoThing).filter(DemoThing.tenant_id == tenant_id).all()
        """,
    )
    findings = guard.find_unscoped_queries(
        tenant_models=tenant_models,
        scan_dirs=[services],
        root=tmp_path,
    )
    assert findings == []


def test_apply_tenant_helper_counts_as_scoped(tmp_path: Path):
    tenant_models = {"DemoThing"}
    services = tmp_path / "app" / "services"
    _write(
        tmp_path,
        "app/services/helper_ok.py",
        """
        def list_things(db, user):
            q = db.query(DemoThing)
            return apply_tenant(q, DemoThing, user).all()
        """,
    )
    findings = guard.find_unscoped_queries(
        tenant_models=tenant_models,
        scan_dirs=[services],
        root=tmp_path,
    )
    assert findings == []


def test_user_model_excluded_from_findings(tmp_path: Path):
    tenant_models = {"User", "DemoThing"}
    services = tmp_path / "app" / "services"
    _write(
        tmp_path,
        "app/services/authish.py",
        """
        def get_user(db, user_id):
            return db.query(User).filter(User.id == user_id).first()
        """,
    )
    findings = guard.find_unscoped_queries(
        tenant_models=tenant_models,
        scan_dirs=[services],
        root=tmp_path,
    )
    assert findings == []
