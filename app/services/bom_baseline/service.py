# -*- coding: utf-8 -*-
"""BOM 基线冻结、不可变快照、版本 Diff 与引用校验。"""

from datetime import datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session, joinedload

from app.common.query_filters import apply_keyword_filter, apply_pagination
from app.models.bom_baseline import BomBaseline, BomBaselineItem
from app.models.material import BomHeader, BomItem, Material
from app.models.user import User
from app.schemas.bom_baseline import (
    BomBaselineFreezeRequest,
    BomBaselineValidateRequest,
    BomBaselineVoidRequest,
)
from app.services.design_review_gate.service import (
    DesignReviewGateError,
    DesignReviewGateService,
)


class BomBaselineError(Exception):
    """带错误码的基线业务异常。"""

    def __init__(self, error_code: str, message: str, http_status: int = 400):
        self.error_code = error_code
        self.message = message
        self.http_status = http_status
        super().__init__(message)

    def to_http(self) -> HTTPException:
        return HTTPException(
            status_code=self.http_status,
            detail={"error_code": self.error_code, "message": self.message},
        )


class BomBaselineService:
    """BOM 发布基线服务。"""

    def __init__(self, db: Session, tenant_id: int, actor: User):
        self.db = db
        self.tenant_id = tenant_id
        self.actor = actor

    def freeze(self, data: BomBaselineFreezeRequest) -> BomBaseline:
        # 允许从来源 BOM（含 DRAFT）生成不可变基线快照；门禁通过是唯一前置条件。
        # 采购/生产侧通过 validate 拦截直接引用草稿 BOM。
        bom = self._get_bom(data.bom_id)
        gate_svc = DesignReviewGateService(self.db, self.tenant_id, self.actor)
        try:
            review = gate_svc.get(data.design_review_id)
        except DesignReviewGateError as exc:
            raise BomBaselineError(exc.error_code, exc.message, exc.http_status) from exc
        if not gate_svc.can_freeze(review):
            status_info = gate_svc.gate_status(data.design_review_id)
            raise BomBaselineError(
                "DESIGN_REVIEW_INCOMPLETE",
                status_info["message"],
            )
        if review.project_id != bom.project_id:
            raise BomBaselineError(
                "PROJECT_MISMATCH", "设计评审与 BOM 所属项目不一致"
            )
        if review.machine_id and bom.machine_id and review.machine_id != bom.machine_id:
            raise BomBaselineError(
                "MACHINE_MISMATCH", "设计评审与 BOM 所属设备不一致"
            )

        items = (
            self.db.query(BomItem)
            .filter(BomItem.bom_id == bom.id)
            .order_by(BomItem.item_no.asc(), BomItem.id.asc())
            .all()
        )
        if not items:
            raise BomBaselineError("EMPTY_BOM", "BOM 无明细，无法冻结基线")

        version = self._next_version(bom.project_id, bom.machine_id)
        now = datetime.now()
        baseline = BomBaseline(
            tenant_id=self.tenant_id,
            baseline_no=self._next_baseline_no(),
            version=version,
            project_id=bom.project_id,
            machine_id=bom.machine_id,
            bom_id=bom.id,
            design_review_id=review.id,
            status="ACTIVE",
            bom_no=bom.bom_no,
            bom_name=bom.bom_name,
            bom_version=bom.version,
            total_items=len(items),
            total_amount=Decimal("0"),
            frozen_by=self.actor.id,
            frozen_at=now,
            remark=data.remark,
        )
        self.db.add(baseline)
        self.db.flush()

        total_amount = Decimal("0")
        brand_map = self._load_brands([i.material_id for i in items if i.material_id])
        for item in items:
            amount = item.amount if item.amount is not None else Decimal("0")
            total_amount += Decimal(str(amount))
            self.db.add(
                BomBaselineItem(
                    tenant_id=self.tenant_id,
                    baseline_id=baseline.id,
                    item_no=item.item_no,
                    material_id=item.material_id,
                    material_code=item.material_code,
                    material_name=item.material_name,
                    specification=item.specification,
                    brand=brand_map.get(item.material_id),
                    drawing_no=item.drawing_no,
                    unit=item.unit,
                    quantity=item.quantity,
                    unit_price=item.unit_price or Decimal("0"),
                    amount=amount,
                    source_type=item.source_type,
                    level=item.level,
                    sort_order=item.sort_order,
                    remark=item.remark,
                )
            )
        baseline.total_amount = total_amount

        # 同范围旧 ACTIVE 基线标记为 SUPERSEDED
        old_q = self.db.query(BomBaseline).filter(
            BomBaseline.tenant_id == self.tenant_id,
            BomBaseline.project_id == bom.project_id,
            BomBaseline.status == "ACTIVE",
            BomBaseline.id != baseline.id,
        )
        if bom.machine_id is None:
            old_q = old_q.filter(BomBaseline.machine_id.is_(None))
        else:
            old_q = old_q.filter(BomBaseline.machine_id == bom.machine_id)
        for old in old_q.all():
            old.status = "SUPERSEDED"

        self.db.commit()
        return self.get(baseline.id)

    def list_baselines(
        self,
        *,
        keyword: Optional[str],
        project_id: Optional[int],
        machine_id: Optional[int],
        status_filter: Optional[str],
        offset: int,
        limit: int,
        include_items: bool = False,
    ) -> Dict[str, Any]:
        q = self.db.query(BomBaseline).filter(BomBaseline.tenant_id == self.tenant_id)
        if include_items:
            q = q.options(joinedload(BomBaseline.items))
        if project_id:
            q = q.filter(BomBaseline.project_id == project_id)
        if machine_id is not None:
            q = q.filter(BomBaseline.machine_id == machine_id)
        if status_filter:
            q = q.filter(BomBaseline.status == status_filter.upper())
        q = apply_keyword_filter(
            q, BomBaseline, keyword, ["baseline_no", "version", "bom_no", "bom_name"]
        )
        total = q.count()
        rows = (
            apply_pagination(q.order_by(BomBaseline.id.desc()), offset, limit).all()
        )
        return {
            "items": [self._to_dict(r, include_items=include_items) for r in rows],
            "total": total,
        }

    def get(self, baseline_id: int) -> BomBaseline:
        baseline = (
            self.db.query(BomBaseline)
            .options(joinedload(BomBaseline.items))
            .filter(
                BomBaseline.id == baseline_id,
                BomBaseline.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not baseline:
            raise BomBaselineError("BASELINE_NOT_FOUND", "BOM 基线不存在", 404)
        return baseline

    def void(self, baseline_id: int, data: BomBaselineVoidRequest) -> BomBaseline:
        baseline = self.get(baseline_id)
        if baseline.status == "VOID":
            raise BomBaselineError("ALREADY_VOID", "基线已作废")
        # 不可变：只允许改状态相关字段
        baseline.status = "VOID"
        baseline.voided_by = self.actor.id
        baseline.voided_at = datetime.now()
        baseline.void_reason = data.reason
        self.db.commit()
        return self.get(baseline_id)

    def diff(self, from_id: int, to_id: int) -> Dict[str, Any]:
        if from_id == to_id:
            raise BomBaselineError("SAME_BASELINE", "对比版本不能相同")
        left = self.get(from_id)
        right = self.get(to_id)
        left_map = {self._item_key(i): i for i in left.items}
        right_map = {self._item_key(i): i for i in right.items}
        keys = sorted(set(left_map) | set(right_map))

        items: List[Dict[str, Any]] = []
        added = removed = qty_changed = spec_changed = 0
        amount_delta = Decimal("0")

        for key in keys:
            a = left_map.get(key)
            b = right_map.get(key)
            if a is None and b is not None:
                added += 1
                amount_delta += Decimal(str(b.amount or 0))
                items.append(
                    {
                        "change_type": "ADDED",
                        "material_code": b.material_code,
                        "material_name": b.material_name,
                        "from_item": None,
                        "to_item": self._item_dict(b),
                        "qty_delta": Decimal(str(b.quantity)),
                        "amount_delta": Decimal(str(b.amount or 0)),
                        "spec_changed": False,
                        "brand_changed": False,
                    }
                )
            elif a is not None and b is None:
                removed += 1
                amount_delta -= Decimal(str(a.amount or 0))
                items.append(
                    {
                        "change_type": "REMOVED",
                        "material_code": a.material_code,
                        "material_name": a.material_name,
                        "from_item": self._item_dict(a),
                        "to_item": None,
                        "qty_delta": -Decimal(str(a.quantity)),
                        "amount_delta": -Decimal(str(a.amount or 0)),
                        "spec_changed": False,
                        "brand_changed": False,
                    }
                )
            else:
                qty_a = Decimal(str(a.quantity))
                qty_b = Decimal(str(b.quantity))
                amt_a = Decimal(str(a.amount or 0))
                amt_b = Decimal(str(b.amount or 0))
                spec_diff = (a.specification or "") != (b.specification or "")
                brand_diff = (a.brand or "") != (b.brand or "")
                qty_diff = qty_a != qty_b
                if not (qty_diff or spec_diff or brand_diff or amt_a != amt_b):
                    continue
                if qty_diff:
                    qty_changed += 1
                    change_type = "QTY_CHANGED"
                else:
                    spec_changed += 1
                    change_type = "SPEC_CHANGED"
                amount_delta += amt_b - amt_a
                items.append(
                    {
                        "change_type": change_type,
                        "material_code": b.material_code,
                        "material_name": b.material_name,
                        "from_item": self._item_dict(a),
                        "to_item": self._item_dict(b),
                        "qty_delta": qty_b - qty_a,
                        "amount_delta": amt_b - amt_a,
                        "spec_changed": spec_diff,
                        "brand_changed": brand_diff,
                    }
                )

        return {
            "from_baseline_id": left.id,
            "to_baseline_id": right.id,
            "from_version": left.version,
            "to_version": right.version,
            "added_count": added,
            "removed_count": removed,
            "qty_changed_count": qty_changed,
            "spec_changed_count": spec_changed,
            "amount_delta": amount_delta,
            "items": items,
        }

    def validate(self, data: BomBaselineValidateRequest) -> Dict[str, Any]:
        """供采购/生产引用：拦截草稿 BOM 与作废/旧版基线。"""
        if data.bom_id is not None:
            bom = (
                self.db.query(BomHeader)
                .filter(
                    BomHeader.id == data.bom_id,
                )
                .first()
            )
            if not bom:
                return self._invalid("BOM_NOT_FOUND", "BOM 不存在")
            if getattr(bom, "tenant_id", None) not in (None, self.tenant_id):
                return self._invalid("BOM_NOT_FOUND", "BOM 不存在")
            if bom.status == "DRAFT":
                return self._invalid(
                    "DRAFT_BOM_NOT_ALLOWED",
                    "禁止引用草稿 BOM，请使用已冻结的正式基线",
                )

        baseline = self._resolve_baseline(data)
        if baseline is None:
            return self._invalid(
                "BASELINE_NOT_FOUND",
                "未找到可用的 BOM 发布基线",
            )
        if baseline.status == "VOID":
            return self._invalid(
                "BASELINE_VOID",
                f"基线 {baseline.version} 已作废，禁止引用",
                baseline,
            )
        if data.require_active and baseline.status == "SUPERSEDED":
            return self._invalid(
                "BASELINE_SUPERSEDED",
                f"基线 {baseline.version} 已被新版本取代，请引用最新 ACTIVE 基线",
                baseline,
            )
        if baseline.status != "ACTIVE" and data.require_active:
            return self._invalid(
                "BASELINE_NOT_ACTIVE",
                f"基线状态为 {baseline.status}，不可引用",
                baseline,
            )
        return {
            "valid": True,
            "error_code": None,
            "message": f"基线 {baseline.version} 有效，可引用",
            "baseline_id": baseline.id,
            "baseline_version": baseline.version,
            "baseline_status": baseline.status,
        }

    def assert_immutable_items(self, baseline_id: int) -> None:
        """业务层禁止更新已冻结快照明细。"""
        self.get(baseline_id)
        raise BomBaselineError("BASELINE_IMMUTABLE", "已冻结基线明细不可修改")

    def _resolve_baseline(
        self, data: BomBaselineValidateRequest
    ) -> Optional[BomBaseline]:
        if data.baseline_id is not None:
            return (
                self.db.query(BomBaseline)
                .filter(
                    BomBaseline.id == data.baseline_id,
                    BomBaseline.tenant_id == self.tenant_id,
                )
                .first()
            )
        q = self.db.query(BomBaseline).filter(BomBaseline.tenant_id == self.tenant_id)
        if data.bom_id is not None:
            q = q.filter(BomBaseline.bom_id == data.bom_id)
        if data.project_id is not None:
            q = q.filter(BomBaseline.project_id == data.project_id)
        if data.machine_id is not None:
            q = q.filter(BomBaseline.machine_id == data.machine_id)
        return q.order_by(BomBaseline.id.desc()).first()

    def _get_bom(self, bom_id: int) -> BomHeader:
        bom = self.db.query(BomHeader).filter(BomHeader.id == bom_id).first()
        if not bom:
            raise BomBaselineError("BOM_NOT_FOUND", "BOM 不存在", 404)
        if getattr(bom, "tenant_id", None) not in (None, self.tenant_id):
            raise BomBaselineError("BOM_NOT_FOUND", "BOM 不存在", 404)
        return bom

    def _next_version(self, project_id: int, machine_id: Optional[int]) -> str:
        q = self.db.query(BomBaseline).filter(
            BomBaseline.tenant_id == self.tenant_id,
            BomBaseline.project_id == project_id,
        )
        if machine_id is None:
            q = q.filter(BomBaseline.machine_id.is_(None))
        else:
            q = q.filter(BomBaseline.machine_id == machine_id)
        count = q.count()
        # V1.0, V1.1, V1.2 ...
        major, minor = 1, count
        return f"V{major}.{minor}"

    def _next_baseline_no(self) -> str:
        prefix = f"BL{datetime.now().strftime('%y%m%d')}"
        last = (
            self.db.query(BomBaseline)
            .filter(
                BomBaseline.tenant_id == self.tenant_id,
                BomBaseline.baseline_no.like(f"{prefix}%"),
            )
            .order_by(BomBaseline.baseline_no.desc())
            .first()
        )
        seq = 1
        if last and last.baseline_no.startswith(prefix):
            try:
                seq = int(last.baseline_no[len(prefix) :]) + 1
            except ValueError:
                seq = 1
        return f"{prefix}{seq:03d}"

    def _load_brands(self, material_ids: List[int]) -> Dict[int, Optional[str]]:
        ids = [i for i in material_ids if i]
        if not ids:
            return {}
        rows = (
            self.db.query(Material.id, Material.brand)
            .filter(Material.id.in_(ids))
            .all()
        )
        return {r.id: r.brand for r in rows}

    @staticmethod
    def _item_key(item: BomBaselineItem) -> Tuple[str, str]:
        return (item.material_code or "", item.drawing_no or "")

    @staticmethod
    def _invalid(
        code: str, message: str, baseline: Optional[BomBaseline] = None
    ) -> Dict[str, Any]:
        return {
            "valid": False,
            "error_code": code,
            "message": message,
            "baseline_id": baseline.id if baseline else None,
            "baseline_version": baseline.version if baseline else None,
            "baseline_status": baseline.status if baseline else None,
        }

    @staticmethod
    def _item_dict(item: BomBaselineItem) -> Dict[str, Any]:
        return {
            "id": item.id,
            "item_no": item.item_no,
            "material_id": item.material_id,
            "material_code": item.material_code,
            "material_name": item.material_name,
            "specification": item.specification,
            "brand": item.brand,
            "drawing_no": item.drawing_no,
            "unit": item.unit,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
            "amount": item.amount,
            "source_type": item.source_type,
            "level": item.level,
            "sort_order": item.sort_order,
            "remark": item.remark,
        }

    def _to_dict(self, baseline: BomBaseline, include_items: bool = True) -> Dict[str, Any]:
        data = {
            "id": baseline.id,
            "baseline_no": baseline.baseline_no,
            "version": baseline.version,
            "project_id": baseline.project_id,
            "machine_id": baseline.machine_id,
            "bom_id": baseline.bom_id,
            "design_review_id": baseline.design_review_id,
            "status": baseline.status,
            "bom_no": baseline.bom_no,
            "bom_name": baseline.bom_name,
            "bom_version": baseline.bom_version,
            "total_items": baseline.total_items,
            "total_amount": baseline.total_amount,
            "frozen_by": baseline.frozen_by,
            "frozen_at": baseline.frozen_at,
            "voided_by": baseline.voided_by,
            "voided_at": baseline.voided_at,
            "void_reason": baseline.void_reason,
            "remark": baseline.remark,
            "created_at": baseline.created_at,
            "items": [],
        }
        if include_items:
            data["items"] = [self._item_dict(i) for i in (baseline.items or [])]
        return data
