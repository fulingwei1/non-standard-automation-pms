# -*- coding: utf-8 -*-
"""IPO 审计就绪度评分。"""

from typing import Any, Dict, List

from app.services.ipo_audit_pack.constants import (
    EVIDENCE_NODES,
    NODE_BY_KEY,
    RISK_CRITICAL,
    RISK_HIGH,
    RISK_LOW,
    RISK_MEDIUM,
    STATUS_ABNORMAL,
    STATUS_COMPLETE,
    STATUS_MISSING,
)


def node_score(status: str, weight: float) -> float:
    """单节点得分：完整满分、异常半权、缺失 0。"""
    if status == STATUS_COMPLETE:
        return float(weight)
    if status == STATUS_ABNORMAL:
        return float(weight) * 0.5
    return 0.0


def risk_level_for_score(score: float) -> str:
    """按 0-100 评分映射风险等级。"""
    if score >= 80:
        return RISK_LOW
    if score >= 60:
        return RISK_MEDIUM
    if score >= 40:
        return RISK_HIGH
    return RISK_CRITICAL


def compute_readiness(node_results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """汇总节点扫描结果，计算 IPO 审计就绪度评分。

    Args:
        node_results: 每个节点至少含 key/status；可选 weight。

    Returns:
        readiness_score (0-100)、risk_level、节点计数与缺口汇总。
    """
    by_key = {item.get("key"): item for item in node_results if item.get("key")}
    total = 0.0
    complete = 0
    missing = 0
    abnormal = 0
    gap_count = 0
    normalized: List[Dict[str, Any]] = []

    for node_def in EVIDENCE_NODES:
        key = node_def["key"]
        weight = float(node_def["weight"])
        item = by_key.get(key) or {}
        status = item.get("status") or STATUS_MISSING
        if status not in (STATUS_COMPLETE, STATUS_MISSING, STATUS_ABNORMAL):
            status = STATUS_MISSING
        gaps = list(item.get("gaps") or [])
        evidence_count = int(item.get("evidence_count") or 0)
        score = node_score(status, weight)
        total += score
        if status == STATUS_COMPLETE:
            complete += 1
        elif status == STATUS_ABNORMAL:
            abnormal += 1
        else:
            missing += 1
        gap_count += len(gaps)
        normalized.append(
            {
                "key": key,
                "name": item.get("name") or node_def["name"],
                "weight": weight,
                "status": status,
                "score": round(score, 2),
                "evidence_count": evidence_count,
                "gaps": gaps,
                "description": item.get("description") or node_def["description"],
            }
        )

    readiness = round(min(100.0, max(0.0, total)), 2)
    return {
        "readiness_score": readiness,
        "risk_level": risk_level_for_score(readiness),
        "node_counts": {
            "total": len(EVIDENCE_NODES),
            "complete": complete,
            "missing": missing,
            "abnormal": abnormal,
        },
        "gap_count": gap_count,
        "nodes": normalized,
    }


def empty_node_result(key: str, gaps: List[str], status: str = STATUS_MISSING) -> Dict[str, Any]:
    """构造空/缺口节点结果。"""
    node = NODE_BY_KEY[key]
    return {
        "key": key,
        "name": node["name"],
        "description": node["description"],
        "status": status,
        "evidence_count": 0,
        "gaps": gaps,
        "evidence_items": [],
    }
