# -*- coding: utf-8 -*-
"""
方案版本对比 API
端点：GET /solutions/{id}/compare

兼容原按成本项名称比对；新增按工站/功能单元结构化对比。
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.core import security
from app.models.user import User
from app.modules.presale.models import PresaleSolution, PresaleSolutionCost
from app.modules.presale.services.project_library import tenant
from app.schemas.common import ResponseModel

router = APIRouter(prefix="/solutions", tags=["presale-solution-compare"])


def _money(value) -> float:
    if value is None:
        return 0.0
    return float(Decimal(str(value)))


def _cost_key(item: dict) -> str:
    """成本项稳定键：类别+名称+规格，兼容重名。"""
    return "|".join(
        [
            str(item.get("category") or ""),
            str(item.get("item_name") or ""),
            str(item.get("specification") or ""),
            str(item.get("unit") or ""),
        ]
    )


def _solution_to_dict(sol: PresaleSolution, db: Session) -> dict:
    """将方案对象转为可比较的字典"""
    query = db.query(PresaleSolutionCost).filter(
        PresaleSolutionCost.solution_id == sol.id
    )
    if sol.tenant_id is not None:
        query = query.filter(PresaleSolutionCost.tenant_id == sol.tenant_id)
    cost_items = query.order_by(PresaleSolutionCost.sort_order).all()
    return {
        "id": sol.id,
        "solution_no": sol.solution_no,
        "name": sol.name,
        "version": sol.version,
        "parent_id": sol.parent_id,
        "solution_type": sol.solution_type,
        "industry": sol.industry,
        "test_type": sol.test_type,
        "requirement_summary": sol.requirement_summary,
        "solution_overview": sol.solution_overview,
        "technical_spec": sol.technical_spec,
        "estimated_cost": float(sol.estimated_cost) if sol.estimated_cost else None,
        "suggested_price": float(sol.suggested_price) if sol.suggested_price else None,
        "estimated_hours": sol.estimated_hours,
        "estimated_duration": sol.estimated_duration,
        "status": sol.status,
        "author_name": sol.author_name,
        "created_at": str(sol.created_at) if sol.created_at else None,
        "cost_items": [
            {
                "category": c.category,
                "item_name": c.item_name,
                "specification": c.specification,
                "unit": c.unit,
                "quantity": float(c.quantity) if c.quantity else None,
                "unit_price": float(c.unit_price) if c.unit_price else None,
                "amount": float(c.amount) if c.amount else None,
                "station_group": c.station_group or "未分组",
                "remark": c.remark,
            }
            for c in cost_items
        ],
    }


def _group_by_station(cost_items: list[dict]) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for item in cost_items:
        groups[item.get("station_group") or "未分组"].append(item)
    return dict(groups)


def _station_amount(items: list[dict]) -> float:
    return sum(_money(i.get("amount")) for i in items)


def _compute_station_diff(old: dict, new: dict) -> dict:
    """按工站/功能单元维度对比。"""
    old_groups = _group_by_station(old.get("cost_items", []))
    new_groups = _group_by_station(new.get("cost_items", []))
    old_names = set(old_groups)
    new_names = set(new_groups)

    added_stations = []
    removed_stations = []
    changed_stations = []

    for name in sorted(new_names - old_names):
        items = new_groups[name]
        added_stations.append(
            {
                "station_group": name,
                "cost_delta": _station_amount(items),
                "items": items,
            }
        )

    for name in sorted(old_names - new_names):
        items = old_groups[name]
        removed_stations.append(
            {
                "station_group": name,
                "cost_delta": -_station_amount(items),
                "items": items,
            }
        )

    for name in sorted(old_names & new_names):
        old_items = {_cost_key(i): i for i in old_groups[name]}
        new_items = {_cost_key(i): i for i in new_groups[name]}
        added_items = [new_items[k] for k in new_items if k not in old_items]
        removed_items = [old_items[k] for k in old_items if k not in new_items]
        modified_items = []
        for key in old_items:
            if key not in new_items:
                continue
            before, after = old_items[key], new_items[key]
            field_changes = {}
            for field in ("quantity", "unit_price", "amount", "category", "specification"):
                if before.get(field) != after.get(field):
                    field_changes[field] = {
                        "old": before.get(field),
                        "new": after.get(field),
                    }
            if field_changes:
                modified_items.append(
                    {
                        "item_name": after.get("item_name"),
                        "old": before,
                        "new": after,
                        "changes": field_changes,
                        "amount_delta": _money(after.get("amount"))
                        - _money(before.get("amount")),
                    }
                )
        cost_delta = _station_amount(new_groups[name]) - _station_amount(old_groups[name])
        if added_items or removed_items or modified_items or abs(cost_delta) > 1e-9:
            changed_stations.append(
                {
                    "station_group": name,
                    "cost_delta": cost_delta,
                    "added_items": added_items,
                    "removed_items": removed_items,
                    "modified_items": modified_items,
                }
            )

    old_cost = _money(old.get("estimated_cost"))
    new_cost = _money(new.get("estimated_cost"))
    old_price = _money(old.get("suggested_price"))
    new_price = _money(new.get("suggested_price"))
    old_margin = ((old_price - old_cost) * 100 / old_price) if old_price else 0.0
    new_margin = ((new_price - new_cost) * 100 / new_price) if new_price else 0.0

    return {
        "added_stations": added_stations,
        "removed_stations": removed_stations,
        "changed_stations": changed_stations,
        "summary": {
            "added_station_count": len(added_stations),
            "removed_station_count": len(removed_stations),
            "changed_station_count": len(changed_stations),
            "cost_delta": new_cost - old_cost,
            "price_delta": new_price - old_price,
            "margin_pct_old": round(old_margin, 2),
            "margin_pct_new": round(new_margin, 2),
            "margin_pct_delta": round(new_margin - old_margin, 2),
        },
    }


def _compute_diff(old: dict, new: dict) -> dict:
    """计算两个版本之间的差异（兼容：按成本项名称）。"""
    added = []
    removed = []
    modified = []

    skip_keys = {
        "id",
        "solution_no",
        "cost_items",
        "created_at",
        "author_name",
        "parent_id",
    }
    all_keys = set(old.keys()) | set(new.keys())

    for key in all_keys:
        if key in skip_keys:
            continue
        old_val = old.get(key)
        new_val = new.get(key)
        if old_val != new_val:
            modified.append(
                {
                    "field": key,
                    "old_value": old_val,
                    "new_value": new_val,
                }
            )

    # 兼容：按 item_name 索引（同名取首条）
    old_costs = {c["item_name"]: c for c in old.get("cost_items", [])}
    new_costs = {c["item_name"]: c for c in new.get("cost_items", [])}

    for name in new_costs:
        if name not in old_costs:
            added.append({"type": "cost_item", "item": new_costs[name]})

    for name in old_costs:
        if name not in new_costs:
            removed.append({"type": "cost_item", "item": old_costs[name]})

    for name in old_costs:
        if name in new_costs and old_costs[name] != new_costs[name]:
            modified.append(
                {
                    "field": f"cost_item:{name}",
                    "old_value": old_costs[name],
                    "new_value": new_costs[name],
                }
            )

    return {
        "added": added,
        "removed": removed,
        "modified": modified,
        "summary": {
            "added_count": len(added),
            "removed_count": len(removed),
            "modified_count": len(modified),
        },
        "by_station": _compute_station_diff(old, new),
    }


def _build_timeline(solution: PresaleSolution, db: Session, user: User) -> list:
    """构建版本演进时间轴（租户隔离）。"""
    timeline = []

    current = solution
    while current:
        timeline.append(
            {
                "id": current.id,
                "version": current.version,
                "name": current.name,
                "status": current.status,
                "author_name": current.author_name,
                "created_at": str(current.created_at) if current.created_at else None,
            }
        )
        if current.parent_id:
            current = (
                db.query(PresaleSolution)
                .filter(
                    PresaleSolution.id == current.parent_id,
                    tenant(PresaleSolution, user),
                )
                .first()
            )
        else:
            current = None

    children = (
        db.query(PresaleSolution)
        .filter(
            PresaleSolution.parent_id == solution.id,
            tenant(PresaleSolution, user),
        )
        .order_by(PresaleSolution.created_at)
        .all()
    )
    for child in children:
        if child.id != solution.id:
            timeline.append(
                {
                    "id": child.id,
                    "version": child.version,
                    "name": child.name,
                    "status": child.status,
                    "author_name": child.author_name,
                    "created_at": str(child.created_at) if child.created_at else None,
                }
            )

    timeline.sort(key=lambda x: x.get("created_at") or "")
    return timeline


def _load_solution(db: Session, user: User, solution_id: int) -> Optional[PresaleSolution]:
    return (
        db.query(PresaleSolution)
        .filter(PresaleSolution.id == solution_id, tenant(PresaleSolution, user))
        .first()
    )


@router.get("/{solution_id}/compare", response_model=ResponseModel)
def compare_solution_versions(
    solution_id: int,
    compare_with: Optional[int] = Query(
        None, description="对比目标版本ID，不传则对比父版本 parent_id"
    ),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("presale:solution:compare")
    ),
) -> Any:
    """
    方案版本对比

    - 兼容：按成本项名称的增删改
    - 新增：按工站/功能单元结构化对比（新增/删减/变更工站及成本增减）
    - 总成本与毛利变化汇总
    - 版本演进时间轴
    """
    solution = _load_solution(db, current_user, solution_id)
    if not solution:
        return ResponseModel(code=404, message="方案不存在", data=None)

    if compare_with:
        target = _load_solution(db, current_user, compare_with)
        if not target:
            return ResponseModel(code=404, message="对比目标版本不存在", data=None)
    elif solution.parent_id:
        target = _load_solution(db, current_user, solution.parent_id)
        if not target:
            return ResponseModel(code=404, message="父版本不存在", data=None)
    else:
        return ResponseModel(
            code=400,
            message="该方案无父版本，请通过 compare_with 参数指定对比目标",
            data=None,
        )

    old_dict = _solution_to_dict(target, db)
    new_dict = _solution_to_dict(solution, db)
    diff = _compute_diff(old_dict, new_dict)
    timeline = _build_timeline(solution, db, current_user)

    return ResponseModel(
        code=200,
        message="success",
        data={
            "current_version": new_dict,
            "compare_version": old_dict,
            "diff": diff,
            "timeline": timeline,
        },
    )
