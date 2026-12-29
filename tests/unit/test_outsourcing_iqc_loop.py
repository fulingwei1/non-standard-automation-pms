# -*- coding: utf-8 -*-
"""外协机加进度 / IQC 处置 / 供应商绩效单元测试。"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.common.pagination import get_pagination_params
from app.models.outsourcing import OutsourcingOrder, OutsourcingOrderItem
from app.models.project.core import Project
from app.models.vendor import Vendor
from app.schemas.outsourcing_iqc import (
    IqcDispositionCreate,
    IqcInspectionCreate,
    MachiningTrackCreate,
)
from app.services.outsourcing_iqc import alerts, constants as C
from app.services.outsourcing_iqc.iqc_service import IqcService
from app.services.outsourcing_iqc.performance_service import (
    PerformanceService,
    compute_overall,
)
from app.services.outsourcing_iqc.stage_service import StageService

pytestmark = pytest.mark.unit


def _user(user_id=1, tenant_id=1):
    return SimpleNamespace(id=user_id, tenant_id=tenant_id, is_superuser=True)


def _uid(prefix):
    return f"{prefix}{uuid.uuid4().hex[:8].upper()}"


def _seed(db_session, *, tenant_id=1, promised_offset=10):
    vendor = Vendor(
        tenant_id=tenant_id,
        supplier_code=_uid("OSV"),
        supplier_name="机加外协厂",
        vendor_type="OUTSOURCING",
        status="ACTIVE",
    )
    project = Project(
        tenant_id=tenant_id,
        project_code=_uid("PJ"),
        project_name="机加测试项目",
        actual_cost=Decimal("0"),
    )
    db_session.add_all([vendor, project])
    db_session.flush()
    order = OutsourcingOrder(
        tenant_id=tenant_id,
        order_no=_uid("OS"),
        vendor_id=vendor.id,
        project_id=project.id,
        order_type="MACHINING",
        order_title="精密轴外协",
        order_date=date.today(),
        required_date=date.today() + timedelta(days=promised_offset),
        total_amount=Decimal("1000.00"),
        status="APPROVED",
    )
    db_session.add(order)
    db_session.flush()
    item = OutsourcingOrderItem(
        tenant_id=tenant_id,
        order_id=order.id,
        item_no=1,
        material_code="SHAFT-001",
        material_name="精密轴",
        quantity=Decimal("10"),
        unit_price=Decimal("100"),
        amount=Decimal("1000"),
    )
    db_session.add(item)
    db_session.commit()
    return vendor, project, order


def test_alert_yellow_when_near_due_before_finish():
    today = date(2026, 12, 29)
    level = alerts.compute_alert_level(
        current_stage=C.STAGE_ROUGH,
        promised_date=today + timedelta(days=2),
        today=today,
    )
    assert level == C.ALERT_YELLOW


def test_alert_red_when_overdue_not_received():
    today = date(2026, 12, 29)
    level = alerts.compute_alert_level(
        current_stage=C.STAGE_FINISH,
        promised_date=today - timedelta(days=1),
        today=today,
    )
    assert level == C.ALERT_RED


def test_alert_none_when_received_or_far_from_due():
    today = date(2026, 12, 29)
    assert (
        alerts.compute_alert_level(
            current_stage=C.STAGE_RECEIVED,
            promised_date=today - timedelta(days=5),
            today=today,
        )
        == C.ALERT_NONE
    )
    assert (
        alerts.compute_alert_level(
            current_stage=C.STAGE_MATERIAL_PREP,
            promised_date=today + timedelta(days=10),
            today=today,
        )
        == C.ALERT_NONE
    )


def test_stage_advance_sequence(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    svc = StageService(db_session)
    track = svc.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            part_name="精密轴",
            drawing_no="DWG-001",
            drawing_version="A1",
            quantity=Decimal("10"),
            promised_date=date.today() + timedelta(days=10),
        ),
        user,
    )
    assert track.current_stage == C.STAGE_MATERIAL_PREP
    assert len(track.stage_logs) == 7

    with pytest.raises(HTTPException) as exc:
        svc.advance_stage(track.id, user, target_stage=C.STAGE_FINISH)
    assert exc.value.status_code == 422

    advanced = svc.advance_stage(track.id, user, target_stage=C.STAGE_ROUGH)
    assert advanced.current_stage == C.STAGE_ROUGH


def test_yellow_alert_on_near_due_track(db_session):
    user = _user()
    vendor, project, order = _seed(db_session, promised_offset=2)
    svc = StageService(db_session)
    track = svc.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=date.today() + timedelta(days=2),
        ),
        user,
    )
    assert track.alert_level == C.ALERT_YELLOW
    counts = svc.refresh_alerts(user)
    assert counts[C.ALERT_YELLOW] >= 1


def test_iqc_fail_requires_defect_and_disposition_flow(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    iqc = IqcService(db_session)

    with pytest.raises(HTTPException):
        iqc.create_inspection(
            IqcInspectionCreate(
                order_id=order.id,
                project_id=project.id,
                vendor_id=vendor.id,
                inspect_qty=Decimal("10"),
                qualified_qty=Decimal("7"),
                rejected_qty=Decimal("3"),
            ),
            user,
        )

    row = iqc.create_inspection(
        IqcInspectionCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            drawing_version="B2",
            inspect_qty=Decimal("10"),
            qualified_qty=Decimal("7"),
            rejected_qty=Decimal("3"),
            defect_category=C.DEFECT_DIMENSION,
            defect_description="轴径超差",
        ),
        user,
    )
    assert row.inspect_result == C.RESULT_PARTIAL

    # 让步接收缺偏离说明
    with pytest.raises(HTTPException):
        iqc.create_disposition(
            row.id,
            IqcDispositionCreate(
                disposition_type=C.DISP_CONCESSION,
                cost_amount=Decimal("100"),
                cost_party=C.PARTY_INTERNAL,
            ),
            user,
        )

    disp = iqc.create_disposition(
        row.id,
        IqcDispositionCreate(
            disposition_type=C.DISP_CONCESSION,
            deviation_note="尺寸轻微超差，不影响装配",
            cost_amount=Decimal("100"),
            cost_party=C.PARTY_INTERNAL,
        ),
        user,
    )
    assert disp.status == C.DISP_PENDING

    approved = iqc.approve_concession(
        disp.id, user, engineering_sign="Eng-Zhang"
    )
    assert approved.status == C.DISP_APPROVED
    assert approved.engineering_sign == "Eng-Zhang"


def test_supplier_rework_and_return_replace(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    iqc = IqcService(db_session)

    fail = iqc.create_inspection(
        IqcInspectionCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            inspect_qty=Decimal("5"),
            qualified_qty=Decimal("0"),
            rejected_qty=Decimal("5"),
            defect_category=C.DEFECT_SURFACE,
            is_first_pass=True,
        ),
        user,
    )
    rework = iqc.create_disposition(
        fail.id,
        IqcDispositionCreate(
            disposition_type=C.DISP_SUPPLIER_REWORK,
            rework_requirement="重新镀硬铬",
            rework_due_date=date.today() + timedelta(days=5),
            rework_cost=Decimal("200"),
            cost_amount=Decimal("200"),
            cost_party=C.PARTY_SUPPLIER,
        ),
        user,
    )
    assert rework.status == C.DISP_EXECUTED
    assert float(rework.supplier_share_amount) == 200.0

    # 第二张检验用于退货急补
    fail2 = iqc.create_inspection(
        IqcInspectionCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            inspect_qty=Decimal("2"),
            qualified_qty=Decimal("0"),
            rejected_qty=Decimal("2"),
            defect_category=C.DEFECT_MATERIAL,
            is_first_pass=True,
        ),
        user,
    )
    ret = iqc.create_disposition(
        fail2.id,
        IqcDispositionCreate(
            disposition_type=C.DISP_RETURN_REPLACE,
            cost_amount=Decimal("500"),
            cost_party=C.PARTY_SUPPLIER,
        ),
        user,
    )
    assert ret.urgent_priority == C.URGENT_HIGH
    assert ret.urgent_order_no.startswith("OUR-")


def test_tenant_isolation_on_tracks(db_session):
    user_a = _user(user_id=1, tenant_id=1)
    user_b = _user(user_id=2, tenant_id=2)
    vendor, project, order = _seed(db_session, tenant_id=1)
    svc = StageService(db_session)
    track = svc.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=date.today() + timedelta(days=7),
        ),
        user_a,
    )
    with pytest.raises(HTTPException) as exc:
        svc.get_track(track.id, user_b)
    assert exc.value.status_code == 404


def test_performance_otd_fpy_aggregation(db_session):
    user = _user()
    # 承诺交期：当月且不早于今天，保证完成日计入 OTD 准交
    promised = date.today()
    vendor, project, order = _seed(db_session, promised_offset=0)
    order.required_date = promised
    db_session.commit()
    stage = StageService(db_session)
    iqc = IqcService(db_session)
    perf = PerformanceService(db_session)

    track = stage.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=promised,
        ),
        user,
    )
    # 推进到入库（按期）
    for stage_code in C.MACHINING_STAGES[1:]:
        stage.advance_stage(track.id, user, target_stage=stage_code)

    iqc.create_inspection(
        IqcInspectionCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            inspect_qty=Decimal("10"),
            qualified_qty=Decimal("10"),
            rejected_qty=Decimal("0"),
            is_first_pass=True,
        ),
        user,
    )

    period_key = date.today().strftime("%Y-%m")
    rows = perf.evaluate_all(user, period_type="MONTH", period_key=period_key)
    assert len(rows) >= 1
    mine = next(r for r in rows if r["vendor_id"] == vendor.id)
    assert mine["otd_rate"] == 100.0
    assert mine["fpy_rate"] == 100.0
    assert mine["grade"] in ("A", "B", "C", "D")
    assert mine["rank_no"] >= 1


def test_compute_overall_pure():
    score = compute_overall(
        otd_rate=Decimal("100"),
        fpy_rate=Decimal("100"),
        quality_loss_amount=Decimal("0"),
    )
    assert score == Decimal("100.00")
    low = compute_overall(
        otd_rate=Decimal("50"),
        fpy_rate=Decimal("50"),
        quality_loss_amount=Decimal("10000"),
    )
    assert low < Decimal("60")


def test_list_tracks_pagination(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    svc = StageService(db_session)
    svc.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=date.today() + timedelta(days=8),
            part_name="板金件A",
        ),
        user,
    )
    pagination = get_pagination_params(page=1, page_size=20)
    data = svc.list_tracks(user, pagination, keyword="板金")
    assert data["total"] >= 1
    assert len(data["items"]) >= 1


def test_explicit_pass_rejected_when_quantities_fail(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    iqc = IqcService(db_session)
    with pytest.raises(HTTPException) as exc:
        iqc.create_inspection(
            IqcInspectionCreate(
                order_id=order.id,
                project_id=project.id,
                vendor_id=vendor.id,
                inspect_qty=Decimal("10"),
                qualified_qty=Decimal("0"),
                rejected_qty=Decimal("10"),
                defect_category=C.DEFECT_DIMENSION,
                inspect_result=C.RESULT_PASS,
            ),
            user,
        )
    assert exc.value.status_code == 422


def test_otd_uses_received_completed_at(db_session):
    user = _user()
    promised = date.today()
    vendor, project, order = _seed(db_session)
    order.required_date = promised
    db_session.commit()
    stage = StageService(db_session)
    track = stage.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=promised,
        ),
        user,
    )
    from datetime import datetime as dt

    for stage_code in C.MACHINING_STAGES[1:-1]:
        stage.advance_stage(track.id, user, target_stage=stage_code)
    # 实际在承诺日入库，两天后才补录
    received_at = dt.combine(promised, dt.min.time())
    stage.advance_stage(
        track.id,
        user,
        target_stage=C.STAGE_RECEIVED,
        completed_at=received_at,
    )
    # 模拟补录把 track.updated_at 推到承诺日之后
    refreshed = stage.get_track(track.id, user)
    refreshed.updated_at = dt.combine(promised + timedelta(days=2), dt.min.time())
    db_session.commit()

    period_key = date.today().strftime("%Y-%m")
    rows = PerformanceService(db_session).evaluate_all(
        user, period_type="MONTH", period_key=period_key
    )
    mine = next(r for r in rows if r["vendor_id"] == vendor.id)
    assert mine["otd_rate"] == 100.0


def test_otd_includes_untracked_overdue_order(db_session):
    user = _user()
    vendor, project, order = _seed(db_session)
    promised = date.today()
    order.required_date = promised
    db_session.commit()
    stage = StageService(db_session)
    track = stage.create_track(
        MachiningTrackCreate(
            order_id=order.id,
            project_id=project.id,
            vendor_id=vendor.id,
            promised_date=promised,
        ),
        user,
    )
    for stage_code in C.MACHINING_STAGES[1:]:
        stage.advance_stage(track.id, user, target_stage=stage_code)

    overdue = OutsourcingOrder(
        tenant_id=user.tenant_id,
        order_no=_uid("OS"),
        vendor_id=vendor.id,
        project_id=project.id,
        order_type="MACHINING",
        order_title="未追踪逾期单",
        order_date=date.today(),
        required_date=promised - timedelta(days=2)
        if promised.day > 2
        else date.today().replace(day=1),
        total_amount=Decimal("100"),
        status="APPROVED",
    )
    # 保证 required_date 落在当月且已逾期
    overdue.required_date = date.today() - timedelta(days=1)
    if overdue.required_date.month != date.today().month:
        pytest.skip("月初跨月，跳过未追踪逾期单窗口")
    db_session.add(overdue)
    db_session.commit()

    period_key = date.today().strftime("%Y-%m")
    rows = PerformanceService(db_session).evaluate_all(
        user, period_type="MONTH", period_key=period_key
    )
    mine = next(r for r in rows if r["vendor_id"] == vendor.id)
    assert mine["total_batches"] == 2
    assert mine["otd_rate"] == 50.0


def test_leaderboard_order_without_nulls_last(db_session):
    user = _user()
    vendor, _project, _order = _seed(db_session)
    period_key = date.today().strftime("%Y-%m")
    PerformanceService(db_session).evaluate_all(
        user, period_type="MONTH", period_key=period_key
    )
    board = PerformanceService(db_session).leaderboard(
        user, period_type="MONTH", period_key=period_key
    )
    assert any(row["vendor_id"] == vendor.id for row in board)
