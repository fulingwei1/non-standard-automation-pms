# -*- coding: utf-8 -*-
"""三级成本红线判定与止损建议。"""

from typing import Any, Dict, List, Optional, Tuple

from app.services.margin_cost_redline.defaults import (
    DEFAULT_THRESHOLDS,
    RISK_GREEN,
    RISK_RED,
    RISK_YELLOW,
)


def thresholds_as_dict(row=None) -> Dict[str, float]:
    src = DEFAULT_THRESHOLDS if row is None else None
    if row is not None:
        return {
            "budget_burn_yellow_pct": float(row.budget_burn_yellow_pct),
            "progress_lag_pct": float(row.progress_lag_pct),
            "forecast_margin_yellow_pct": float(row.forecast_margin_yellow_pct),
            "forecast_margin_red_pct": float(row.forecast_margin_red_pct),
            "loss_margin_red_pct": float(row.loss_margin_red_pct),
            "project_id": row.project_id,
            "remark": row.remark,
        }
    return {
        "budget_burn_yellow_pct": float(src["budget_burn_yellow_pct"]),
        "progress_lag_pct": float(src["progress_lag_pct"]),
        "forecast_margin_yellow_pct": float(src["forecast_margin_yellow_pct"]),
        "forecast_margin_red_pct": float(src["forecast_margin_red_pct"]),
        "loss_margin_red_pct": float(src["loss_margin_red_pct"]),
        "project_id": None,
        "remark": None,
    }


def evaluate_risk_level(
    *,
    budget_burn_pct: Optional[float],
    progress_pct: float,
    current_margin_rate: Optional[float],
    forecast_margin_rate: Optional[float],
    thresholds: Dict[str, float],
) -> str:
    """红 / 黄 / 绿灯判定。

    红灯：预计毛利率 < 红灯阈值，或当前毛利率 <= 亏本红线。
    黄灯：预算消耗率 > 黄灯且进度落后，或预计毛利率 < 黄灯阈值。
    其余绿灯。
    """
    yellow_burn = thresholds["budget_burn_yellow_pct"]
    lag = thresholds["progress_lag_pct"]
    yellow_margin = thresholds["forecast_margin_yellow_pct"]
    red_margin = thresholds["forecast_margin_red_pct"]
    loss_line = thresholds["loss_margin_red_pct"]

    if current_margin_rate is not None and current_margin_rate <= loss_line:
        return RISK_RED
    if forecast_margin_rate is not None and forecast_margin_rate < red_margin:
        return RISK_RED

    progress_lagging = False
    if budget_burn_pct is not None:
        progress_lagging = budget_burn_pct - progress_pct >= lag

    yellow = False
    if budget_burn_pct is not None and budget_burn_pct > yellow_burn and progress_lagging:
        yellow = True
    if forecast_margin_rate is not None and forecast_margin_rate < yellow_margin:
        yellow = True

    if yellow:
        return RISK_YELLOW
    return RISK_GREEN


def build_root_causes(
    *,
    risk_level: str,
    budget_burn_pct: Optional[float],
    progress_pct: float,
    current_margin_rate: Optional[float],
    forecast_margin_rate: Optional[float],
    overrun_sources: Dict[str, Any],
    thresholds: Dict[str, float],
) -> List[str]:
    causes: List[str] = []
    if current_margin_rate is not None and current_margin_rate <= thresholds["loss_margin_red_pct"]:
        causes.append(
            f"当前毛利率 {current_margin_rate:.1f}% 已触及或低于亏本红线"
        )
    if forecast_margin_rate is not None and forecast_margin_rate < thresholds["forecast_margin_red_pct"]:
        causes.append(
            f"预计完工毛利率 {forecast_margin_rate:.1f}% 低于红灯线 "
            f"{thresholds['forecast_margin_red_pct']:.0f}%"
        )
    elif forecast_margin_rate is not None and forecast_margin_rate < thresholds["forecast_margin_yellow_pct"]:
        causes.append(
            f"预计完工毛利率 {forecast_margin_rate:.1f}% 低于目标红线 "
            f"{thresholds['forecast_margin_yellow_pct']:.0f}%"
        )
    if (
        budget_burn_pct is not None
        and budget_burn_pct > thresholds["budget_burn_yellow_pct"]
        and budget_burn_pct - progress_pct >= thresholds["progress_lag_pct"]
    ):
        causes.append(
            f"预算消耗率 {budget_burn_pct:.1f}% 且进度仅 {progress_pct:.1f}%，消耗快于进度"
        )
    for key in ("material", "labor", "change_rework"):
        src = overrun_sources.get(key) or {}
        if src.get("triggered"):
            causes.append(
                f"{src['label']}：实际 {src['actual']:.2f} / 预算 {src['budget']:.2f}"
            )
    if risk_level != RISK_GREEN and not causes:
        causes.append("综合成本与毛利指标触及预警阈值")
    return causes


def build_suggested_actions(
    risk_level: str, overrun_sources: Dict[str, Any]
) -> List[str]:
    if risk_level == RISK_GREEN:
        return ["维持周度成本复盘，关注采购与工时偏差"]

    actions: List[str] = []
    material = overrun_sources.get("material") or {}
    labor = overrun_sources.get("labor") or {}
    change = overrun_sources.get("change_rework") or {}

    if material.get("triggered") or risk_level == RISK_RED:
        actions.append("冻结非必要采购，复核在途订单与替代料")
    if labor.get("triggered") or risk_level == RISK_RED:
        actions.append("复核现场调试工时，压缩无效加班与返工工时")
    if change.get("triggered"):
        actions.append("梳理变更/返工成本，发起客户变更签证或费用确认")
    if risk_level == RISK_RED:
        actions.append("升级至管理层止损评审，评估范围裁剪或合同补充")
    if risk_level == RISK_YELLOW and not actions:
        actions.append("制定两周纠偏计划并跟踪预算消耗与进度对齐")
    # 去重保序
    seen = set()
    ordered = []
    for a in actions:
        if a not in seen:
            seen.add(a)
            ordered.append(a)
    return ordered


def score_for_sort(risk_level: str, forecast_margin_rate: Optional[float]) -> Tuple[int, float]:
    """排行：红 > 黄 > 绿，同级按预计毛利率升序。"""
    order = {RISK_RED: 0, RISK_YELLOW: 1, RISK_GREEN: 2}
    margin = forecast_margin_rate if forecast_margin_rate is not None else 999.0
    return (order.get(risk_level, 9), margin)
