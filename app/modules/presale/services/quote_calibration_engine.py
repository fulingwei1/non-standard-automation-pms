# -*- coding: utf-8 -*-
"""报价偏差与风险校准引擎（本地确定性算法 + 可选 AI 增强）。"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Sequence

from app.modules.presale.services.quote_similarity_matching import (
    COST_BUCKETS,
    _dec,
    classify_cost_bucket,
)

logger = logging.getLogger("presale.quote_calibration")

# 非标自动化常见必有成本项（漏项检查）
CANONICAL_COST_ITEMS = (
    {
        "code": "SITE_DEBUG_TRAVEL",
        "label": "现场调试差旅",
        "bucket": "travel",
        "aliases": ("现场调试差旅", "差旅", "现场差旅", "安装差旅", "travel"),
        "default_ratio": 0.03,
    },
    {
        "code": "FIXTURE_CONSUMABLE",
        "label": "治具耗材",
        "bucket": "material",
        "aliases": ("治具耗材", "治具", "耗材", "fixture"),
        "default_ratio": 0.02,
    },
    {
        "code": "PACKAGING_SHIPPING",
        "label": "包装运输",
        "bucket": "packaging",
        "aliases": ("包装运输", "包装", "运输", "物流", "shipping"),
        "default_ratio": 0.015,
    },
    {
        "code": "WARRANTY_RESERVE",
        "label": "售后质保准备金",
        "bucket": "warranty",
        "aliases": ("售后质保准备金", "质保", "售后准备金", "warranty"),
        "default_ratio": 0.03,
    },
    {
        "code": "OUTSOURCING",
        "label": "外协件/外协加工",
        "bucket": "outsourcing",
        "aliases": ("外协", "外协加工", "外协件", "outsourcing"),
        "default_ratio": 0.08,
    },
    {
        "code": "ASSEMBLY_DEBUG",
        "label": "装配调试工时",
        "bucket": "assembly_debug",
        "aliases": ("装配调试", "调试工时", "装配工时", "assembly"),
        "default_ratio": 0.10,
    },
)

BUCKET_LABELS = {
    "material": "物料",
    "rd_labor": "研发/设计工时",
    "assembly_debug": "装配调试工时",
    "outsourcing": "外协",
    "travel": "差旅/现场",
    "packaging": "包装运输",
    "warranty": "质保准备金",
    "other": "其他",
}

DEFAULT_UNDERPRICE = 0.15
MARGIN_FLOOR_BY_LEVEL = {
    "S": 40.0,
    "A": 35.0,
    "B": 30.0,
    "C": 25.0,
    "DEFAULT": 28.0,
}


def _item_text(item: Dict[str, Any]) -> str:
    parts = [
        item.get("item_name"),
        item.get("cost_category"),
        item.get("item_type"),
        item.get("remark"),
        item.get("specification"),
    ]
    return " ".join(str(p) for p in parts if p).lower()


def _item_amount(item: Dict[str, Any]) -> float:
    if item.get("amount") is not None:
        return _dec(item.get("amount"))
    qty = _dec(item.get("qty") or 1)
    return qty * _dec(item.get("unit_price"))


def _item_cost(item: Dict[str, Any]) -> float:
    if item.get("cost_amount") is not None:
        return _dec(item.get("cost_amount"))
    if item.get("total_cost") is not None:
        return _dec(item.get("qty") or 1) * _dec(item.get("total_cost"))
    if item.get("cost") is not None:
        return _dec(item.get("qty") or 1) * _dec(item.get("cost"))
    return _dec(item.get("material_cost")) + _dec(item.get("labor_cost")) + _dec(
        item.get("overhead_cost")
    )


def aggregate_quote_buckets(items: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    buckets = {k: 0.0 for k in COST_BUCKETS if k != "approved_hours"}
    for item in items or []:
        bucket = classify_cost_bucket(
            item.get("item_type"),
            item.get("cost_category"),
            _item_text(item),
        )
        buckets[bucket] = buckets.get(bucket, 0.0) + max(_item_cost(item), _item_amount(item) * 0.65)
    buckets["total"] = sum(buckets.values())
    return buckets


def historical_bucket_means(similar: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    sums = {k: 0.0 for k in COST_BUCKETS if k not in ("approved_hours",)}
    counts = {k: 0 for k in sums}
    for row in similar:
        breakdown = row.get("cost_breakdown") or {}
        for key in sums:
            val = _dec(breakdown.get(key))
            if val > 0:
                sums[key] += val
                counts[key] += 1
    means = {}
    for key, total in sums.items():
        means[key] = round(total / counts[key], 2) if counts[key] else 0.0
    means["total"] = round(sum(means.values()), 2)
    return means


def detect_missing_items(
    items: Sequence[Dict[str, Any]],
    similar: Sequence[Dict[str, Any]],
    quote_total: float,
) -> List[Dict[str, Any]]:
    """对比相似历史项目常见必有成本项，标出当前报价遗漏项。"""
    text_blob = " | ".join(_item_text(i) for i in items or [])
    hist_means = historical_bucket_means(similar)
    missing: List[Dict[str, Any]] = []

    for canon in CANONICAL_COST_ITEMS:
        present = any(alias in text_blob for alias in canon["aliases"])
        # 历史项目中该分桶出现频率
        present_hist = sum(
            1
            for s in similar
            if _dec((s.get("cost_breakdown") or {}).get(canon["bucket"])) > 0
        )
        freq = present_hist / max(len(similar), 1)
        if present:
            continue
        if present_hist == 0 and not similar:
            # 无历史样本时仍提示行业常识漏项
            suggested = round(max(quote_total, 0) * canon["default_ratio"], 2)
        elif freq < 0.4 and present_hist == 0:
            continue
        else:
            suggested = hist_means.get(canon["bucket"]) or round(
                max(quote_total, 0) * canon["default_ratio"], 2
            )
        missing.append(
            {
                "code": canon["code"],
                "label": canon["label"],
                "bucket": canon["bucket"],
                "severity_rate": round(freq, 2),
                "suggested_amount": round(suggested, 2),
                "reason": (
                    f"相似历史项目中 {present_hist}/{len(similar) or 1} 含「{canon['label']}」"
                    if similar
                    else f"行业常见必有成本项「{canon['label']}」当前报价未体现"
                ),
                "severity": "high" if freq >= 0.6 or not similar else "medium",
            }
        )
    return missing


def detect_underpriced(
    items: Sequence[Dict[str, Any]],
    similar: Sequence[Dict[str, Any]],
    threshold: float = DEFAULT_UNDERPRICE,
) -> List[Dict[str, Any]]:
    """标出显著低于历史实际均值的物料/工时分项。"""
    means = historical_bucket_means(similar)
    current = aggregate_quote_buckets(items)
    warnings: List[Dict[str, Any]] = []
    for bucket, hist_mean in means.items():
        if bucket == "total" or hist_mean <= 0:
            continue
        cur = current.get(bucket, 0.0)
        if cur <= 0:
            continue
        gap_ratio = (hist_mean - cur) / hist_mean
        if gap_ratio <= threshold:
            continue
        low = round(hist_mean * (1 - threshold), 2)
        high = round(hist_mean * (1 + threshold), 2)
        label = BUCKET_LABELS.get(bucket, bucket)
        warnings.append(
            {
                "key": bucket,
                "label": label,
                "current_amount": round(cur, 2),
                "historical_mean": round(hist_mean, 2),
                "gap_pct": round(gap_ratio * 100, 1),
                "suggested_range": {
                    "min": low,
                    "max": high,
                    "target": round(hist_mean, 2),
                },
                "severity": "high" if gap_ratio >= 0.25 else "medium",
                "message": (
                    f"{label} below historical mean by {gap_ratio * 100:.1f}%; "
                    f"suggest calibrate to {low:.0f}-{high:.0f}"
                ),
            }
        )
    return warnings


def predict_margin_bands(
    total_price: float,
    cost_total: float,
    similar: Sequence[Dict[str, Any]],
    project_level: Optional[str] = None,
) -> Dict[str, Any]:
    """保守/中性/乐观三档毛利率预测 + 最低审批红线。"""
    hist_margins = [
        m
        for m in (_dec(s.get("actual_margin_pct")) for s in similar)
        if m is not None
    ]
    hist_avg = sum(hist_margins) / len(hist_margins) if hist_margins else None
    hist_min = min(hist_margins) if hist_margins else None
    hist_max = max(hist_margins) if hist_margins else None

    quoted_margin = None
    if total_price > 0:
        quoted_margin = round((total_price - cost_total) / total_price * 100.0, 2)

    # 本地确定性：用历史分位 + 当前报价微调
    if hist_avg is not None:
        conservative = round(min(hist_min if hist_min is not None else hist_avg, hist_avg - 5), 2)
        neutral = round(hist_avg, 2)
        optimistic = round(max(hist_max if hist_max is not None else hist_avg, hist_avg + 5), 2)
    elif quoted_margin is not None:
        conservative = round(quoted_margin - 8, 2)
        neutral = quoted_margin
        optimistic = round(quoted_margin + 5, 2)
    else:
        conservative, neutral, optimistic = 18.0, 28.0, 35.0

    level = (project_level or "DEFAULT").upper()
    floor = MARGIN_FLOOR_BY_LEVEL.get(level, MARGIN_FLOOR_BY_LEVEL["DEFAULT"])
    below_floor = quoted_margin is not None and quoted_margin < floor

    return {
        "conservative_pct": conservative,
        "neutral_pct": neutral,
        "optimistic_pct": optimistic,
        "quoted_margin_pct": quoted_margin,
        "historical_avg_pct": round(hist_avg, 2) if hist_avg is not None else None,
        "approval_floor_pct": floor,
        "project_level": level if level in MARGIN_FLOOR_BY_LEVEL else "DEFAULT",
        "below_approval_floor": below_floor,
        "approval_hint": (
            f"当前毛利 {quoted_margin}% 低于 {level} 级审批红线 {floor}%，需升级审批或补齐成本"
            if below_floor
            else f"毛利安全线：{level} 级项目最低审批红线 {floor}%"
        ),
    }


def run_local_calibration(
    items: Sequence[Dict[str, Any]],
    similar: Sequence[Dict[str, Any]],
    total_price: float,
    cost_total: float,
    *,
    underprice_threshold: float = DEFAULT_UNDERPRICE,
    project_level: Optional[str] = None,
) -> Dict[str, Any]:
    missing = detect_missing_items(items, similar, total_price or cost_total)
    underpriced = detect_underpriced(items, similar, underprice_threshold)
    margins = predict_margin_bands(total_price, cost_total, similar, project_level)
    risk_score = min(
        100,
        len(missing) * 12 + len(underpriced) * 10 + (20 if margins["below_approval_floor"] else 0),
    )
    return {
        "mode": "local",
        "missing_items": missing,
        "underpriced_warnings": underpriced,
        "margin_bands": margins,
        "risk_score": risk_score,
        "risk_level": "HIGH" if risk_score >= 60 else ("MEDIUM" if risk_score >= 30 else "LOW"),
        "summary": _build_summary(missing, underpriced, margins),
    }


def _build_summary(missing, underpriced, margins) -> str:
    parts = []
    if missing:
        parts.append(f"漏项 {len(missing)} 项")
    if underpriced:
        parts.append(f"偏低预警 {len(underpriced)} 项")
    if margins.get("below_approval_floor"):
        parts.append("毛利低于审批红线")
    if not parts:
        return "对标结果正常，未发现显著漏项或偏低风险"
    return "；".join(parts)


def try_ai_enrich(local_result: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """若外部 LLM Key 可用则补充叙述；失败则原样返回本地结果。"""
    try:
        from app.services.ai_client_service import AIClientService

        ai = AIClientService()
        has_key = bool(
            getattr(ai, "qwen_api_key", None)
            or getattr(ai, "openai_api_key", None)
            or getattr(ai, "zhipu_api_key", None)
            or getattr(ai, "kimi_api_key", None)
        )
        if not has_key:
            local_result["ai_available"] = False
            return local_result

        prompt = (
            "你是非标自动化报价风控专家。基于以下本地校准结果，用中文给出不超过3条可执行建议。"
            "只输出 JSON：{\"advice\":[\"...\"]}。\n"
            f"summary={local_result.get('summary')}\n"
            f"missing={local_result.get('missing_items')}\n"
            f"underpriced={local_result.get('underpriced_warnings')}\n"
            f"margins={local_result.get('margin_bands')}\n"
            f"context_keys={list(context.keys())}"
        )
        resp = ai.generate_solution(prompt, temperature=0.2, max_tokens=600)
        raw = (resp.get("content") or "").strip()
        import json

        raw = raw.strip("`")
        if raw.startswith("json"):
            raw = raw[4:].strip()
        data = json.loads(raw)
        local_result = dict(local_result)
        local_result["mode"] = "ai"
        local_result["ai_available"] = True
        local_result["ai_advice"] = data.get("advice") or []
        return local_result
    except Exception as exc:  # noqa: BLE001 — AI 失败必须回退本地
        logger.info("AI calibration enrich skipped: %s", exc)
        local_result = dict(local_result)
        local_result["ai_available"] = False
        local_result["ai_error"] = str(exc)[:200]
        return local_result
