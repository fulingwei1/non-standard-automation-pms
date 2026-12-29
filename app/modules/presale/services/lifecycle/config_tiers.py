"""同工单多档配置方案：独立核价、主档派生、选定签约档与对比视图。"""

from __future__ import annotations

import copy
from datetime import datetime
from decimal import Decimal
from typing import Any

from fastapi import HTTPException
from sqlalchemy import inspect
from sqlalchemy.orm.attributes import flag_modified

from app.modules.presale.models.lifecycle import PresaleFlowConfigTier
from .access import demand
from .engineering import expect, move
from .planning import margin_policy

# 默认三档：编码固定，标签可在保存时覆盖
DEFAULT_TIERS = {
    "basic": {"label": "降本版", "sort": 1},
    "standard": {"label": "标配版", "sort": 2},
    "premium": {"label": "高配版", "sort": 3},
}
MAX_TIERS = 3


def table_ready(db) -> bool:
    return inspect(db.connection()).has_table(PresaleFlowConfigTier.__tablename__)


def require_table(db):
    if not table_ready(db):
        raise HTTPException(
            503, "当前环境尚未安装多档配置表，请先执行 20270101_presale_config_tiers 迁移"
        )


def normalize_code(code: str) -> str:
    value = (code or "").strip().lower()
    if value not in DEFAULT_TIERS:
        raise ValueError("档位编码仅支持 basic / standard / premium")
    return value


def default_label(code: str, override: str | None = None) -> str:
    if override and override.strip():
        return override.strip()[:50]
    return DEFAULT_TIERS[code]["label"]


def _query_rows(db, flow, *, active_only: bool):
    require_table(db)
    filters = [
        PresaleFlowConfigTier.flow_id == flow.id,
        PresaleFlowConfigTier.tenant_id == flow.tenant_id,
    ]
    if active_only:
        filters.append(PresaleFlowConfigTier.is_active.is_(True))
    return (
        db.query(PresaleFlowConfigTier)
        .filter(*filters)
        .order_by(PresaleFlowConfigTier.sort_order, PresaleFlowConfigTier.id)
        .all()
    )


def _active_rows(db, flow):
    return _query_rows(db, flow, active_only=True)


def list_rows(db, flow):
    if not table_ready(db):
        return []
    return _active_rows(db, flow)


def list_stored_rows(db, flow):
    """含已停用行，用于重开方案后复用同一档位编码。"""
    if not table_ready(db):
        return []
    return _query_rows(db, flow, active_only=False)


def get_row(db, flow, tier_code: str) -> PresaleFlowConfigTier | None:
    code = normalize_code(tier_code)
    for row in list_rows(db, flow):
        if row.tier_code == code:
            return row
    return None


def _public_item(line: dict) -> dict:
    return {
        "name": line.get("name"),
        "unit": line.get("unit"),
        "quantity": line.get("quantity"),
        "category": line.get("category"),
        "unit_price": line.get("unit_price"),
        "total_price": line.get("total_price"),
        "description": line.get("description") or "",
    }


def public_estimate(estimate: dict | None) -> dict | None:
    """客户可见字段：不含成本底价与毛利。"""
    if not estimate:
        return None
    pricing = estimate.get("pricing") or {}
    return {
        "overview": estimate.get("overview"),
        "lead_days": estimate.get("lead_days"),
        "kinds": estimate.get("kinds"),
        "pricing": {
            "subtotal": pricing.get("subtotal"),
            "tax": pricing.get("tax"),
            "total": pricing.get("total"),
            "tax_pct": pricing.get("tax_pct"),
            "tier": pricing.get("tier"),
            "items": [_public_item(i) for i in pricing.get("items") or []],
        },
    }


