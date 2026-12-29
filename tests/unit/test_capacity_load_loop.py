# -*- coding: utf-8 -*-
"""产能负荷闭环单测：热力图、红绿灯、冲突、What-If、借调/外包回写、租户隔离。"""

from datetime import date, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import inspect

from app.models.base import Base, get_engine
from app.models.capacity_load_loop import (
    CapacityConflictRecord,
    CapacityDisciplineProfile,
    CapacityStaffingAudit,
    CapacityStaffingRequest,
    CapacityWeekAllocation,
    CapacityWeeklyAvailability,
)
from app.models.engineer_capacity import EngineerCapacity, EngineerTaskAssignment
from app.models.project import Project
from app.models.user import User
from app.services.capacity_load_loop import conflicts, heatmap, staffing, whatif
from app.services.capacity_load_loop.constants import load_level
from app.services.capacity_load_loop.errors import CapacityLoadError
from app.services.capacity_load_loop.weeks import distribute_hours_across_weeks
from app.common.date_range import get_week_range


def _ensure_tables():
    engine = get_engine()
    tables = [
        CapacityDisciplineProfile.__table__,
        CapacityWeeklyAvailability.__table__,
        CapacityWeekAllocation.__table__,
        CapacityStaffingRequest.__table__,
        CapacityConflictRecord.__table__,
        CapacityStaffingAudit.__table__,
        EngineerCapacity.__table__,
        EngineerTaskAssignment.__table__,
    ]
    insp = inspect(engine)
    missing = [t for t in tables if not insp.has_table(t.name)]
    if missing:
        Base.metadata.create_all(bind=engine, tables=missing)


@pytest.fixture
def ecl_ctx(db_session):
    _ensure_tables()
    from app.core.security import get_password_hash

    admin = db_session.query(User).filter(User.username == "admin").first()
    if admin is None:
        admin = User(
            username=f"ecl_admin_{uuid4().hex[:6]}",
            password_hash=get_password_hash("admin123"),
            real_name="ECL Admin",
            is_active=True,
            is_superuser=True,
            tenant_id=1,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    tenant_id = int(admin.tenant_id or 1)
    other_tenant = tenant_id + 77
    suffix = uuid4().hex[:6]

    eng = User(
        username=f"ecl_eng_{suffix}",
        password_hash=get_password_hash("eng123"),
        real_name="电气工程师甲",
        is_active=True,
        tenant_id=tenant_id,
    )
    foreign_eng = User(
        username=f"ecl_fx_{suffix}",
        password_hash=get_password_hash("eng123"),
        real_name="外租户工程师",
        is_active=True,
        tenant_id=other_tenant,
    )
    db_session.add_all([eng, foreign_eng])
    db_session.flush()

    def add_project(tid, code):
        p = Project(
            tenant_id=tid,
            project_code=f"PJ{code}{suffix}",
            project_name=f"项目{code}",
            stage="S5",
            status="ST01",
            actual_cost=Decimal("0.00"),
        )
        db_session.add(p)
        db_session.flush()
        return p

    project_a = add_project(tenant_id, "A")
    project_b = add_project(tenant_id, "B")
    foreign_project = add_project(other_tenant, "X")

    heatmap.upsert_discipline_profile(
        db_session, tenant_id, eng.id, "ELECTRICAL", department_id=10
    )
    db_session.add(
        EngineerCapacity(
            tenant_id=tenant_id,
            engineer_id=eng.id,
            engineer_name=eng.real_name,
            department_id=10,
            available_hours_per_week=40,
            specialty_areas='["电气"]',
        )
    )
    db_session.commit()

    monday, _ = get_week_range(date.today())
    return {
        "db": db_session,
        "tenant_id": tenant_id,
        "other_tenant": other_tenant,
        "actor_id": admin.id,
        "engineer": eng,
        "foreign_eng": foreign_eng,
        "project_a": project_a,
        "project_b": project_b,
        "foreign_project": foreign_project,
        "monday": monday,
    }


def test_load_level_thresholds():
    assert load_level(0.84) == "GREEN"
    assert load_level(0.85) == "YELLOW"
    assert load_level(1.0) == "YELLOW"
    assert load_level(1.01) == "RED"


def test_distribute_hours_across_weeks():
    start = date(2026, 1, 5)  # Monday
    end = date(2026, 1, 18)  # Sunday next week
    dist = distribute_hours_across_weeks(80, start, end)
    assert len(dist) == 2
    assert abs(sum(dist.values()) - 80) < 0.01


def test_heatmap_red_yellow_green(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    actor = ecl_ctx["actor_id"]

    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday,
        planned_hours=30,
    )
    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday + timedelta(days=7),
        planned_hours=38,
    )
    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday + timedelta(days=14),
        planned_hours=45,
    )
    db.commit()

    result = heatmap.build_heatmap(db, tid, weeks=4, anchor=monday, discipline="ELECTRICAL")
    assert result["engineers"]
    eng_row = next(e for e in result["engineers"] if e["engineer_id"] == eng.id)
    levels = [w["load_level"] for w in eng_row["weeks"][:3]]
    assert levels[0] == "GREEN"  # 30/40 = 0.75
    assert levels[1] == "YELLOW"  # 38/40 = 0.95
    assert levels[2] == "RED"  # 45/40 > 1
    assert any(b["discipline"] == "ELECTRICAL" for b in result["bottlenecks"])


def test_leave_reduces_available_hours(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    actor = ecl_ctx["actor_id"]

    heatmap.sync_availability(
        db, tid, actor, eng.id, monday, base_hours=40, leave_hours=16, non_project_hours=0
    )
    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday,
        planned_hours=30,
    )
    db.commit()
    result = heatmap.build_heatmap(db, tid, weeks=4, anchor=monday)
    eng_row = next(e for e in result["engineers"] if e["engineer_id"] == eng.id)
    cell = eng_row["weeks"][0]
    assert cell["available_hours"] == 24
    assert cell["load_level"] == "RED"


