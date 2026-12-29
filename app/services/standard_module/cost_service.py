# -*- coding: utf-8 -*-
"""模块版本参考价：有效已收货采购价 > 有效标准成本；均无则待询价（不得按零成本）。"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.standard_module import AiModuleBomItem, AiModuleVersion


class ModuleCostService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def get_version_cost(self, version_id: int) -> Dict[str, Any]:
        version = (
            self.db.query(AiModuleVersion)
            .filter(
                AiModuleVersion.id == version_id,
                AiModuleVersion.tenant_id == self.tenant_id,
            )
            .first()
        )
        if not version:
            raise HTTPException(status_code=404, detail="模块版本不存在")

        items = (
            self.db.query(AiModuleBomItem)
            .filter(
                AiModuleBomItem.module_version_id == version_id,
                AiModuleBomItem.tenant_id == self.tenant_id,
                AiModuleBomItem.is_optional.is_(False),
            )
            .order_by(AiModuleBomItem.line_no.asc())
            .all()
        )

        # 若无结构化 BOM，回退 typical_components / 空
        line_costs: List[Dict[str, Any]] = []
        total = Decimal("0")
        pending = 0
        priced = 0

        if items:
            for item in items:
                priced_line = self._price_material(
                    material_id=item.material_id,
                    material_code=item.material_code,
                )
                qty = Decimal(str(item.quantity or 0))
                unit = priced_line["unit_price"]
                if unit is None:
                    pending += 1
                    amount = None
                    status = "PENDING_QUOTE"
                else:
                    priced += 1
                    amount = (unit * qty).quantize(Decimal("0.01"))
                    total += amount
                    status = priced_line["source"]
                line_costs.append(
                    {
                        "line_no": item.line_no,
                        "material_id": item.material_id,
                        "material_code": item.material_code,
                        "quantity": float(qty),
                        "unit_price": float(unit) if unit is not None else None,
                        "amount": float(amount) if amount is not None else None,
                        "price_status": status,
                        "price_date": priced_line.get("price_date"),
                        "price_source": priced_line.get("source"),
                    }
                )
        else:
            # 无 BOM 行：标记整体待询价，不把 ref_cost=0 当成本
            pending = 1

        snapshot = {
            "version_id": version_id,
            "currency": "CNY",
            "total_amount": float(total) if priced else None,
            "priced_lines": priced,
            "pending_quote_lines": pending,
            "price_status": "OK" if pending == 0 and priced > 0 else "PENDING_QUOTE",
            "as_of": date.today().isoformat(),
            "lines": line_costs,
            "note": (
                None
                if pending == 0
                else "存在待询价物料，总成本不得按零成本计算"
            ),
        }
        version.cost_snapshot_json = snapshot
        self.db.commit()
        return snapshot

    def _price_material(
        self, *, material_id: Optional[int], material_code: Optional[str]
    ) -> Dict[str, Any]:
        """优先有效已收货采购价，其次有效标准成本。"""
        purchase = self._latest_received_purchase_price(material_id, material_code)
        if purchase is not None:
            return purchase
        std = self._active_standard_cost(material_id, material_code)
        if std is not None:
            return std
        # materials.last_price / standard_price 仅作补充，且必须 >0
        mat = self._material_list_price(material_id, material_code)
        if mat is not None:
            return mat
        return {"unit_price": None, "source": "PENDING_QUOTE", "price_date": None}

    def _latest_received_purchase_price(
        self, material_id: Optional[int], material_code: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        clauses = ["poi.received_qty > 0", "poi.unit_price > 0"]
        params: Dict[str, Any] = {"tenant_id": self.tenant_id}
        if material_id:
            clauses.append("poi.material_id = :mid")
            params["mid"] = material_id
        elif material_code:
            clauses.append("poi.material_code = :mcode")
            params["mcode"] = material_code
        else:
            return None
        sql = text(
            f"""
            SELECT poi.unit_price AS unit_price,
                   COALESCE(gr.receipt_date, po.updated_at, poi.updated_at) AS price_date
            FROM purchase_order_items poi
            LEFT JOIN purchase_orders po ON po.id = poi.order_id
            LEFT JOIN goods_receipts gr ON gr.order_id = po.id
            WHERE ({' AND '.join(clauses)})
              AND (po.tenant_id = :tenant_id OR po.tenant_id IS NULL)
            ORDER BY price_date DESC NULLS LAST, poi.id DESC
            LIMIT 1
            """
        )
        try:
            row = self.db.execute(sql, params).mappings().first()
        except Exception:  # noqa: BLE001 - SQLite 无 NULLS LAST / 表差异
            sql2 = text(
                f"""
                SELECT poi.unit_price AS unit_price, poi.updated_at AS price_date
                FROM purchase_order_items poi
                LEFT JOIN purchase_orders po ON po.id = poi.order_id
                WHERE {' AND '.join(clauses)}
                  AND (po.tenant_id = :tenant_id OR po.tenant_id IS NULL)
                ORDER BY poi.id DESC
                LIMIT 1
                """
            )
            try:
                row = self.db.execute(sql2, params).mappings().first()
            except Exception:  # noqa: BLE001
                return None
        if not row:
            return None
        return {
            "unit_price": Decimal(str(row["unit_price"])),
            "source": "RECEIVED_PURCHASE",
            "price_date": _as_date(row.get("price_date")),
        }

    def _active_standard_cost(
        self, material_id: Optional[int], material_code: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        params: Dict[str, Any] = {
            "tenant_id": self.tenant_id,
            "today": date.today().isoformat(),
        }
        if material_code:
            params["code"] = material_code
            where = "cost_code = :code"
        elif material_id:
            params["code"] = str(material_id)
            where = "cost_code = :code"
        else:
            return None
        sql = text(
            f"""
            SELECT standard_cost, effective_date
            FROM standard_costs
            WHERE {where}
              AND is_active = 1
              AND standard_cost > 0
              AND effective_date <= :today
              AND (expiry_date IS NULL OR expiry_date >= :today)
              AND (tenant_id = :tenant_id OR tenant_id IS NULL)
            ORDER BY effective_date DESC, id DESC
            LIMIT 1
            """
        )
        try:
            row = self.db.execute(sql, params).mappings().first()
        except Exception:  # noqa: BLE001
            return None
        if not row:
            return None
        return {
            "unit_price": Decimal(str(row["standard_cost"])),
            "source": "STANDARD_COST",
            "price_date": _as_date(row.get("effective_date")),
        }

    def _material_list_price(
        self, material_id: Optional[int], material_code: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        params: Dict[str, Any] = {"tenant_id": self.tenant_id}
        if material_id:
            where = "id = :mid"
            params["mid"] = material_id
        elif material_code:
            where = "material_code = :mcode"
            params["mcode"] = material_code
        else:
            return None
        sql = text(
            f"""
            SELECT last_price, standard_price, updated_at
            FROM materials
            WHERE {where}
              AND (tenant_id = :tenant_id OR tenant_id IS NULL)
            LIMIT 1
            """
        )
        try:
            row = self.db.execute(sql, params).mappings().first()
        except Exception:  # noqa: BLE001
            return None
        if not row:
            return None
        for key, source in (("last_price", "MATERIAL_LAST_PRICE"), ("standard_price", "MATERIAL_STANDARD_PRICE")):
            try:
                val = Decimal(str(row.get(key) or 0))
            except Exception:  # noqa: BLE001
                continue
            if val > 0:
                return {
                    "unit_price": val,
                    "source": source,
                    "price_date": _as_date(row.get("updated_at")),
                }
        return None


def _as_date(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]