def serialize_row(row: PresaleFlowConfigTier, *, include_cost: bool) -> dict:
    estimate = row.estimate or {}
    pricing = estimate.get("pricing") or {}
    payload = {
        "id": row.id,
        "tier_code": row.tier_code,
        "tier_label": row.tier_label,
        "sort_order": row.sort_order,
        "is_primary": bool(row.is_primary),
        "is_selected": bool(row.is_selected),
        "lead_days": row.lead_days or estimate.get("lead_days"),
        "highlights": row.highlights or "",
        "config_diff": row.config_diff or "",
        "cloned_from": row.cloned_from,
        "item_count": len((pricing.get("items") or [])),
        "subtotal": pricing.get("subtotal"),
        "tax": pricing.get("tax"),
        "total": pricing.get("total"),
    }
    if include_cost:
        payload.update(
            cost_total=pricing.get("cost_total"),
            gross_margin=pricing.get("gross_margin"),
            margin_policy=estimate.get("margin_policy"),
            estimate=estimate,
        )
    else:
        payload["estimate"] = public_estimate(estimate)
    return payload


def comparison_view(db, flow, *, include_cost: bool) -> dict:
    rows = [serialize_row(r, include_cost=include_cost) for r in list_rows(db, flow)]
    selected = next((r["tier_code"] for r in rows if r["is_selected"]), flow.selected_tier)
    return {
        "selected_tier": selected,
        "tiers": rows,
        "max_tiers": MAX_TIERS,
        "defaults": {k: v["label"] for k, v in DEFAULT_TIERS.items()},
    }


def ensure_legacy_tier(db, flow):
    """旧单档单据：若仅有 estimate 而无档位行，按 estimate.tier 惰性补一条。"""
    if not table_ready(db):
        return
    if list_rows(db, flow):
        return
    estimate = (flow.data or {}).get("estimate")
    if not estimate:
        return
    code = normalize_code((estimate.get("request") or {}).get("tier") or "standard")
    reused = next((r for r in list_stored_rows(db, flow) if r.tier_code == code), None)
    if reused:
        reused.tier_label = default_label(code)
        reused.is_primary = True
        reused.is_selected = True
        reused.is_active = True
        reused.lead_days = estimate.get("lead_days")
        reused.estimate = copy.deepcopy(estimate)
        flow.selected_tier = code
        db.flush()
        return
    row = PresaleFlowConfigTier(
        tenant_id=flow.tenant_id,
        flow_id=flow.id,
        tier_code=code,
        tier_label=default_label(code),
        sort_order=DEFAULT_TIERS[code]["sort"],
        is_primary=True,
        is_selected=True,
        is_active=True,
        lead_days=estimate.get("lead_days"),
        estimate=copy.deepcopy(estimate),
    )
    db.add(row)
    flow.selected_tier = code
    db.flush()


def sync_active_estimate(flow, row: PresaleFlowConfigTier):
    """下游报价/交接仍读 flow.data['estimate']，与选定/当前编辑档保持一致。"""
    data = dict(flow.data or {})
    data["estimate"] = copy.deepcopy(row.estimate or {})
    data["active_tier"] = row.tier_code
    flow.data = data
    # 仅对 SQLAlchemy 实例标记 JSON 变更；单元测试可用 SimpleNamespace
    if hasattr(flow, "_sa_instance_state"):
        flag_modified(flow, "data")


def upsert_from_cost(db, user, flow, cmd, result: dict):
    """核价保存后写入/更新对应档位；首档自动作为主档与选定档。"""
    require_table(db)
    # 与既有 cost 动作共用 quote:create/cost:read，避免抬高单档核价权限门槛
    demand(db, user, "quote:create", "cost:read")
    code = normalize_code(getattr(cmd, "tier", "standard"))
    stored = list_stored_rows(db, flow)
    rows = [r for r in stored if r.is_active]
    existing = next((r for r in stored if r.tier_code == code), None)
    if existing is None and len(rows) >= MAX_TIERS:
        raise ValueError(f"同一工单最多维护 {MAX_TIERS} 套配置档位")
    if existing is not None and not existing.is_active and len(rows) >= MAX_TIERS:
        raise ValueError(f"同一工单最多维护 {MAX_TIERS} 套配置档位")
    label = default_label(code, getattr(cmd, "tier_label", None))
    highlights = (getattr(cmd, "highlights", None) or "").strip()[:2000]
    config_diff = (getattr(cmd, "config_diff", None) or "").strip()[:2000]
    if existing is None:
        existing = PresaleFlowConfigTier(
            tenant_id=flow.tenant_id,
            flow_id=flow.id,
            tier_code=code,
            tier_label=label,
            sort_order=DEFAULT_TIERS[code]["sort"],
            is_primary=not rows,
            is_selected=not rows,
            is_active=True,
            estimate={},
        )
        db.add(existing)
        db.flush()
    else:
        existing.tier_label = label
        if not existing.is_active and not rows:
            existing.is_primary = True
    existing.lead_days = result.get("lead_days")
    existing.highlights = highlights or existing.highlights
    existing.config_diff = config_diff or existing.config_diff
    existing.estimate = copy.deepcopy(result)
    existing.is_active = True
    others = [r for r in rows if r.id != existing.id]
    if existing.is_selected or not any(r.is_selected for r in others):
        for r in others:
            r.is_selected = False
        existing.is_selected = True
        flow.selected_tier = code
    sync_active_estimate(flow, existing)
    db.flush()
    return existing


