# -*- coding: utf-8 -*-
"""报废处置台账与汇总。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy import func

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.rd_project import RdProject
from app.models.rd_prototype import (
    RdPrototype,
    RdPrototypeMovement,
    RdPrototypeStatusLog,
    RdScrapDisposal,
)
from app.models.user import User
from app.utils.number_generator import generate_sequential_no

from .base import RdPrototypeBaseService
from .constants import DISPOSAL_METHODS


class ScrapOpsMixin(RdPrototypeBaseService):
    """报废处置与汇总。"""

    def create_scrap(self, data: Dict[str, Any], user: User) -> RdScrapDisposal:
        tenant_id = self._require_tenant(user)
        if tenant_id is None:
            raise HTTPException(status_code=403, detail="超管需指定租户后操作")
        self._validate_rd_project(data.get("rd_project_id"), user)
        prototype_id = data.get("prototype_id")
        book_cost = data.get("book_cost")
        if prototype_id:
            prototype = self._get_prototype(prototype_id, user)
            if book_cost is None:
                book_cost = prototype.material_cost
            if not data.get("rd_project_id"):
                data["rd_project_id"] = prototype.rd_project_id

        method = data.get("disposal_method")
        if method and method not in DISPOSAL_METHODS:
            raise HTTPException(status_code=422, detail="无效的处置方式")

        scrap_no = generate_sequential_no(
            self.db, RdScrapDisposal, "scrap_no", "RDS", separator="-"
        )
        item = RdScrapDisposal(
            tenant_id=tenant_id,
            scrap_no=scrap_no,
            rd_project_id=data.get("rd_project_id"),
            prototype_id=prototype_id,
            scrap_reason=data["scrap_reason"],
            technical_conclusion=data.get("technical_conclusion"),
            book_cost=book_cost or Decimal("0"),
            residual_value_assessed=data.get("residual_value_assessed")
            or Decimal("0"),
            disposal_method=method,
            status="DRAFT",
            remark=data.get("remark"),
            created_by=user.id,
        )
        self.db.add(item)
        self.db.commit()
        self.db.refresh(item)
        return item

    def update_scrap(
        self, scrap_id: int, data: Dict[str, Any], user: User
    ) -> RdScrapDisposal:
        item = self._get_scrap(scrap_id, user)
        if item.status != "DRAFT":
            raise HTTPException(status_code=400, detail="仅草稿可编辑")
        if "rd_project_id" in data:
            self._validate_rd_project(data.get("rd_project_id"), user)
        if data.get("prototype_id"):
            self._get_prototype(data["prototype_id"], user)
        method = data.get("disposal_method")
        if method and method not in DISPOSAL_METHODS:
            raise HTTPException(status_code=422, detail="无效的处置方式")
        for field in (
            "rd_project_id",
            "prototype_id",
            "scrap_reason",
            "technical_conclusion",
            "book_cost",
            "residual_value_assessed",
            "disposal_method",
            "remark",
        ):
            if field in data and data[field] is not None:
                setattr(item, field, data[field])
        self.db.commit()
        self.db.refresh(item)
        return item

    def submit_scrap(self, scrap_id: int, user: User) -> RdScrapDisposal:
        item = self._get_scrap(scrap_id, user)
        if item.status != "DRAFT":
            raise HTTPException(status_code=400, detail="仅草稿可提交审批")
        item.status = "PENDING"
        item.submitted_by = user.id
        item.submitted_at = datetime.now()
        self.db.commit()
        self.db.refresh(item)
        return item

    def approve_scrap(
        self, scrap_id: int, data: Dict[str, Any], user: User
    ) -> RdScrapDisposal:
        item = self._get_scrap(scrap_id, user)
        if item.status != "PENDING":
            raise HTTPException(status_code=400, detail="仅待审批单据可审批")
        if item.submitted_by == user.id and not getattr(user, "is_superuser", False):
            raise HTTPException(status_code=400, detail="提交人不可自行审批")
        item.approved_by = user.id
        item.approved_at = datetime.now()
        item.approval_remark = data.get("approval_remark")
        item.status = "APPROVED" if data.get("approved") else "DRAFT"
        self.db.commit()
        self.db.refresh(item)
        return item

    def dispose_scrap(
        self, scrap_id: int, data: Dict[str, Any], user: User
    ) -> RdScrapDisposal:
        item = self._get_scrap(scrap_id, user)
        if item.status != "APPROVED":
            raise HTTPException(status_code=400, detail="仅已审批单据可处置")
        method = data.get("disposal_method")
        if method not in DISPOSAL_METHODS:
            raise HTTPException(status_code=422, detail="无效的处置方式")
        now = datetime.now()
        item.disposal_method = method
        item.residual_received_amount = data.get("residual_received_amount") or Decimal(
            "0"
        )
        item.voucher_no = data.get("voucher_no")
        item.attachment_refs = data.get("attachment_refs")
        if data.get("remark"):
            item.remark = data["remark"]
        item.status = "DISPOSED"
        item.disposed_by = user.id
        item.disposed_at = now
        self._mark_prototype_scrapped(item, user, now)
        self.db.commit()
        self.db.refresh(item)
        return item

    def _mark_prototype_scrapped(
        self, item: RdScrapDisposal, user: User, now: datetime
    ) -> None:
        if not item.prototype_id:
            return
        prototype = self._get_prototype(item.prototype_id, user)
        if prototype.status == "SCRAPPED":
            return
        from_status = prototype.status
        prototype.status = "SCRAPPED"
        self.db.add(
            RdPrototypeStatusLog(
                tenant_id=prototype.tenant_id,
                prototype_id=prototype.id,
                from_status=from_status,
                to_status="SCRAPPED",
                changed_by=user.id,
                changed_at=now,
                approval_ref=item.scrap_no,
                basis_note="报废处置闭环",
            )
        )
        self.db.add(
            RdPrototypeMovement(
                tenant_id=prototype.tenant_id,
                prototype_id=prototype.id,
                movement_type="DISPOSITION",
                from_location=prototype.storage_location,
                to_location=prototype.storage_location,
                note=f"报废处置 {item.scrap_no}",
                recorded_by=user.id,
                recorded_at=now,
            )
        )

    def get_scrap(self, scrap_id: int, user: User) -> RdScrapDisposal:
        return self._get_scrap(scrap_id, user)

    def list_scraps(
        self,
        user: User,
        *,
        keyword: Optional[str] = None,
        status_filter: Optional[str] = None,
        rd_project_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Tuple[List[RdScrapDisposal], int]:
        query = self.db.query(RdScrapDisposal)
        query = self._tenant_filter(query, RdScrapDisposal, user)
        if status_filter:
            query = query.filter(RdScrapDisposal.status == status_filter)
        if rd_project_id:
            query = query.filter(RdScrapDisposal.rd_project_id == rd_project_id)
        query = apply_keyword_filter(
            query,
            RdScrapDisposal,
            keyword or "",
            ["scrap_no", "scrap_reason", "voucher_no", "technical_conclusion"],
        )
        total = query.count()
        rows = apply_pagination(
            query.order_by(RdScrapDisposal.id.desc()), offset, limit
        ).all()
        return rows, total

    def summary(
        self,
        user: User,
        *,
        rd_project_id: Optional[int] = None,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        proto_q = self.db.query(RdPrototype).filter(RdPrototype.is_active.is_(True))
        proto_q = self._tenant_filter(proto_q, RdPrototype, user)
        scrap_q = self.db.query(RdScrapDisposal)
        scrap_q = self._tenant_filter(scrap_q, RdScrapDisposal, user)
        if rd_project_id:
            proto_q = proto_q.filter(RdPrototype.rd_project_id == rd_project_id)
            scrap_q = scrap_q.filter(RdScrapDisposal.rd_project_id == rd_project_id)
        if date_from:
            proto_q = proto_q.filter(RdPrototype.inbound_date >= date_from)
            scrap_q = scrap_q.filter(
                func.date(RdScrapDisposal.created_at) >= date_from
            )
        if date_to:
            proto_q = proto_q.filter(RdPrototype.inbound_date <= date_to)
            scrap_q = scrap_q.filter(func.date(RdScrapDisposal.created_at) <= date_to)

        prototypes = proto_q.all()
        scraps = scrap_q.all()
        project_ids = {p.rd_project_id for p in prototypes if p.rd_project_id} | {
            s.rd_project_id for s in scraps if s.rd_project_id
        }
        projects = {}
        if project_ids:
            rows = self.db.query(RdProject).filter(RdProject.id.in_(project_ids)).all()
            projects = {r.id: r for r in rows}

        grouped: Dict[Optional[int], Dict[str, Any]] = {}
        for proto in prototypes:
            bucket = self._bucket(grouped, proto.rd_project_id, projects)
            bucket["prototype_count"] += 1
            bucket["total_material_cost"] += proto.material_cost or Decimal("0")
            bucket["status_breakdown"][proto.status] = (
                bucket["status_breakdown"].get(proto.status, 0) + 1
            )
        for scrap in scraps:
            bucket = self._bucket(grouped, scrap.rd_project_id, projects)
            bucket["scrap_total_book_cost"] += scrap.book_cost or Decimal("0")
            bucket["scrap_residual_received"] += scrap.residual_received_amount or Decimal(
                "0"
            )

        result = []
        for bucket in grouped.values():
            book = bucket["scrap_total_book_cost"]
            received = bucket["scrap_residual_received"]
            if book and book > 0:
                bucket["residual_recovery_rate"] = float(received / book)
            total_count = bucket["prototype_count"] or 0
            bucket["disposition_ratio"] = (
                {k: round(v / total_count, 4) for k, v in bucket["status_breakdown"].items()}
                if total_count
                else {}
            )
            result.append(bucket)
        return result

    def _bucket(
        self,
        grouped: Dict[Optional[int], Dict[str, Any]],
        key: Optional[int],
        projects: Dict[int, RdProject],
    ) -> Dict[str, Any]:
        return grouped.setdefault(
            key,
            {
                "rd_project_id": key,
                "rd_project_no": getattr(projects.get(key), "project_no", None),
                "rd_project_name": getattr(projects.get(key), "project_name", None),
                "prototype_count": 0,
                "total_material_cost": Decimal("0"),
                "status_breakdown": {},
                "scrap_total_book_cost": Decimal("0"),
                "scrap_residual_received": Decimal("0"),
                "residual_recovery_rate": None,
            },
        )
