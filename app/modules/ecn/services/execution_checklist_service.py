# -*- coding: utf-8 -*-
"""ECN 落地执行核销清单服务。"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.ecn.core import Ecn
from app.models.ecn.execution_checklist import (
    CHECKLIST_PHASES,
    ITEM_DONE,
    ITEM_PENDING,
    ITEM_SKIPPED,
    EcnExecutionChecklistItem,
)

DEFAULT_TITLES = {
    "DRAWING_CHANGE": "图纸/BOM 版本已更新并发布",
    "ORDER_CHANGE": "采购/外协订单已改单或通知供应商",
    "MATERIAL_CHANGE": "在制/库存旧料已按处置单换料完成",
    "QC": "变更后质检/验证已通过",
}


class ExecutionChecklistService:
    """四阶段核销：改图 → 改单 → 换料 → 质检。"""

    def __init__(self, db: Session):
        self.db = db

    def _get_ecn(self, ecn_id: int) -> Ecn:
        ecn = self.db.query(Ecn).filter(Ecn.id == ecn_id).first()
        if not ecn:
            raise ValueError(f"ECN {ecn_id} 不存在")
        return ecn

    def _serialize(self, item: EcnExecutionChecklistItem) -> Dict[str, Any]:
        return {
            "id": item.id,
            "ecn_id": item.ecn_id,
            "phase": item.phase,
            "phase_name": item.phase_name,
            "phase_order": item.phase_order,
            "title": item.title,
            "is_checked": bool(item.is_checked),
            "status": item.status,
            "executor_id": item.executor_id,
            "executor_name": item.executor_name,
            "completed_at": item.completed_at.isoformat() if item.completed_at else None,
            "checked_by": item.checked_by,
            "checked_at": item.checked_at.isoformat() if item.checked_at else None,
            "evidence_note": item.evidence_note,
            "evidence_refs": item.evidence_refs or [],
            "remark": item.remark,
        }

    def _summary(self, items: List[EcnExecutionChecklistItem]) -> Dict[str, Any]:
        total = len(items)
        done = sum(1 for i in items if i.status in (ITEM_DONE, ITEM_SKIPPED))
        pending = total - done
        all_done = total > 0 and pending == 0
        return {
            "total": total,
            "done": done,
            "pending": pending,
            "all_cleared": all_done,
            "blocking": total > 0 and not all_done,
            "status": (
                "NOT_INITIALIZED"
                if total == 0
                else ("CLEARED" if all_done else "INCOMPLETE")
            ),
            "message": (
                "未初始化核销清单（兼容老 ECN，不拦截流转）"
                if total == 0
                else (
                    "四阶段核销已全部完成"
                    if all_done
                    else f"尚有 {pending} 项未核销，建议完成后再关闭/验证"
                )
            ),
        }

    def ensure_initialized(
        self, ecn_id: int, *, tenant_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """幂等初始化四阶段核销项。"""
        ecn = self._get_ecn(ecn_id)
        existing = (
            self.db.query(EcnExecutionChecklistItem)
            .filter(EcnExecutionChecklistItem.ecn_id == ecn_id)
            .count()
        )
        if existing == 0:
            for phase, name, order in CHECKLIST_PHASES:
                self.db.add(
                    EcnExecutionChecklistItem(
                        tenant_id=tenant_id if tenant_id is not None else ecn.tenant_id,
                        ecn_id=ecn_id,
                        phase=phase,
                        phase_name=name,
                        phase_order=order,
                        title=DEFAULT_TITLES[phase],
                        is_checked=False,
                        status=ITEM_PENDING,
                    )
                )
            self.db.commit()
        return self.get_checklist(ecn_id)

    def get_checklist(self, ecn_id: int) -> Dict[str, Any]:
        self._get_ecn(ecn_id)
        items = (
            self.db.query(EcnExecutionChecklistItem)
            .filter(EcnExecutionChecklistItem.ecn_id == ecn_id)
            .order_by(
                EcnExecutionChecklistItem.phase_order.asc(),
                EcnExecutionChecklistItem.id.asc(),
            )
            .all()
        )
        summary = self._summary(items)
        return {
            "ecn_id": ecn_id,
            "summary": summary,
            "items": [self._serialize(i) for i in items],
        }

    def update_item(
        self,
        item_id: int,
        *,
        user_id: int,
        is_checked: Optional[bool] = None,
        status: Optional[str] = None,
        executor_id: Optional[int] = None,
        executor_name: Optional[str] = None,
        completed_at: Optional[datetime] = None,
        evidence_note: Optional[str] = None,
        evidence_refs: Optional[List[Any]] = None,
        remark: Optional[str] = None,
    ) -> Dict[str, Any]:
        item = (
            self.db.query(EcnExecutionChecklistItem)
            .filter(EcnExecutionChecklistItem.id == item_id)
            .first()
        )
        if not item:
            raise ValueError(f"核销项 {item_id} 不存在")

        if status is not None:
            if status not in (ITEM_PENDING, ITEM_DONE, ITEM_SKIPPED):
                raise ValueError(f"无效状态: {status}")
            item.status = status
            item.is_checked = status in (ITEM_DONE, ITEM_SKIPPED)

        if is_checked is not None:
            item.is_checked = is_checked
            if is_checked and item.status == ITEM_PENDING:
                item.status = ITEM_DONE
            if not is_checked:
                item.status = ITEM_PENDING

        if executor_id is not None:
            item.executor_id = executor_id
        if executor_name is not None:
            item.executor_name = executor_name
        if completed_at is not None:
            item.completed_at = completed_at
        elif item.is_checked and not item.completed_at:
            item.completed_at = datetime.now()
        if evidence_note is not None:
            item.evidence_note = evidence_note
        if evidence_refs is not None:
            item.evidence_refs = evidence_refs
        if remark is not None:
            item.remark = remark

        if item.is_checked:
            item.checked_by = user_id
            item.checked_at = datetime.now()

        self.db.commit()
        self.db.refresh(item)
        checklist = self.get_checklist(item.ecn_id)
        return {"item": self._serialize(item), "summary": checklist["summary"]}

    def assert_cleared_or_legacy(self, ecn_id: int, *, soft: bool = True) -> Dict[str, Any]:
        """验证/关闭前检查：无清单=兼容放行；有清单未完成=拦截或提示。"""
        checklist = self.get_checklist(ecn_id)
        summary = checklist["summary"]
        if summary["status"] == "NOT_INITIALIZED":
            return {**summary, "allowed": True}
        if summary["all_cleared"]:
            return {**summary, "allowed": True}
        if soft:
            return {**summary, "allowed": False, "soft_block": True}
        raise ValueError(summary["message"])