def clone_tier(db, user, flow, cmd):
    """从主档（或指定源档）派生新档，复制核价快照供微调。"""
    require_table(db)
    demand(db, user, "quote_tier:manage", "quote:create", "cost:read")
    expect(flow, "COSTED", "PLANNED")
    ensure_legacy_tier(db, flow)
    source_code = normalize_code(cmd.source_tier)
    target_code = normalize_code(cmd.tier)
    if source_code == target_code:
        raise ValueError("派生档位不能与源档相同")
    stored = list_stored_rows(db, flow)
    rows = [r for r in stored if r.is_active]
    target = next((r for r in stored if r.tier_code == target_code), None)
    if target and target.is_active:
        raise ValueError("目标档位已存在，请直接编辑或先删除")
    if target is None and len(rows) >= MAX_TIERS:
        raise ValueError(f"同一工单最多维护 {MAX_TIERS} 套配置档位")
    source = next((r for r in rows if r.tier_code == source_code), None)
    if not source or not source.estimate:
        raise ValueError("源档尚未完成核价，无法派生")
    row = _clone_snapshot(flow, source, target, target_code, cmd)
    if target is None:
        db.add(row)
    db.flush()
    return row


def _clone_snapshot(flow, source, target, target_code, cmd):
    """复制源档核价快照到目标档；已停用的同编码行直接复用。"""
    estimate = copy.deepcopy(source.estimate)
    request = dict(estimate.get("request") or {})
    request["tier"] = target_code
    estimate["request"] = request
    if estimate.get("pricing"):
        pricing = dict(estimate["pricing"])
        pricing["tier"] = target_code
        estimate["pricing"] = pricing
    diff = (getattr(cmd, "config_diff", None) or "").strip()[:2000] or (
        f"由{source.tier_label}派生，待微调配置"
    )
    label = default_label(target_code, getattr(cmd, "tier_label", None))
    if target is None:
        return PresaleFlowConfigTier(
            tenant_id=flow.tenant_id,
            flow_id=flow.id,
            tier_code=target_code,
            tier_label=label,
            sort_order=DEFAULT_TIERS[target_code]["sort"],
            is_primary=False,
            is_selected=False,
            is_active=True,
            lead_days=source.lead_days,
            highlights=source.highlights,
            config_diff=diff,
            cloned_from=source.tier_code,
            estimate=estimate,
        )
    target.tier_label = label
    target.sort_order = DEFAULT_TIERS[target_code]["sort"]
    target.is_primary = False
    target.is_selected = False
    target.is_active = True
    target.lead_days = source.lead_days
    target.highlights = source.highlights
    target.config_diff = diff
    target.cloned_from = source.tier_code
    target.estimate = estimate
    return target


