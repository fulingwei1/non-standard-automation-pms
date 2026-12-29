# -*- coding: utf-8 -*-
"""PROD-01: field commissioning endpoints must persist operational records."""

from inspect import signature
from types import SimpleNamespace

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.endpoints import field_commissioning
from app.models.base import Base
from app.models.field_commissioning import FieldCheckin, FieldIssue, FieldTask


def _ensure_field_tables(db: Session) -> None:
    """确保现场调试相关表存在（含 F13 扩展列）。"""
    bind = db.get_bind()
    Base.metadata.create_all(
        bind=bind,
        tables=[
            FieldTask.__table__,
            FieldCheckin.__table__,
            FieldIssue.__table__,
        ],
    )
    db.commit()


def _create_field_task(db: Session) -> int:
    _ensure_field_tables(db)
    result = db.execute(
        text(
            """
            INSERT INTO field_tasks (
                task_no,
                customer_name,
                project_name,
                address,
                status,
                progress,
                phase,
                created_at,
                updated_at
            )
            VALUES (
                'FIELD-PROD01-API',
                '测试客户',
                '现场调试持久化测试',
                '测试现场',
                'pending',
                0,
                'SAT',
                CURRENT_TIMESTAMP,
                CURRENT_TIMESTAMP
            )
            """
        )
    )
    db.commit()
    return int(result.lastrowid)


def _call_endpoint(func, task_id: int, payload: dict, db: Session):
    current_user = SimpleNamespace(
        id=7, username="field_api_test", is_superuser=True, tenant_id=None
    )
    kwargs = {
        "task_id": task_id,
        "data": payload,
        "current_user": current_user,
    }
    if "db" in signature(func).parameters:
        kwargs["db"] = db
    return func(**kwargs)


def test_field_task_actions_persist_to_db(db_session: Session):
    task_id = _create_field_task(db_session)

    before_checkins = db_session.execute(text("SELECT count(*) FROM field_checkins")).scalar_one()
    _call_endpoint(
        field_commissioning.checkin_field_task,
        task_id,
        {"latitude": 31.23, "longitude": 121.47},
        db_session,
    )
    after_checkins = db_session.execute(text("SELECT count(*) FROM field_checkins")).scalar_one()
    assert after_checkins == before_checkins + 1

    _call_endpoint(
        field_commissioning.update_field_task_progress,
        task_id,
        {"progress": 55, "note": "设备上电调试完成"},
        db_session,
    )
    task = db_session.execute(
        text("SELECT status, progress, progress_note FROM field_tasks WHERE id=:id"),
        {"id": task_id},
    ).mappings().one()
    assert task["status"] == "in_progress"
    assert task["progress"] == 55
    assert task["progress_note"] == "设备上电调试完成"

    before_issues = db_session.execute(text("SELECT count(*) FROM field_issues")).scalar_one()
    _call_endpoint(
        field_commissioning.report_field_task_issue,
        task_id,
        {"description": "视觉定位偶发偏移", "severity": "high", "photo_url": "site://p1"},
        db_session,
    )
    after_issues = db_session.execute(text("SELECT count(*) FROM field_issues")).scalar_one()
    assert after_issues == before_issues + 1

    _call_endpoint(
        field_commissioning.complete_field_task,
        task_id,
        {"signature": "客户代表签收", "note": "SAT 调试通过"},
        db_session,
    )
    completed = db_session.execute(
        text(
            """
            SELECT status, progress, completion_signature, completion_time, progress_note
            FROM field_tasks
            WHERE id=:id
            """
        ),
        {"id": task_id},
    ).mappings().one()
    assert completed["status"] == "completed"
    assert completed["progress"] == 100
    assert completed["completion_signature"] == "客户代表签收"
    assert completed["completion_time"] is not None
    assert completed["progress_note"] == "SAT 调试通过"
