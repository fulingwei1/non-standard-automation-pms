# -*- coding: utf-8 -*-
"""项目/看板长交期齐套评估与快照持久化。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from collections import defaultdict

from app.models.long_lead_kit import LongLeadBottleneckItem, LongLeadKitSnapshot
from app.models.material import BomItem, Material
from app.models.project import Project
from app.services.long_lead_kit.engine import (
    DEFAULT_T14_WARNING_DAYS,
    DEFAULT_T7_CRITICAL_DAYS,
    calculate_buffer_days,
    calculate_delay_days,
    determine_countdown_alert,
    determine_item_traffic_light,
    determine_project_traffic_light,
    is_long_lead_material,
    summarize_station_readiness,
)
from app.services.long_lead_kit.helpers import (
    get_assembly_attrs_map,
    get_assembly_required_date,
    get_available_qty,
    get_marks_map,
    get_open_po_context,
    get_project,
    list_project_bom_items,
    tenant_filter,
    to_decimal,
)


def _is_row_long_lead(material, mark, config) -> bool:
    lead_days = material.lead_time_days if material else None
    mark_flag = mark.is_long_lead if mark else None
    override = mark.lead_time_days_override if mark else None
    return is_long_lead_material(
        lead_days,
        threshold_days=config.lead_time_threshold_days,
        mark_is_long_lead=mark_flag,
        lead_time_override=override,
    )


def _qty_snapshot(db, bom_item, material, project_id):
    required_qty = to_decimal(bom_item.quantity)
    available = get_available_qty(db, material, bom_item.material_id)
    received = to_decimal(bom_item.received_qty)
    available_total = max(available, received)
    po_ctx = get_open_po_context(db, bom_item.material_id, project_id)
    in_transit = to_decimal(po_ctx["in_transit_qty"])
    shortage = max(Decimal("0"), required_qty - available_total - in_transit)
    is_kitted = shortage <= 0 and available_total >= required_qty
    return required_qty, available_total, in_transit, shortage, is_kitted, po_ctx


def _resolve_supplier_id(bom_item, material, po_ctx):
    supplier_id = po_ctx["supplier_id"] or bom_item.supplier_id
    if not po_ctx["supplier_name"] and material and material.default_supplier_id:
        supplier_id = material.default_supplier_id
    return supplier_id


def _config_countdown_days(config) -> tuple:
    t14 = getattr(config, "t14_warning_days", None) or DEFAULT_T14_WARNING_DAYS
    t7 = getattr(config, "t7_critical_days", None) or DEFAULT_T7_CRITICAL_DAYS
    return int(t14), int(t7)


def _build_bom_row(
    *,
    db: Session,
    bom_item: BomItem,
    material: Optional[Material],
    mark,
    config,
    assembly_date: Optional[date],
    as_of: date,
    project_id: int,
    workstation_code: str,
    is_long_lead: bool,
) -> Dict[str, Any]:
    """构建单行齐套评估（含全部 BOM 行，供工站/整机汇总）。"""
    required_qty, available_total, in_transit, shortage, is_kitted, po_ctx = _qty_snapshot(
        db, bom_item, material, project_id
    )
    required_date = bom_item.required_date or assembly_date
    eta = bom_item.expected_arrival_date or po_ctx["eta"]
    t14, t7 = _config_countdown_days(config)
    countdown = determine_countdown_alert(
        start_date=assembly_date or required_date,
        today=as_of,
        is_kitted=is_kitted,
        eta=eta,
        t14_days=t14,
        t7_days=t7,
    )
    is_critical = bool(mark.is_critical) if mark else bool(
        getattr(bom_item, "is_key_item", False) or is_long_lead
    )
    light = determine_item_traffic_light(
        is_kitted=is_kitted,
        has_purchase_order=bool(po_ctx["has_purchase_order"]),
        eta=eta,
        required_date=required_date,
        today=as_of,
        buffer_threshold_days=config.buffer_days,
        countdown_alert=countdown,
    )
    return {
        "bom_item_id": bom_item.id,
        "material_id": bom_item.material_id,
        "material_code": bom_item.material_code,
        "material_name": bom_item.material_name,
        "traffic_light": light,
        "countdown_alert": countdown,
        "required_qty": float(required_qty),
        "available_qty": float(available_total),
        "in_transit_qty": float(in_transit),
        "shortage_qty": float(shortage),
        "supplier_id": _resolve_supplier_id(bom_item, material, po_ctx),
        "supplier_name": po_ctx["supplier_name"],
        "eta": eta.isoformat() if eta else None,
        "promised_date": (
            po_ctx["promised_date"].isoformat() if po_ctx["promised_date"] else None
        ),
        "required_date": required_date.isoformat() if required_date else None,
        "delay_days": calculate_delay_days(
            eta=eta, required_date=required_date, today=as_of, is_kitted=is_kitted
        ),
        "buffer_days": (
            None
            if is_kitted
            else calculate_buffer_days(
                eta=eta, required_date=required_date, today=as_of, is_kitted=False
            )
        ),
        "assembly_stage_code": workstation_code or config.assembly_stage_code,
        "workstation_code": workstation_code or config.assembly_stage_code,
        "purchase_order_id": po_ctx["purchase_order_id"],
        "purchase_order_no": po_ctx["purchase_order_no"],
        "buyer_id": po_ctx["buyer_id"],
        "buyer_name": po_ctx["buyer_name"],
        "has_purchase_order": bool(po_ctx["has_purchase_order"]),
        "is_kitted": is_kitted,
        "is_long_lead": is_long_lead,
        "is_critical": is_critical,
    }


def _build_long_lead_row(
    *,
    db: Session,
    bom_item: BomItem,
    material: Optional[Material],
    mark,
    config,
    assembly_date: Optional[date],
    as_of: date,
    project_id: int,
    workstation_code: str = "",
) -> Optional[Dict[str, Any]]:
    if not _is_row_long_lead(material, mark, config):
        return None
    return _build_bom_row(
        db=db,
        bom_item=bom_item,
        material=material,
        mark=mark,
        config=config,
        assembly_date=assembly_date,
        as_of=as_of,
        project_id=project_id,
        workstation_code=workstation_code or config.assembly_stage_code,
        is_long_lead=True,
    )


def _calc_overall_kit_rate(
    db: Session, bom_items: List[BomItem], materials: Dict[int, Material]
) -> float:
    if not bom_items:
        return 1.0
    ready = 0
    for item in bom_items:
        required = to_decimal(item.quantity)
        if required <= 0:
            ready += 1
            continue
        material = materials.get(item.material_id) if item.material_id else None
        available = get_available_qty(db, material, item.material_id)
        received = to_decimal(item.received_qty)
        if max(available, received) >= required:
            ready += 1
    return float(ready) / float(len(bom_items))


def _persist_snapshot(
    db: Session, result: Dict[str, Any], tenant_id: Optional[int], as_of: date
) -> LongLeadKitSnapshot:
    snapshot = LongLeadKitSnapshot(
        tenant_id=tenant_id,
        project_id=result["project_id"],
        traffic_light=result["traffic_light"],
        overall_kit_rate=result["overall_kit_rate"],
        long_lead_kit_rate=result["long_lead_kit_rate"],
        total_bom_items=result["total_bom_items"],
        long_lead_item_count=result["long_lead_item_count"],
        red_count=result["red_count"],
        yellow_count=result["yellow_count"],
        green_count=result["green_count"],
        bottleneck_count=result["bottleneck_count"],
        assembly_required_date=(
            date.fromisoformat(result["assembly_required_date"])
            if result["assembly_required_date"]
            else None
        ),
        snapshot_date=as_of,
        calculated_at=datetime.utcnow(),
    )
    db.add(snapshot)
    db.commit()
    db.refresh(snapshot)
    return snapshot


def _parse_date(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value) if value else None


def _persist_bottlenecks(
    db: Session,
    snapshot: LongLeadKitSnapshot,
    bottlenecks: List[Dict[str, Any]],
    tenant_id: Optional[int],
) -> None:
    db.query(LongLeadBottleneckItem).filter(
        LongLeadBottleneckItem.project_id == snapshot.project_id,
        LongLeadBottleneckItem.status == "OPEN",
    ).update({"status": "CLOSED"}, synchronize_session=False)

    for row in bottlenecks:
        db.add(
            LongLeadBottleneckItem(
                tenant_id=tenant_id,
                project_id=snapshot.project_id,
                snapshot_id=snapshot.id,
                bom_item_id=row.get("bom_item_id"),
                material_id=row["material_id"],
                material_code=row["material_code"],
                material_name=row["material_name"],
                traffic_light=row["traffic_light"],
                required_qty=row["required_qty"],
                available_qty=row["available_qty"],
                in_transit_qty=row["in_transit_qty"],
                shortage_qty=row["shortage_qty"],
                supplier_id=row.get("supplier_id"),
                supplier_name=row.get("supplier_name"),
                eta=_parse_date(row.get("eta")),
                promised_date=_parse_date(row.get("promised_date")),
                required_date=_parse_date(row.get("required_date")),
                delay_days=row.get("delay_days") or 0,
                buffer_days=row.get("buffer_days") or 0,
                assembly_stage_code=row.get("assembly_stage_code") or "S5",
                purchase_order_id=row.get("purchase_order_id"),
                purchase_order_no=row.get("purchase_order_no"),
                buyer_id=row.get("buyer_id"),
                buyer_name=row.get("buyer_name"),
                has_purchase_order=row.get("has_purchase_order") or False,
                is_kitted=row.get("is_kitted") or False,
                status="OPEN",
            )
        )
    db.commit()


def evaluate_project(
    db: Session,
    project_id: int,
    *,
    config,
    tenant_id: Optional[int] = None,
    persist: bool = True,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    project = get_project(db, project_id, tenant_id)
    as_of = today or date.today()
    assembly_date = get_assembly_required_date(
        db, project_id, config.assembly_stage_code
    )
    bom_items = list_project_bom_items(db, project_id)
    material_ids = [i.material_id for i in bom_items if i.material_id]
    marks = get_marks_map(db, material_ids, tenant_id)
    attrs_map = get_assembly_attrs_map(db, [i.id for i in bom_items])
    materials: Dict[int, Material] = {}
    if material_ids:
        for mat in db.query(Material).filter(Material.id.in_(material_ids)).all():
            materials[mat.id] = mat

    all_rows: List[Dict[str, Any]] = []
    long_lead_rows: List[Dict[str, Any]] = []
    for bom_item in bom_items:
        material = materials.get(bom_item.material_id) if bom_item.material_id else None
        mark = marks.get(bom_item.material_id) if bom_item.material_id else None
        attrs = attrs_map.get(bom_item.id)
        ws = (
            (attrs.assembly_stage if attrs else None)
            or config.assembly_stage_code
            or "S5"
        )
        is_ll = _is_row_long_lead(material, mark, config)
        row = _build_bom_row(
            db=db,
            bom_item=bom_item,
            material=material,
            mark=mark,
            config=config,
            assembly_date=assembly_date,
            as_of=as_of,
            project_id=project_id,
            workstation_code=ws,
            is_long_lead=is_ll,
        )
        all_rows.append(row)
        if is_ll:
            long_lead_rows.append(row)

    result = _compose_project_result(
        db=db,
        project=project,
        tenant_id=tenant_id,
        config=config,
        bom_items=bom_items,
        materials=materials,
        long_lead_rows=long_lead_rows,
        all_rows=all_rows,
        assembly_date=assembly_date,
        as_of=as_of,
    )
    if persist:
        snapshot = _persist_snapshot(db, result, tenant_id, as_of)
        result["snapshot_id"] = snapshot.id
        _persist_bottlenecks(db, snapshot, result["bottlenecks"], tenant_id)
    return result


def _compose_project_result(
    *,
    db,
    project,
    tenant_id,
    config,
    bom_items,
    materials,
    long_lead_rows,
    all_rows,
    assembly_date,
    as_of,
) -> Dict[str, Any]:
    lights = [r["traffic_light"] for r in long_lead_rows]
    long_lead_count = len(long_lead_rows)
    kitted = sum(1 for r in long_lead_rows if r["is_kitted"])
    bottlenecks = [
        r
        for r in long_lead_rows
        if r["traffic_light"] in ("RED", "YELLOW") and not r["is_kitted"]
    ]
    bottlenecks.sort(key=lambda x: (-x["delay_days"], -x["shortage_qty"]))

    # 工站维度汇总
    by_station: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for row in all_rows:
        by_station[row.get("workstation_code") or "DEFAULT"].append(row)
    station_readiness = []
    for ws, rows in sorted(by_station.items()):
        summary = summarize_station_readiness(rows, start_date=assembly_date)
        summary["workstation_code"] = ws
        # T-14/T-7 未齐套瓶颈清单
        summary["countdown_alerts"] = [
            {
                "material_id": r.get("material_id"),
                "material_code": r.get("material_code"),
                "material_name": r.get("material_name"),
                "countdown_alert": r.get("countdown_alert"),
                "traffic_light": r.get("traffic_light"),
                "eta": r.get("eta"),
                "required_date": r.get("required_date"),
                "delay_days": r.get("delay_days"),
            }
            for r in rows
            if r.get("countdown_alert") in ("T14", "T7") and not r.get("is_kitted")
        ]
        station_readiness.append(summary)

    machine_readiness = summarize_station_readiness(all_rows, start_date=assembly_date)
    machine_readiness["workstation_code"] = "MACHINE"
    t14_alerts = [
        r for r in all_rows if r.get("countdown_alert") == "T14" and not r.get("is_kitted")
    ]
    t7_alerts = [
        r for r in all_rows if r.get("countdown_alert") == "T7" and not r.get("is_kitted")
    ]
    t14, t7 = _config_countdown_days(config)

    return {
        "project_id": project.id,
        "project_code": getattr(project, "code", None),
        "project_name": getattr(project, "name", None),
        "tenant_id": tenant_id,
        "traffic_light": determine_project_traffic_light(lights),
        "overall_kit_rate": round(_calc_overall_kit_rate(db, bom_items, materials), 4),
        "physical_kit_rate": machine_readiness["physical_kit_rate"],
        "critical_kit_rate": machine_readiness["critical_kit_rate"],
        "long_lead_kit_rate": round(
            (float(kitted) / float(long_lead_count)) if long_lead_count else 1.0, 4
        ),
        "latest_kit_date": machine_readiness["latest_kit_date"],
        "stop_line_delay_days": machine_readiness["stop_line_delay_days"],
        "total_bom_items": len(bom_items),
        "long_lead_item_count": long_lead_count,
        "red_count": sum(1 for x in lights if x == "RED"),
        "yellow_count": sum(1 for x in lights if x == "YELLOW"),
        "green_count": sum(1 for x in lights if x == "GREEN"),
        "bottleneck_count": len(bottlenecks),
        "assembly_required_date": (
            assembly_date.isoformat() if assembly_date else None
        ),
        "snapshot_date": as_of.isoformat(),
        "config": {
            "lead_time_threshold_days": config.lead_time_threshold_days,
            "buffer_days": config.buffer_days,
            "assembly_stage_code": config.assembly_stage_code,
            "t14_warning_days": t14,
            "t7_critical_days": t7,
        },
        "long_lead_items": long_lead_rows,
        "bottlenecks": bottlenecks,
        "station_readiness": station_readiness,
        "machine_readiness": machine_readiness,
        "t14_alerts": t14_alerts,
        "t7_alerts": t7_alerts,
    }


def evaluate_board(
    db: Session,
    *,
    config_loader,
    tenant_id: Optional[int] = None,
    traffic_light: Optional[str] = None,
    project_id: Optional[int] = None,
    buyer_id: Optional[int] = None,
    min_delay_days: Optional[int] = None,
    persist: bool = False,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    query = db.query(Project)
    query = tenant_filter(query, Project, tenant_id)
    if project_id:
        query = query.filter(Project.id == project_id)
    projects = query.order_by(Project.id.desc()).limit(200).all()
    config = config_loader(tenant_id)

    project_rows: List[Dict[str, Any]] = []
    all_bottlenecks: List[Dict[str, Any]] = []
    summary = {"RED": 0, "YELLOW": 0, "GREEN": 0}

    for project in projects:
        status_val = str(getattr(project, "status", "") or "").upper()
        if status_val in ("CLOSED", "CANCELLED", "COMPLETED", "ARCHIVED"):
            continue
        evaluated = evaluate_project(
            db,
            project.id,
            config=config,
            tenant_id=tenant_id,
            persist=persist,
            today=today,
        )
        light = evaluated["traffic_light"]
        summary[light] = summary.get(light, 0) + 1
        if traffic_light and light != traffic_light.upper():
            continue
        project_rows.append(
            {
                "project_id": evaluated["project_id"],
                "project_code": evaluated["project_code"],
                "project_name": evaluated["project_name"],
                "traffic_light": light,
                "overall_kit_rate": evaluated["overall_kit_rate"],
                "physical_kit_rate": evaluated.get("physical_kit_rate"),
                "critical_kit_rate": evaluated.get("critical_kit_rate"),
                "long_lead_kit_rate": evaluated["long_lead_kit_rate"],
                "latest_kit_date": evaluated.get("latest_kit_date"),
                "stop_line_delay_days": evaluated.get("stop_line_delay_days", 0),
                "red_count": evaluated["red_count"],
                "yellow_count": evaluated["yellow_count"],
                "green_count": evaluated["green_count"],
                "bottleneck_count": evaluated["bottleneck_count"],
                "t14_count": len(evaluated.get("t14_alerts") or []),
                "t7_count": len(evaluated.get("t7_alerts") or []),
                "assembly_required_date": evaluated["assembly_required_date"],
                "station_readiness": evaluated.get("station_readiness") or [],
            }
        )
        for bn in evaluated["bottlenecks"]:
            bn_row = {
                **bn,
                "project_id": project.id,
                "project_code": evaluated["project_code"],
                "project_name": evaluated["project_name"],
            }
            if buyer_id and bn_row.get("buyer_id") != buyer_id:
                continue
            if min_delay_days is not None and (bn_row.get("delay_days") or 0) < min_delay_days:
                continue
            all_bottlenecks.append(bn_row)

    all_bottlenecks.sort(
        key=lambda x: (-(x.get("delay_days") or 0), -(x.get("shortage_qty") or 0))
    )
    return {
        "summary": {
            "project_count": len(project_rows),
            "red_projects": summary.get("RED", 0),
            "yellow_projects": summary.get("YELLOW", 0),
            "green_projects": summary.get("GREEN", 0),
            "bottleneck_count": len(all_bottlenecks),
        },
        "projects": project_rows,
        "bottlenecks": all_bottlenecks[:100],
        "filters": {
            "traffic_light": traffic_light,
            "project_id": project_id,
            "buyer_id": buyer_id,
            "min_delay_days": min_delay_days,
        },
    }
