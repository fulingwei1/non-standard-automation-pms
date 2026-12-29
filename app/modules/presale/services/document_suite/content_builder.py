# -*- coding: utf-8 -*-
"""技术协议 / 商务合同结构化内容自动拟定。"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional


DEFAULT_ACCEPTANCE_METRICS = {
    "cycle_time_sec": None,
    "yield_pct": 98.0,
    "oee_pct": 85.0,
    "cpk": 1.33,
    "trial_hours": 8,
    "trial_pieces": 100,
}

DEFAULT_INTERFACE_DUTIES = [
    {"party": "买方", "item": "厂房空间与地基承重", "notes": "按方案布局图预留"},
    {"party": "买方", "item": "水电气接口", "notes": "电压/气压/冷却水按技术附件"},
    {"party": "买方", "item": "来料与治具", "notes": "提供合格样件与治具接口信息"},
    {"party": "卖方", "item": "设备本体与安全防护", "notes": "符合国标安全要求"},
    {"party": "卖方", "item": "FAT/SAT 执行与培训", "notes": "按验收指标执行"},
]

DEFAULT_WARRANTY_BOUNDARY = {
    "warranty_months": 12,
    "start_event": "FINAL_ACCEPTANCE",
    "consumables_excluded": True,
    "misuse_excluded": True,
    "post_final_acceptance_billable": True,
    "notes": "终验后质保期内正常故障免费；易损件/人为误操作/过保收费，费用不进 COGS",
}


def _plan_stations(plan: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    plan = plan or {}
    stations = plan.get("stations") or plan.get("line_stations") or []
    modules = plan.get("modules") or []
    rows = []
    for idx, station in enumerate(stations, start=1):
        if isinstance(station, str):
            rows.append({"seq": idx, "name": station, "modules": [], "params": {}})
            continue
        rows.append(
            {
                "seq": idx,
                "name": station.get("name") or station.get("station_name") or f"工位{idx}",
                "modules": station.get("modules") or [],
                "params": station.get("params") or station.get("parameters") or {},
            }
        )
    if not rows and modules:
        for idx, mod in enumerate(modules, start=1):
            rows.append(
                {
                    "seq": idx,
                    "name": mod.get("name") or f"模块{idx}",
                    "modules": [mod],
                    "params": mod.get("params") or {},
                }
            )
    return rows


def _metrics_from_plan(plan: Optional[Dict[str, Any]], requirements: Optional[list]) -> Dict[str, Any]:
    metrics = dict(DEFAULT_ACCEPTANCE_METRICS)
    plan = plan or {}
    for key in metrics:
        if plan.get(key) is not None:
            metrics[key] = plan.get(key)
    specs = plan.get("key_specs") or {}
    if isinstance(specs, dict):
        metrics["cycle_time_sec"] = specs.get("ct") or specs.get("cycle_time") or metrics["cycle_time_sec"]
        metrics["yield_pct"] = specs.get("yield") or metrics["yield_pct"]
        metrics["oee_pct"] = specs.get("oee") or metrics["oee_pct"]
        metrics["cpk"] = specs.get("cpk") or metrics["cpk"]
    for req in requirements or []:
        if not isinstance(req, dict):
            continue
        if req.get("ct_seconds") is not None and metrics["cycle_time_sec"] is None:
            metrics["cycle_time_sec"] = req.get("ct_seconds")
        criteria = req.get("acceptance_criteria") or req.get("criteria")
        if criteria:
            metrics["extra_criteria"] = criteria
            break
    return metrics


def build_technical_agreement_content(
    *,
    customer_name: str = "",
    opportunity_name: str = "",
    plan: Optional[Dict[str, Any]] = None,
    requirements: Optional[list] = None,
    equipment_overview: Optional[str] = None,
) -> Dict[str, Any]:
    """从冻结需求 + 售前方案自动生成技术协议结构化内容。"""
    plan = plan or {}
    stations = _plan_stations(plan)
    metrics = _metrics_from_plan(plan, requirements)
    overview = equipment_overview or plan.get("solution_overview") or plan.get("overview") or ""
    process_route = plan.get("process_route") or plan.get("line_layout") or ""
    return {
        "header": {
            "customer_name": customer_name,
            "opportunity_name": opportunity_name,
            "document_type": "TECHNICAL_AGREEMENT",
        },
        "equipment_specs": {
            "overview": overview,
            "process_route": process_route,
            "equipment_type": plan.get("equipment_type") or "",
            "capacity": plan.get("capacity") or plan.get("scale") or "",
        },
        "stations": stations,
        "acceptance_metrics": metrics,
        "interface_duties": list(DEFAULT_INTERFACE_DUTIES),
        "fat_sat_final": {
            "fat": {
                "required": True,
                "criteria": "按验收指标完成工厂验收，连续试产达标",
                "metrics_ref": "acceptance_metrics",
            },
            "sat": {
                "required": True,
                "criteria": "现场安装调试后复验节拍/良率/OEE",
                "metrics_ref": "acceptance_metrics",
            },
            "final": {
                "required": True,
                "criteria": "SAT 通过且遗留问题关闭后终验",
            },
        },
        "warranty_boundary": dict(DEFAULT_WARRANTY_BOUNDARY),
        "wear_parts": plan.get("wear_parts") or [],
        "exclusions": [
            "易损件与耗材不在免费质保范围",
            "客户误操作、改装或未按规范维护导致的故障除外",
            "终验后收费服务费用单列，不计入项目 COGS",
        ],
        "clauses_editable": True,
    }


def default_payment_plan(
    advance: Decimal = Decimal("30"),
    delivery: Decimal = Decimal("40"),
    acceptance: Decimal = Decimal("20"),
    warranty: Decimal = Decimal("10"),
) -> List[Dict[str, Any]]:
    return [
        {"type": "ADVANCE", "label": "预付款", "ratio": float(advance)},
        {"type": "DELIVERY", "label": "发货款", "ratio": float(delivery)},
        {"type": "ACCEPTANCE", "label": "验收款", "ratio": float(acceptance)},
        {"type": "WARRANTY", "label": "质保金", "ratio": float(warranty)},
    ]


def build_contract_draft_content(
    *,
    customer_name: str = "",
    opportunity_name: str = "",
    quote_code: str = "",
    total_amount: Optional[Decimal] = None,
    tax_rate: Optional[Decimal] = None,
    line_items: Optional[list] = None,
    lead_days: Optional[int] = None,
    technical_agreement_id: Optional[int] = None,
    technical_agreement_version: Optional[int] = None,
    payment_plan: Optional[list] = None,
    warranty_months: int = 12,
    penalty_ratio: Decimal = Decimal("10"),
    template_sections: Optional[list] = None,
) -> Dict[str, Any]:
    """从批准报价 + 技术协议 + 合同模板生成商务合同草稿内容。"""
    plan = payment_plan or default_payment_plan()
    return {
        "header": {
            "customer_name": customer_name,
            "opportunity_name": opportunity_name,
            "quote_code": quote_code,
            "document_type": "COMMERCIAL_CONTRACT_DRAFT",
        },
        "subject": {
            "description": f"{opportunity_name or '非标自动化设备'}供货及技术服务",
            "technical_agreement_ref": {
                "id": technical_agreement_id,
                "version_no": technical_agreement_version,
                "attachment": "技术协议作为本合同附件",
            },
        },
        "pricing": {
            "total_amount_with_tax": float(total_amount) if total_amount is not None else None,
            "tax_rate": float(tax_rate) if tax_rate is not None else 13.0,
            "line_items": line_items or [],
            "lead_days": lead_days,
        },
        "payment_milestones": plan,
        "warranty": {
            "months": warranty_months,
            "start_event": "FINAL_ACCEPTANCE",
            "boundary_aligned": True,
        },
        "breach": {
            "penalty_cap_ratio": float(penalty_ratio),
            "notes": "违约金累计不超过合同总价的约定上限",
        },
        "ip_and_dispute": {
            "ip": "设备图纸与软件知识产权归卖方；买方获得使用权",
            "dispute": "协商不成提交卖方所在地有管辖权人民法院",
        },
        "template_sections": template_sections or [],
        "clauses_editable": True,
    }
