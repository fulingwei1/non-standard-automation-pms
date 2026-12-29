# -*- coding: utf-8 -*-
"""终验项目复盘报告：草稿生成、编辑、定稿、导出。"""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from io import StringIO
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.project import Project
from app.models.project_post_mortem import ProjectPostMortem
from app.services.margin_waterfall.bridge import build_margin_waterfall
from app.services.margin_waterfall.constants import (
    POST_MORTEM_APPROVED,
    POST_MORTEM_DRAFT,
    POST_MORTEM_IN_REVIEW,
    POST_MORTEM_TRANSITIONS,
)
from app.services.project_profit_accounting.revenue import money


def _report_no(project: Project) -> str:
    stamp = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    code = (project.project_code or f"P{project.id}")[-12:]
    return f"PM-{code}-{stamp}"


def _delay_reasons(db: Session, project: Project) -> List[Dict[str, Any]]:
    """Top3 延期原因：优先项目问题/里程碑延期，缺失则给结构化占位。"""
    reasons: List[Dict[str, Any]] = []
    try:
        from app.models.issue import Issue

        rows = (
            db.query(Issue)
            .filter(
                Issue.project_id == project.id,
                (Issue.tenant_id == project.tenant_id) | (Issue.tenant_id.is_(None)),
            )
            .order_by(Issue.id.desc())
            .limit(20)
            .all()
        )
        buckets: Dict[str, int] = {}
        for issue in rows:
            key = (
                getattr(issue, "category", None)
                or getattr(issue, "issue_type", None)
                or getattr(issue, "title", None)
                or "未分类问题"
            )
            buckets[str(key)] = buckets.get(str(key), 0) + 1
        for label, count in sorted(buckets.items(), key=lambda x: -x[1])[:3]:
            reasons.append({"reason": label, "count": count, "source": "ISSUE"})
    except Exception:
        pass

    if len(reasons) < 3:
        try:
            from app.models.project.financial import ProjectMilestone

            late = (
                db.query(ProjectMilestone)
                .filter(
                    ProjectMilestone.project_id == project.id,
                    (ProjectMilestone.tenant_id == project.tenant_id)
                    | (ProjectMilestone.tenant_id.is_(None)),
                )
                .all()
            )
            for ms in late:
                planned = getattr(ms, "planned_date", None) or getattr(
                    ms, "target_date", None
                )
                actual = getattr(ms, "actual_date", None) or getattr(
                    ms, "completed_at", None
                )
                if planned and actual and actual > planned:
                    reasons.append(
                        {
                            "reason": getattr(ms, "name", None)
                            or getattr(ms, "title", None)
                            or "里程碑延期",
                            "count": 1,
                            "source": "MILESTONE",
                        }
                    )
                if len(reasons) >= 3:
                    break
        except Exception:
            pass

    while len(reasons) < 3:
        placeholders = [
            "设计变更导致关键路径顺延",
            "长周期物料到货延迟",
            "现场安装条件不具备",
        ]
        reasons.append(
            {
                "reason": placeholders[len(reasons)],
                "count": 0,
                "source": "TEMPLATE",
            }
        )
    return reasons[:3]