def test_schedule_overlap_and_overload_conflicts(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    b = ecl_ctx["project_b"]
    actor = ecl_ctx["actor_id"]

    heatmap.upsert_discipline_profile(db, tid, eng.id, "COMMISSIONING", department_id=10)
    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="COMMISSIONING",
        week_start=monday,
        planned_hours=25,
        is_field_trip=True,
    )
    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=b.id,
        discipline="COMMISSIONING",
        week_start=monday,
        planned_hours=25,
        is_field_trip=True,
    )
    db.commit()

    detected = conflicts.detect_conflicts(db, tid, weeks=4, anchor=monday, persist=True)
    db.commit()
    assert detected["summary"]["schedule_overlap"] >= 1
    assert detected["summary"]["weekly_overload"] >= 1
    open_items = conflicts.list_open_conflicts(db, tid, engineer_id=eng.id)
    assert open_items
    assert all(i["status"] == "OPEN" for i in open_items)


def test_what_if_breach_detection(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    actor = ecl_ctx["actor_id"]

    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday,
        planned_hours=36,
    )
    db.commit()

    sim = whatif.simulate_project_intake(
        db,
        tid,
        discipline_hours=[{"discipline": "ELECTRICAL", "hours_per_week": 10}],
        start_week=monday,
        end_week=monday + timedelta(days=13),
        weeks=4,
    )
    assert sim["can_accept_without_breach"] is False
    assert any(b["discipline"] == "ELECTRICAL" for b in sim["breaches"])


def test_internal_transfer_approval_rewrites_load(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    b = ecl_ctx["project_b"]
    actor = ecl_ctx["actor_id"]

    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday,
        planned_hours=40,
    )
    db.commit()

    created = staffing.create_staffing_request(
        db,
        tid,
        actor,
        request_type="INTERNAL_TRANSFER",
        discipline="ELECTRICAL",
        engineer_id=eng.id,
        from_project_id=a.id,
        to_project_id=b.id,
        week_start=monday,
        week_end=monday + timedelta(days=6),
        hours_per_week=16,
        reason="项目B电气缺口借调",
        idempotency_key=f"xfer-{uuid4().hex}",
    )
    assert created["status"] == "PENDING"
    approved = staffing.approve_staffing_request(
        db, tid, actor, created["id"], approved=True, auto_execute=True
    )
    db.commit()
    assert approved["status"] == "EXECUTED"

    result = heatmap.build_heatmap(db, tid, weeks=4, anchor=monday, discipline="ELECTRICAL")
    eng_row = next(e for e in result["engineers"] if e["engineer_id"] == eng.id)
    cell = eng_row["weeks"][0]
    # 源项目释放 16h 后剩 24，目标项目 +16 → 仍 40，但项目列表应含 B
    project_ids = {p["project_id"] for p in cell["projects"]}
    assert b.id in project_ids


def test_external_outsource_cover_reduces_red(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    a = ecl_ctx["project_a"]
    actor = ecl_ctx["actor_id"]

    heatmap.upsert_allocation(
        db,
        tid,
        actor,
        engineer_id=eng.id,
        project_id=a.id,
        discipline="ELECTRICAL",
        week_start=monday,
        planned_hours=48,
    )
    db.commit()
    before = heatmap.build_heatmap(db, tid, weeks=4, anchor=monday)
    before_cell = next(e for e in before["engineers"] if e["engineer_id"] == eng.id)["weeks"][0]
    assert before_cell["load_level"] == "RED"

    created = staffing.create_staffing_request(
        db,
        tid,
        actor,
        request_type="EXTERNAL_OUTSOURCE",
        discipline="ELECTRICAL",
        engineer_id=eng.id,
        to_project_id=a.id,
        week_start=monday,
        week_end=monday + timedelta(days=6),
        hours_per_week=16,
        estimated_cost=8000,
        vendor_name="外包电气团队",
        reason="红灯外包补位",
        idempotency_key=f"out-{uuid4().hex}",
    )
    staffing.approve_staffing_request(
        db, tid, actor, created["id"], approved=True, auto_execute=True
    )
    db.commit()

    after = heatmap.build_heatmap(db, tid, weeks=4, anchor=monday)
    after_cell = next(e for e in after["engineers"] if e["engineer_id"] == eng.id)["weeks"][0]
    assert after_cell["planned_hours"] == 32
    assert after_cell["load_level"] == "GREEN"


def test_tenant_isolation_blocks_foreign_project(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    eng = ecl_ctx["engineer"]
    monday = ecl_ctx["monday"]
    actor = ecl_ctx["actor_id"]
    foreign = ecl_ctx["foreign_project"]

    with pytest.raises(CapacityLoadError):
        heatmap.upsert_allocation(
            db,
            tid,
            actor,
            engineer_id=eng.id,
            project_id=foreign.id,
            discipline="ELECTRICAL",
            week_start=monday,
            planned_hours=8,
        )


def test_heatmap_excludes_other_tenant_engineers(ecl_ctx):
    db = ecl_ctx["db"]
    tid = ecl_ctx["tenant_id"]
    other = ecl_ctx["other_tenant"]
    foreign_eng = ecl_ctx["foreign_eng"]

    heatmap.upsert_discipline_profile(db, other, foreign_eng.id, "ELECTRICAL")
    db.commit()
    result = heatmap.build_heatmap(db, tid, weeks=4)
    ids = {e["engineer_id"] for e in result["engineers"]}
    assert foreign_eng.id not in ids