def select_tier(db, user, flow, cmd):
    """明确选定最终中标/签约档；后续工程评审与交接仅使用该档。"""
    require_table(db)
    demand(db, user, "quote_tier:manage", "quote:create", "cost:read")
    # 仅核价完成后、提交工程评审前可选定；评审后改档会与方案/报价快照脱节
    expect(flow, "COSTED")
    if not cmd.verified:
        raise ValueError("请确认已核对各档差异后再选定签约档位")
    ensure_legacy_tier(db, flow)
    code = normalize_code(cmd.tier)
    rows = list_rows(db, flow)
    target = next((r for r in rows if r.tier_code == code), None)
    if not target or not target.estimate:
        raise ValueError("选定档位不存在或尚未核价")
    pricing = target.estimate.get("pricing") or {}
    margin = Decimal(str(pricing.get("gross_margin") or 0))
    policy = margin_policy(margin)
    # 毛利红线：低于下限的档位不可直接选定为签约档（需先退回核价或走特批流程）
    if policy["level"] == "below" and flow.status == "COSTED":
        raise ValueError(
            f"「{target.tier_label}」毛利率 {margin}% 低于系统红线 {policy['minimum']}%，"
            "请退回重新核价或在报价提交时申请低毛利特批"
        )
    for r in rows:
        r.is_selected = r.id == target.id
    flow.selected_tier = code
    sync_active_estimate(flow, target)
    data = dict(flow.data or {})
    data["selected_tier"] = {
        "tier": code,
        "label": target.tier_label,
        "at": datetime.now().isoformat(),
        "by": user.id,
        "margin_policy": policy,
    }
    flow.data = data
    if hasattr(flow, "_sa_instance_state"):
        flag_modified(flow, "data")
    db.flush()
    return target


def activate_tier(db, user, flow, cmd):
    """切换当前编辑档：载入该档 estimate，并回到 PLANNED 以便微调后再次核价。"""
    require_table(db)
    demand(db, user, "quote_tier:manage", "quote:create", "cost:read")
    expect(flow, "COSTED", "PLANNED")
    ensure_legacy_tier(db, flow)
    code = normalize_code(cmd.tier)
    row = get_row(db, flow, code)
    if not row:
        raise ValueError("档位不存在")
    if flow.status == "COSTED":
        move(db, flow, "PLANNED")
    sync_active_estimate(flow, row)
    db.flush()
    return row


def require_selected_for_handover(flow, db=None):
    """签约交接前：多档场景必须已选定；旧单档无表/无多档时放行。"""
    if db is not None and not table_ready(db):
        return
    selected = flow.selected_tier or (flow.data or {}).get("selected_tier", {})
    if isinstance(selected, dict):
        selected = selected.get("tier") or flow.selected_tier
    if db is not None:
        rows = list_rows(db, flow)
        if len(rows) <= 1:
            return
        if not selected or not any(r.is_selected and r.tier_code == selected for r in rows):
            raise ValueError("请先选定最终签约档位，再进行项目交接")
        active = (flow.data or {}).get("active_tier") or (
            (flow.data or {}).get("estimate", {}).get("request") or {}
        ).get("tier")
        if active and selected and active != selected:
            raise ValueError("当前核价快照与选定签约档不一致，请重新选定档位")
    elif selected is None and (flow.data or {}).get("estimate"):
        # 无 db 时仅检查字段存在性（兼容旧调用）
        return


def build_comparison_payload(db, flow, *, include_cost: bool) -> list[dict[str, Any]]:
    """供 PDF 使用的档位对比载荷。"""
    ensure_legacy_tier(db, flow)
    rows = list_rows(db, flow)
    if not rows:
        raise ValueError("尚无已核价的配置档位，无法导出对比")
    payload = []
    for row in rows:
        estimate = row.estimate or {}
        pricing = estimate.get("pricing") or {}
        items = pricing.get("items") or []
        entry = {
            "tier_code": row.tier_code,
            "tier_label": row.tier_label,
            "total": pricing.get("total") or pricing.get("subtotal") or "0",
            "subtotal": pricing.get("subtotal") or "0",
            "tax": pricing.get("tax") or "0",
            "item_count": len(items),
            "lead_days": row.lead_days or estimate.get("lead_days") or 0,
            "validity_days": 30,
            "discount": "0",
            "highlights": row.highlights or "",
            "config_diff": row.config_diff or "",
            "is_selected": bool(row.is_selected),
            "items": items if include_cost else [_public_item(i) for i in items],
        }
        if include_cost:
            entry["cost_total"] = pricing.get("cost_total")
            entry["gross_margin"] = pricing.get("gross_margin")
            entry["margin_policy"] = estimate.get("margin_policy")
        payload.append(entry)
    return payload
