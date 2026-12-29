# -*- coding: utf-8 -*-
"""工单/工位/物料二维码解析与生成"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.material import Material
from app.models.production.work_order import WorkOrder
from app.models.production.workshop import Workstation
from app.schemas.mobile_workshop import QRContentResponse, ScanResolveResponse

_PREFIX_RE = re.compile(r"^(WO|WS|MAT)[:：]\s*(.+)$", re.IGNORECASE)


class MobileWorkshopQRService:
    """统一扫码解析与二维码内容生成"""

    def __init__(self, db: Session, tenant_id: Optional[int] = None):
        self.db = db
        self.tenant_id = tenant_id

    def resolve(self, raw: str) -> ScanResolveResponse:
        scan_type, code, extra = self._parse_raw(raw)
        if scan_type == "WO":
            return self._resolve_work_order(code, extra)
        if scan_type == "WS":
            return self._resolve_workstation(code, extra)
        if scan_type == "MAT":
            return self._resolve_material(code, extra)
        return ScanResolveResponse(
            scan_type="UNKNOWN",
            code=code or raw.strip(),
            message="无法识别的扫码内容，请确认二维码格式",
        )

    def build_work_order_qr(self, work_order_id: int) -> QRContentResponse:
        order = self._get_work_order(work_order_id)
        content = f"WO:{order.work_order_no}"
        payload = {
            "type": "WO",
            "id": order.id,
            "work_order_no": order.work_order_no,
            "task_name": order.task_name,
        }
        return QRContentResponse(
            entity_type="WO",
            entity_id=order.id,
            code=order.work_order_no,
            qr_content=content,
            payload=payload,
        )

    def build_workstation_qr(self, workstation_id: int) -> QRContentResponse:
        station = self._get_workstation(workstation_id)
        content = f"WS:{station.workstation_code}"
        payload = {
            "type": "WS",
            "id": station.id,
            "workstation_code": station.workstation_code,
            "workstation_name": station.workstation_name,
            "workshop_id": station.workshop_id,
        }
        return QRContentResponse(
            entity_type="WS",
            entity_id=station.id,
            code=station.workstation_code,
            qr_content=content,
            payload=payload,
        )

    def _parse_raw(self, raw: str) -> Tuple[str, str, Dict[str, Any]]:
        text = (raw or "").strip()
        if not text:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="扫码内容不能为空",
            )

        # JSON payload
        if text.startswith("{") and text.endswith("}"):
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = None
            if isinstance(data, dict):
                return self._parse_json_payload(data)

        # Prefixed WO:/WS:/MAT:
        match = _PREFIX_RE.match(text)
        if match:
            return match.group(1).upper(), match.group(2).strip(), {}

        # Pure work-order-like / workstation-like codes
        upper = text.upper()
        if upper.startswith("WO") or re.match(r"^WO[\-_]", upper):
            return "WO", text, {}
        if upper.startswith("WS") or re.match(r"^WS[\-_]", upper):
            return "WS", text, {}
        if upper.startswith("MAT") or re.match(r"^M[\-_]", upper):
            return "MAT", text, {}

        # Heuristic: try WO first by exact number, then WS, then MAT
        if self._find_work_order(text):
            return "WO", text, {}
        if self._find_workstation(text):
            return "WS", text, {}
        if self._find_material(text):
            return "MAT", text, {}
        return "UNKNOWN", text, {}

    def _parse_json_payload(self, data: Dict[str, Any]) -> Tuple[str, str, Dict[str, Any]]:
        type_raw = str(data.get("type") or data.get("scan_type") or "").upper()
        if type_raw in {"WO", "WORK_ORDER", "WORKORDER"}:
            code = str(
                data.get("work_order_no")
                or data.get("code")
                or data.get("no")
                or ""
            ).strip()
            return "WO", code, data
        if type_raw in {"WS", "WORKSTATION"}:
            code = str(
                data.get("workstation_code")
                or data.get("code")
                or data.get("no")
                or ""
            ).strip()
            return "WS", code, data
        if type_raw in {"MAT", "MATERIAL"}:
            code = str(
                data.get("material_code")
                or data.get("code")
                or data.get("no")
                or ""
            ).strip()
            return "MAT", code, data

        if data.get("work_order_no") or data.get("work_order_id"):
            code = str(data.get("work_order_no") or data.get("work_order_id")).strip()
            return "WO", code, data
        if data.get("workstation_code") or data.get("workstation_id"):
            code = str(
                data.get("workstation_code") or data.get("workstation_id")
            ).strip()
            return "WS", code, data
        if data.get("material_code") or data.get("material_id"):
            code = str(data.get("material_code") or data.get("material_id")).strip()
            return "MAT", code, data
        return "UNKNOWN", json.dumps(data, ensure_ascii=False), data

    def _tenant_filter(self, query, model):
        if self.tenant_id is None:
            return query
        if hasattr(model, "tenant_id"):
            return query.filter(
                (model.tenant_id == self.tenant_id) | (model.tenant_id.is_(None))
            )
        return query

    def _find_work_order(self, code: str) -> Optional[WorkOrder]:
        if not code:
            return None
        query = self.db.query(WorkOrder).filter(WorkOrder.work_order_no == code)
        query = self._tenant_filter(query, WorkOrder)
        order = query.first()
        if order:
            return order
        if code.isdigit():
            query = self.db.query(WorkOrder).filter(WorkOrder.id == int(code))
            query = self._tenant_filter(query, WorkOrder)
            return query.first()
        return None

    def _find_workstation(self, code: str) -> Optional[Workstation]:
        if not code:
            return None
        query = self.db.query(Workstation).filter(Workstation.workstation_code == code)
        query = self._tenant_filter(query, Workstation)
        station = query.first()
        if station:
            return station
        if code.isdigit():
            query = self.db.query(Workstation).filter(Workstation.id == int(code))
            query = self._tenant_filter(query, Workstation)
            return query.first()
        return None

    def _find_material(self, code: str) -> Optional[Material]:
        if not code:
            return None
        query = self.db.query(Material).filter(Material.material_code == code)
        query = self._tenant_filter(query, Material)
        material = query.first()
        if material:
            return material
        if code.isdigit():
            query = self.db.query(Material).filter(Material.id == int(code))
            query = self._tenant_filter(query, Material)
            return query.first()
        return None

    def _get_work_order(self, work_order_id: int) -> WorkOrder:
        query = self.db.query(WorkOrder).filter(WorkOrder.id == work_order_id)
        query = self._tenant_filter(query, WorkOrder)
        order = query.first()
        if not order:
            raise HTTPException(status_code=404, detail="工单不存在")
        return order

    def _get_workstation(self, workstation_id: int) -> Workstation:
        query = self.db.query(Workstation).filter(Workstation.id == workstation_id)
        query = self._tenant_filter(query, Workstation)
        station = query.first()
        if not station:
            raise HTTPException(status_code=404, detail="工位不存在")
        return station

    def _resolve_work_order(self, code: str, extra: Dict[str, Any]) -> ScanResolveResponse:
        order = None
        if extra.get("id") or extra.get("work_order_id"):
            try:
                oid = int(extra.get("id") or extra.get("work_order_id"))
                order = self._get_work_order(oid)
            except (TypeError, ValueError, HTTPException):
                order = None
        if not order:
            order = self._find_work_order(code)
        if not order:
            raise HTTPException(status_code=404, detail=f"未找到工单: {code}")
        entity = {
            "id": order.id,
            "work_order_no": order.work_order_no,
            "task_name": order.task_name,
            "status": order.status,
            "project_id": order.project_id,
            "workshop_id": order.workshop_id,
            "workstation_id": order.workstation_id,
            "plan_qty": order.plan_qty,
            "progress": order.progress,
        }
        navigate = f"/mobile/scan-start?workOrderId={order.id}"
        if order.status in {"STARTED", "PAUSED"}:
            navigate = f"/mobile/progress-report?workOrderId={order.id}"
        return ScanResolveResponse(
            scan_type="WO",
            code=order.work_order_no,
            entity_id=order.id,
            entity=entity,
            navigate_to=navigate,
        )

    def _resolve_workstation(self, code: str, extra: Dict[str, Any]) -> ScanResolveResponse:
        station = None
        if extra.get("id") or extra.get("workstation_id"):
            try:
                sid = int(extra.get("id") or extra.get("workstation_id"))
                station = self._get_workstation(sid)
            except (TypeError, ValueError, HTTPException):
                station = None
        if not station:
            station = self._find_workstation(code)
        if not station:
            raise HTTPException(status_code=404, detail=f"未找到工位: {code}")
        entity = {
            "id": station.id,
            "workstation_code": station.workstation_code,
            "workstation_name": station.workstation_name,
            "workshop_id": station.workshop_id,
            "status": station.status,
            "current_work_order_id": station.current_work_order_id,
        }
        navigate = (
            f"/mobile/exception-report?workstationId={station.id}"
            f"&workstationCode={station.workstation_code}"
        )
        if station.current_work_order_id:
            navigate += f"&workOrderId={station.current_work_order_id}"
        return ScanResolveResponse(
            scan_type="WS",
            code=station.workstation_code,
            entity_id=station.id,
            entity=entity,
            navigate_to=navigate,
        )

    def _resolve_material(self, code: str, extra: Dict[str, Any]) -> ScanResolveResponse:
        material = None
        if extra.get("id") or extra.get("material_id"):
            try:
                mid = int(extra.get("id") or extra.get("material_id"))
                query = self.db.query(Material).filter(Material.id == mid)
                query = self._tenant_filter(query, Material)
                material = query.first()
            except (TypeError, ValueError):
                material = None
        if not material:
            material = self._find_material(code)
        if not material:
            raise HTTPException(status_code=404, detail=f"未找到物料: {code}")
        entity = {
            "id": material.id,
            "material_code": material.material_code,
            "material_name": material.material_name,
            "unit": getattr(material, "unit", None),
        }
        return ScanResolveResponse(
            scan_type="MAT",
            code=material.material_code,
            entity_id=material.id,
            entity=entity,
            navigate_to=f"/mobile/shortage-report?materialId={material.id}",
        )