def _serialize(row: ProjectPostMortem) -> Dict[str, Any]:
    def _loads(raw: Optional[str]) -> Any:
        if not raw:
            return None
        try:
            return json.loads(raw)
        except Exception:
            return raw

    return {
        "id": row.id,
        "tenant_id": row.tenant_id,
        "project_id": row.project_id,
        "report_no": row.report_no,
        "status": row.status,
        "contracted_margin_amount": float(money(row.contracted_margin_amount)),
        "contracted_margin_rate": float(money(row.contracted_margin_rate)),
        "actual_margin_amount": float(money(row.actual_margin_amount)),
        "actual_margin_rate": float(money(row.actual_margin_rate)),
        "margin_erosion_amount": float(money(row.margin_erosion_amount)),
        "after_sales_expense": float(money(row.after_sales_expense)),
        "module_reuse_rate": (
            float(money(row.module_reuse_rate))
            if row.module_reuse_rate is not None
            else None
        ),
        "waterfall_snapshot": _loads(row.waterfall_snapshot_json),
        "top_overrun_items": _loads(row.top_overrun_items_json) or [],
        "top_delay_reasons": _loads(row.top_delay_reasons_json) or [],
        "leak_attribution": _loads(row.leak_attribution_json) or [],
        "lessons_learned": row.lessons_learned,
        "improvement_actions": row.improvement_actions,
        "feed_back_to_presale": bool(row.feed_back_to_presale),
        "allocation_scheme": row.allocation_scheme,
        "created_by": row.created_by,
        "updated_by": row.updated_by,
        "reviewed_by": row.reviewed_by,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
        "remark": row.remark,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


def generate_draft(
    db: Session,
    *,
    project_id: int,
    tenant_id: int,
    user_id: Optional[int] = None,
    allocation_scheme: Optional[str] = None,
    lessons_learned: Optional[str] = None,
    improvement_actions: Optional[str] = None,
) -> Dict[str, Any]:
    """一键拉取真实瀑布数据生成复盘草稿。"""
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        return {"error": "项目不存在或不属于当前公司"}

    waterfall = build_margin_waterfall(
        db,
        project_id,
        tenant_id=tenant_id,
        allocation_scheme=allocation_scheme,
    )
    if waterfall.get("error"):
        return waterfall

    existing = (
        db.query(ProjectPostMortem)
        .filter(
            ProjectPostMortem.tenant_id == tenant_id,
            ProjectPostMortem.project_id == project_id,
            ProjectPostMortem.status.in_(
                [POST_MORTEM_DRAFT, POST_MORTEM_IN_REVIEW]
            ),
        )
        .order_by(ProjectPostMortem.id.desc())
        .first()
    )

    after_amt = money((waterfall.get("after_sales_expense") or {}).get("amount") or 0)
    payload = dict(
        contracted_margin_amount=money(waterfall["signed_baseline_margin"]),
        contracted_margin_rate=money(waterfall["signed_baseline_margin_rate"]),
        actual_margin_amount=money(waterfall["actual_final_margin"]),
        actual_margin_rate=money(waterfall["actual_final_margin_rate"]),
        margin_erosion_amount=money(waterfall["margin_erosion_amount"]),
        after_sales_expense=after_amt,
        module_reuse_rate=(
            money(waterfall["module_reuse_rate"])
            if waterfall.get("module_reuse_rate") is not None
            else None
        ),
        waterfall_snapshot_json=json.dumps(waterfall, ensure_ascii=False),
        top_overrun_items_json=json.dumps(
            waterfall.get("top_overrun_items") or [], ensure_ascii=False
        ),
        top_delay_reasons_json=json.dumps(
            _delay_reasons(db, project), ensure_ascii=False
        ),
        leak_attribution_json=json.dumps(
            waterfall.get("leak_attribution") or [], ensure_ascii=False
        ),
        allocation_scheme=waterfall.get("allocation_scheme"),
        updated_by=user_id,
    )
    if lessons_learned is not None:
        payload["lessons_learned"] = lessons_learned
    if improvement_actions is not None:
        payload["improvement_actions"] = improvement_actions

    if existing:
        for key, value in payload.items():
            setattr(existing, key, value)
        row = existing
    else:
        row = ProjectPostMortem(
            tenant_id=tenant_id,
            project_id=project_id,
            report_no=_report_no(project),
            status=POST_MORTEM_DRAFT,
            created_by=user_id,
            feed_back_to_presale=False,
            **payload,
        )
        db.add(row)

    db.flush()
    return _serialize(row)


def update_post_mortem(
    db: Session,
    *,
    post_mortem_id: int,
    tenant_id: int,
    user_id: Optional[int] = None,
    lessons_learned: Optional[str] = None,
    improvement_actions: Optional[str] = None,
    feed_back_to_presale: Optional[bool] = None,
    remark: Optional[str] = None,
    status: Optional[str] = None,
) -> Dict[str, Any]:
    row = (
        db.query(ProjectPostMortem)
        .filter(
            ProjectPostMortem.id == post_mortem_id,
            ProjectPostMortem.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        return {"error": "复盘报告不存在"}
    if row.status == POST_MORTEM_APPROVED:
        return {"error": "已定稿报告不可编辑"}

    if lessons_learned is not None:
        row.lessons_learned = lessons_learned
    if improvement_actions is not None:
        row.improvement_actions = improvement_actions
    if feed_back_to_presale is not None:
        row.feed_back_to_presale = bool(feed_back_to_presale)
    if remark is not None:
        row.remark = remark
    if status is not None and status != row.status:
        allowed = POST_MORTEM_TRANSITIONS.get(row.status, set())
        if status not in allowed:
            return {"error": f"状态不可从 {row.status} 变更为 {status}"}
        row.status = status
    row.updated_by = user_id
    db.flush()
    return _serialize(row)


def approve_post_mortem(
    db: Session,
    *,
    post_mortem_id: int,
    tenant_id: int,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    row = (
        db.query(ProjectPostMortem)
        .filter(
            ProjectPostMortem.id == post_mortem_id,
            ProjectPostMortem.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        return {"error": "复盘报告不存在"}
    if row.status == POST_MORTEM_APPROVED:
        return _serialize(row)
    allowed = POST_MORTEM_TRANSITIONS.get(row.status, set())
    if POST_MORTEM_APPROVED not in allowed:
        return {"error": f"当前状态 {row.status} 不可定稿"}
    row.status = POST_MORTEM_APPROVED
    row.reviewed_by = user_id
    row.reviewed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    row.updated_by = user_id
    db.flush()
    return _serialize(row)


def get_post_mortem(
    db: Session, *, post_mortem_id: int, tenant_id: int
) -> Dict[str, Any]:
    row = (
        db.query(ProjectPostMortem)
        .filter(
            ProjectPostMortem.id == post_mortem_id,
            ProjectPostMortem.tenant_id == tenant_id,
        )
        .first()
    )
    if not row:
        return {"error": "复盘报告不存在"}
    return _serialize(row)


def list_post_mortems(
    db: Session,
    *,
    tenant_id: int,
    project_id: Optional[int] = None,
    status: Optional[str] = None,
    offset: int = 0,
    limit: int = 20,
) -> Dict[str, Any]:
    query = db.query(ProjectPostMortem).filter(
        ProjectPostMortem.tenant_id == tenant_id
    )
    if project_id is not None:
        query = query.filter(ProjectPostMortem.project_id == project_id)
    if status:
        query = query.filter(ProjectPostMortem.status == status)
    total = query.count()
    rows = (
        query.order_by(ProjectPostMortem.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "total": total,
        "items": [_serialize(r) for r in rows],
    }


def export_post_mortem(
    db: Session,
    *,
    post_mortem_id: int,
    tenant_id: int,
    fmt: str = "json",
) -> Dict[str, Any]:
    data = get_post_mortem(
        db, post_mortem_id=post_mortem_id, tenant_id=tenant_id
    )
    if data.get("error"):
        return data
    fmt = (fmt or "json").lower()
    if fmt == "json":
        return {"format": "json", "content": json.dumps(data, ensure_ascii=False, indent=2), "data": data}
    if fmt == "csv":
        buf = StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "report_no",
                "project_id",
                "status",
                "contracted_margin",
                "actual_margin",
                "erosion",
                "after_sales_expense",
                "feed_back_to_presale",
            ]
        )
        writer.writerow(
            [
                data["report_no"],
                data["project_id"],
                data["status"],
                data["contracted_margin_amount"],
                data["actual_margin_amount"],
                data["margin_erosion_amount"],
                data["after_sales_expense"],
                data["feed_back_to_presale"],
            ]
        )
        writer.writerow([])
        writer.writerow(["leak_code", "leak_label", "erosion_amount", "share_pct"])
        for leak in data.get("leak_attribution") or []:
            writer.writerow(
                [
                    leak.get("code"),
                    leak.get("label"),
                    leak.get("erosion_amount"),
                    leak.get("erosion_share_pct"),
                ]
            )
        return {"format": "csv", "content": buf.getvalue(), "data": data}
    if fmt in ("md", "markdown"):
        lines = [
            f"# 项目复盘报告 {data['report_no']}",
            "",
            f"- 项目ID: {data['project_id']}",
            f"- 状态: {data['status']}",
            f"- 签约毛利: {data['contracted_margin_amount']} ({data['contracted_margin_rate']}%)",
            f"- 实际终验毛利: {data['actual_margin_amount']} ({data['actual_margin_rate']}%)",
            f"- 毛利滑坡: {data['margin_erosion_amount']}",
            f"- 终验后售后期间费用(不进COGS): {data['after_sales_expense']}",
            f"- 模块复用率: {data.get('module_reuse_rate')}",
            f"- 反哺售前: {data.get('feed_back_to_presale')}",
            "",
            "## Top5 成本超支",
        ]
        for item in data.get("top_overrun_items") or []:
            lines.append(
                f"- {item.get('label')}: {item.get('overrun_amount')}"
            )
        lines.append("")
        lines.append("## Top3 延期原因")
        for item in data.get("top_delay_reasons") or []:
            lines.append(f"- {item.get('reason')} ({item.get('source')})")
        lines.append("")
        lines.append("## 经验教训")
        lines.append(data.get("lessons_learned") or "（待补充）")
        lines.append("")
        lines.append("## 改进动作")
        lines.append(data.get("improvement_actions") or "（待补充）")
        return {"format": "markdown", "content": "\n".join(lines), "data": data}
    return {"error": f"不支持的导出格式: {fmt}"}
