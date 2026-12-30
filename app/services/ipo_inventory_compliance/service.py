# -*- coding: utf-8 -*-
"""IPO 存货账实核查服务。"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.common.query_filters import apply_pagination
from app.models.ipo_inventory_compliance import (
    IpoInventoryAuditFinding,
    IpoInventoryAuditSnapshot,
    IpoInventoryTenantConfig,
    IpoStocktakeVariance,
)
from app.services.ipo_inventory_compliance.constants import (
    AGING_BUCKETS,
    BUCKET_LABELS,
    CATEGORY_SHIPPED_OVERDUE,
    CONSUMPTION_CATEGORIES,
    DEFAULT_OVER_BOM_PCT,
    DEFAULT_OVERDUE_DAYS,
    DEFAULT_STALE_DAYS_180,
    DEFAULT_STALE_DAYS_365,
    money,
    qty,
    rate_value,
    to_date,
)
from app.services.ipo_inventory_compliance.scanners import (
    scan_abnormal_consumption,
    scan_shipped_goods,
    scan_stale_and_in_transit,
)
from app.utils.number_generator import generate_sequential_no


class IpoInventoryComplianceService:
    """存货合规盘点与异常耗用核查。"""

    def __init__(self, db: Session, tenant_id: int):
        if tenant_id is None:
            raise ValueError("缺少租户上下文")
        self.db = db
        self.tenant_id = tenant_id

    def get_or_create_config(self) -> IpoInventoryTenantConfig:
        cfg = (
            self.db.query(IpoInventoryTenantConfig)
            .filter(IpoInventoryTenantConfig.tenant_id == self.tenant_id)
            .first()
        )
        if cfg:
            return cfg
        cfg = IpoInventoryTenantConfig(
            tenant_id=self.tenant_id,
            overdue_days_threshold=DEFAULT_OVERDUE_DAYS,
            over_bom_pct_threshold=DEFAULT_OVER_BOM_PCT,
            stale_days_180=DEFAULT_STALE_DAYS_180,
            stale_days_365=DEFAULT_STALE_DAYS_365,
            is_active=True,
        )
        self.db.add(cfg)
        self.db.commit()
        self.db.refresh(cfg)
        return cfg

    def run_snapshot(
        self,
        as_of_date: Optional[date] = None,
        created_by: Optional[int] = None,
        notes: Optional[str] = None,
    ) -> IpoInventoryAuditSnapshot:
        as_of = as_of_date or date.today()
        cfg = self.get_or_create_config()
        overdue_days = int(cfg.overdue_days_threshold or DEFAULT_OVERDUE_DAYS)
        over_bom = rate_value(cfg.over_bom_pct_threshold or DEFAULT_OVER_BOM_PCT)
        stale_180 = int(cfg.stale_days_180 or DEFAULT_STALE_DAYS_180)
        stale_365 = int(cfg.stale_days_365 or DEFAULT_STALE_DAYS_365)

        shipped = scan_shipped_goods(self.db, self.tenant_id, as_of, overdue_days)
        stale, stale_amt, total_amt = scan_stale_and_in_transit(
            self.db, self.tenant_id, as_of, stale_180, stale_365
        )
        consumption = scan_abnormal_consumption(
            self.db, self.tenant_id, as_of, over_bom
        )

        open_variances = (
            self.db.query(IpoStocktakeVariance)
            .filter(
                IpoStocktakeVariance.tenant_id == self.tenant_id,
                IpoStocktakeVariance.status.in_(("OPEN", "EXPLAINED")),
            )
            .count()
        )

        all_findings = shipped + stale + consumption
        shipped_balance = money(sum((f.get("amount") or 0) for f in shipped))
        overdue_count = sum(1 for f in shipped if f.get("is_red_flag"))
        stale_ratio = (
            rate_value(stale_amt / total_amt) if total_amt > 0 else rate_value(0)
        )
        consumption_alerts = sum(1 for f in consumption if f.get("is_red_flag"))

        snapshot_no = generate_sequential_no(
            self.db,
            IpoInventoryAuditSnapshot,
            "snapshot_no",
            "IIC",
            tenant_id=self.tenant_id,
        )
        snap = IpoInventoryAuditSnapshot(
            tenant_id=self.tenant_id,
            snapshot_no=snapshot_no,
            as_of_date=as_of,
            status="READY",
            shipped_balance=shipped_balance,
            overdue_count=overdue_count,
            stale_ratio=stale_ratio,
            variance_count=open_variances,
            consumption_alert_count=consumption_alerts,
            finding_count=len(all_findings),
            notes=notes,
            created_by=created_by,
        )
        self.db.add(snap)
        self.db.flush()

        for row in all_findings:
            self.db.add(
                IpoInventoryAuditFinding(
                    tenant_id=self.tenant_id,
                    snapshot_id=snap.id,
                    category=row["category"],
                    aging_bucket=row.get("aging_bucket"),
                    project_id=row.get("project_id"),
                    customer_id=row.get("customer_id"),
                    material_id=row.get("material_id"),
                    ref_type=row.get("ref_type"),
                    ref_id=row.get("ref_id"),
                    ref_no=row.get("ref_no"),
                    title=row["title"],
                    project_code=row.get("project_code"),
                    customer_name=row.get("customer_name"),
                    material_code=row.get("material_code"),
                    material_name=row.get("material_name"),
                    qty=row.get("qty"),
                    amount=money(row.get("amount") or 0),
                    aging_days=row.get("aging_days"),
                    is_red_flag=bool(row.get("is_red_flag")),
                    impairment_hint=row.get("impairment_hint"),
                    detail=row.get("detail"),
                )
            )
        self.db.commit()
        self.db.refresh(snap)
        return snap

    def list_snapshots(
        self, offset: int = 0, limit: int = 20
    ) -> tuple[List[IpoInventoryAuditSnapshot], int]:
        q = (
            self.db.query(IpoInventoryAuditSnapshot)
            .filter(IpoInventoryAuditSnapshot.tenant_id == self.tenant_id)
            .order_by(IpoInventoryAuditSnapshot.id.desc())
        )
        total = q.count()
        items = apply_pagination(q, offset, limit).all()
        return items, total

    def get_snapshot(self, snapshot_id: int) -> IpoInventoryAuditSnapshot:
        snap = (
            self.db.query(IpoInventoryAuditSnapshot)
            .filter(
                IpoInventoryAuditSnapshot.tenant_id == self.tenant_id,
                IpoInventoryAuditSnapshot.id == snapshot_id,
            )
            .first()
        )
        if not snap:
            raise ValueError("核查快照不存在")
        return snap

    def latest_snapshot(self) -> Optional[IpoInventoryAuditSnapshot]:
        return (
            self.db.query(IpoInventoryAuditSnapshot)
            .filter(IpoInventoryAuditSnapshot.tenant_id == self.tenant_id)
            .order_by(IpoInventoryAuditSnapshot.id.desc())
            .first()
        )

    def get_summary(self, as_of_date: Optional[date] = None) -> Dict[str, Any]:
        snap = self.latest_snapshot()
        if snap is None:
            snap = self.run_snapshot(as_of_date=as_of_date)
        return {
            "snapshot_id": snap.id,
            "snapshot_no": snap.snapshot_no,
            "as_of_date": snap.as_of_date.isoformat() if snap.as_of_date else None,
            "shipped_balance": str(money(snap.shipped_balance)),
            "overdue_count": snap.overdue_count,
            "stale_ratio": str(rate_value(snap.stale_ratio)),
            "variance_count": snap.variance_count,
            "consumption_alert_count": snap.consumption_alert_count,
            "finding_count": snap.finding_count,
        }

    def _findings_query(
        self,
        snapshot_id: Optional[int] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
        red_only: bool = False,
    ):
        if snapshot_id is None:
            snap = self.latest_snapshot()
            if snap is None:
                return None, None
            snapshot_id = snap.id
        else:
            snap = self.get_snapshot(snapshot_id)
        q = self.db.query(IpoInventoryAuditFinding).filter(
            IpoInventoryAuditFinding.tenant_id == self.tenant_id,
            IpoInventoryAuditFinding.snapshot_id == snapshot_id,
        )
        if category:
            q = q.filter(IpoInventoryAuditFinding.category == category)
        if categories:
            q = q.filter(IpoInventoryAuditFinding.category.in_(categories))
        if red_only:
            q = q.filter(IpoInventoryAuditFinding.is_red_flag.is_(True))
        return q.order_by(
            IpoInventoryAuditFinding.is_red_flag.desc(),
            IpoInventoryAuditFinding.aging_days.desc(),
            IpoInventoryAuditFinding.id.desc(),
        ), snap

    def list_shipped_goods(
        self,
        snapshot_id: Optional[int] = None,
        red_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        q, snap = self._findings_query(
            snapshot_id=snapshot_id,
            category=CATEGORY_SHIPPED_OVERDUE,
            red_only=red_only,
        )
        if q is None:
            return {"items": [], "total": 0, "aging_summary": [], "snapshot": None}
        total = q.count()
        items = apply_pagination(q, offset, limit).all()
        all_rows = (
            self.db.query(IpoInventoryAuditFinding)
            .filter(
                IpoInventoryAuditFinding.tenant_id == self.tenant_id,
                IpoInventoryAuditFinding.snapshot_id == snap.id,
                IpoInventoryAuditFinding.category == CATEGORY_SHIPPED_OVERDUE,
            )
            .all()
        )
        summary = self._aging_summary(all_rows)
        return {
            "items": [self.serialize_finding(x) for x in items],
            "total": total,
            "aging_summary": summary,
            "snapshot": self.serialize_snapshot(snap),
        }

    def list_stale_aging(
        self,
        snapshot_id: Optional[int] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        q, snap = self._findings_query(
            snapshot_id=snapshot_id,
            categories=["STALE_STOCK", "IN_TRANSIT"],
        )
        if q is None:
            return {"items": [], "total": 0, "snapshot": None}
        total = q.count()
        items = apply_pagination(q, offset, limit).all()
        return {
            "items": [self.serialize_finding(x) for x in items],
            "total": total,
            "snapshot": self.serialize_snapshot(snap),
        }

    def list_consumption_alerts(
        self,
        snapshot_id: Optional[int] = None,
        category: Optional[str] = None,
        red_only: bool = True,
        offset: int = 0,
        limit: int = 50,
    ) -> Dict[str, Any]:
        cats = [category] if category else list(CONSUMPTION_CATEGORIES)
        q, snap = self._findings_query(
            snapshot_id=snapshot_id,
            categories=cats,
            red_only=red_only,
        )
        if q is None:
            return {"items": [], "total": 0, "snapshot": None}
        total = q.count()
        items = apply_pagination(q, offset, limit).all()
        return {
            "items": [self.serialize_finding(x) for x in items],
            "total": total,
            "snapshot": self.serialize_snapshot(snap),
        }

    def create_stocktake_variance(
        self,
        data: Dict[str, Any],
        created_by: Optional[int] = None,
    ) -> IpoStocktakeVariance:
        book = qty(data.get("book_qty") or 0)
        count = qty(data.get("count_qty") or 0)
        diff = qty(count - book)
        unit_price = Decimal(str(data.get("unit_price") or 0))
        diff_amount = money(diff * unit_price)
        variance_no = generate_sequential_no(
            self.db,
            IpoStocktakeVariance,
            "variance_no",
            "ISV",
            tenant_id=self.tenant_id,
        )
        row = IpoStocktakeVariance(
            tenant_id=self.tenant_id,
            variance_no=variance_no,
            snapshot_id=data.get("snapshot_id"),
            material_id=data.get("material_id"),
            material_code=data["material_code"],
            material_name=data["material_name"],
            location=data.get("location"),
            book_qty=book,
            count_qty=count,
            diff_qty=diff,
            unit_price=unit_price,
            diff_amount=diff_amount,
            reason=data.get("reason"),
            status=data.get("status") or "OPEN",
            count_date=to_date(data.get("count_date")) or date.today(),
            created_by=created_by,
            notes=data.get("notes"),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return row

    def update_stocktake_variance(
        self, variance_id: int, data: Dict[str, Any]
    ) -> IpoStocktakeVariance:
        row = (
            self.db.query(IpoStocktakeVariance)
            .filter(
                IpoStocktakeVariance.tenant_id == self.tenant_id,
                IpoStocktakeVariance.id == variance_id,
            )
            .first()
        )
        if not row:
            raise ValueError("盘点差异单不存在")
        if "reason" in data:
            row.reason = data["reason"]
        if "notes" in data:
            row.notes = data["notes"]
        if "status" in data:
            status = data["status"]
            if status not in ("OPEN", "EXPLAINED", "CLOSED"):
                raise ValueError("无效状态")
            row.status = status
            if status == "CLOSED":
                row.closed_at = datetime.utcnow()
        if "book_qty" in data or "count_qty" in data or "unit_price" in data:
            book = qty(data.get("book_qty", row.book_qty))
            count = qty(data.get("count_qty", row.count_qty))
            unit_price = Decimal(str(data.get("unit_price", row.unit_price or 0)))
            row.book_qty = book
            row.count_qty = count
            row.diff_qty = qty(count - book)
            row.unit_price = unit_price
            row.diff_amount = money(row.diff_qty * unit_price)
        self.db.commit()
        self.db.refresh(row)
        return row

    def list_stocktake_variances(
        self,
        status: Optional[str] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[List[IpoStocktakeVariance], int]:
        q = self.db.query(IpoStocktakeVariance).filter(
            IpoStocktakeVariance.tenant_id == self.tenant_id
        )
        if status:
            q = q.filter(IpoStocktakeVariance.status == status)
        q = q.order_by(IpoStocktakeVariance.id.desc())
        total = q.count()
        items = apply_pagination(q, offset, limit).all()
        return items, total

    def export_workpaper(
        self, snapshot_id: Optional[int] = None, fmt: str = "json"
    ) -> tuple[bytes, str, str]:
        snap = self.get_snapshot(snapshot_id) if snapshot_id else self.latest_snapshot()
        if snap is None:
            snap = self.run_snapshot()
        findings = (
            self.db.query(IpoInventoryAuditFinding)
            .filter(
                IpoInventoryAuditFinding.tenant_id == self.tenant_id,
                IpoInventoryAuditFinding.snapshot_id == snap.id,
            )
            .order_by(IpoInventoryAuditFinding.id.asc())
            .all()
        )
        variances, _ = self.list_stocktake_variances(offset=0, limit=10000)
        payload = {
            "snapshot": self.serialize_snapshot(snap),
            "findings": [self.serialize_finding(f) for f in findings],
            "stocktake_variances": [self.serialize_variance(v) for v in variances],
        }
        if fmt == "csv":
            buf = io.StringIO()
            buf.write("\ufeff")
            writer = csv.writer(buf)
            writer.writerow(
                [
                    "category",
                    "aging_bucket",
                    "title",
                    "project_code",
                    "customer_name",
                    "material_code",
                    "qty",
                    "amount",
                    "aging_days",
                    "is_red_flag",
                    "impairment_hint",
                    "ref_no",
                    "detail",
                ]
            )
            for f in findings:
                writer.writerow(
                    [
                        f.category,
                        f.aging_bucket or "",
                        f.title,
                        f.project_code or "",
                        f.customer_name or "",
                        f.material_code or "",
                        str(f.qty or ""),
                        str(f.amount or 0),
                        f.aging_days if f.aging_days is not None else "",
                        "Y" if f.is_red_flag else "N",
                        str(f.impairment_hint or ""),
                        f.ref_no or "",
                        (f.detail or "").replace("\n", " "),
                    ]
                )
            content = buf.getvalue().encode("utf-8")
            return (
                content,
                "text/csv; charset=utf-8",
                f"ipo_inventory_compliance_{snap.snapshot_no}.csv",
            )
        content = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        return (
            content,
            "application/json; charset=utf-8",
            f"ipo_inventory_compliance_{snap.snapshot_no}.json",
        )

    @staticmethod
    def _aging_summary(rows: List[IpoInventoryAuditFinding]) -> List[Dict[str, Any]]:
        summary = {
            code: {
                "aging_bucket": code,
                "label": label,
                "count": 0,
                "red_count": 0,
                "amount": Decimal("0.00"),
                "impairment_hint": Decimal("0.00"),
            }
            for code, _, _, label in AGING_BUCKETS
        }
        for row in rows:
            bucket = row.aging_bucket or "0_6M"
            if bucket not in summary:
                continue
            summary[bucket]["count"] += 1
            if row.is_red_flag:
                summary[bucket]["red_count"] += 1
            summary[bucket]["amount"] = money(
                summary[bucket]["amount"] + money(row.amount)
            )
            summary[bucket]["impairment_hint"] = money(
                summary[bucket]["impairment_hint"]
                + money(row.impairment_hint or 0)
            )
        return [
            {
                **summary[code],
                "amount": str(summary[code]["amount"]),
                "impairment_hint": str(summary[code]["impairment_hint"]),
            }
            for code, _, _, _ in AGING_BUCKETS
        ]

    @staticmethod
    def serialize_snapshot(snap: IpoInventoryAuditSnapshot) -> Dict[str, Any]:
        return {
            "id": snap.id,
            "snapshot_no": snap.snapshot_no,
            "as_of_date": snap.as_of_date.isoformat() if snap.as_of_date else None,
            "status": snap.status,
            "shipped_balance": str(money(snap.shipped_balance)),
            "overdue_count": snap.overdue_count,
            "stale_ratio": str(rate_value(snap.stale_ratio)),
            "variance_count": snap.variance_count,
            "consumption_alert_count": snap.consumption_alert_count,
            "finding_count": snap.finding_count,
            "notes": snap.notes,
            "created_by": snap.created_by,
        }

    @staticmethod
    def serialize_finding(row: IpoInventoryAuditFinding) -> Dict[str, Any]:
        return {
            "id": row.id,
            "snapshot_id": row.snapshot_id,
            "category": row.category,
            "aging_bucket": row.aging_bucket,
            "aging_bucket_label": BUCKET_LABELS.get(row.aging_bucket or "", ""),
            "project_id": row.project_id,
            "customer_id": row.customer_id,
            "material_id": row.material_id,
            "ref_type": row.ref_type,
            "ref_id": row.ref_id,
            "ref_no": row.ref_no,
            "title": row.title,
            "project_code": row.project_code,
            "customer_name": row.customer_name,
            "material_code": row.material_code,
            "material_name": row.material_name,
            "qty": str(row.qty) if row.qty is not None else None,
            "amount": str(money(row.amount)),
            "aging_days": row.aging_days,
            "is_red_flag": bool(row.is_red_flag),
            "impairment_hint": str(money(row.impairment_hint))
            if row.impairment_hint is not None
            else None,
            "detail": row.detail,
        }

    @staticmethod
    def serialize_variance(row: IpoStocktakeVariance) -> Dict[str, Any]:
        return {
            "id": row.id,
            "variance_no": row.variance_no,
            "snapshot_id": row.snapshot_id,
            "material_id": row.material_id,
            "material_code": row.material_code,
            "material_name": row.material_name,
            "location": row.location,
            "book_qty": str(qty(row.book_qty)),
            "count_qty": str(qty(row.count_qty)),
            "diff_qty": str(qty(row.diff_qty)),
            "unit_price": str(row.unit_price or 0),
            "diff_amount": str(money(row.diff_amount)),
            "reason": row.reason,
            "status": row.status,
            "count_date": row.count_date.isoformat() if row.count_date else None,
            "closed_at": row.closed_at.isoformat() if row.closed_at else None,
            "notes": row.notes,
        }
