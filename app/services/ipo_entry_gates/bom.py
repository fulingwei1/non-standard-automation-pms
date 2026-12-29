# -*- coding: utf-8 -*-
"""BOM 主入口内控门禁：设计评审通过、基线冻结、冻结后禁止直接覆盖。"""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.bom_baseline import BomBaseline
from app.models.design_review_gate import DesignReviewGate
from app.models.material import BomHeader
from app.models.user import User
from app.schemas.bom_baseline import BomBaselineValidateRequest
from app.services.bom_baseline.service import BomBaselineService
from app.services.design_review_gate.service import DesignReviewGateService


def _assert_module_reuse_gate_for_bom(
    db: Session, tenant_id: Optional[int], bom: BomHeader
) -> None:
    """标准模块复用门禁（Phase 2）；缺表或旧环境不阻断发布。"""
    if tenant_id is None or not bom.project_id:
        return
    try:
        from app.services.standard_module.reuse_gate_service import ReuseGateService

        ReuseGateService(db, int(tenant_id)).assert_release_allowed(
            bom.project_id, bom_id=bom.id
        )
    except ImportError:
        return
    except Exception as exc:
        from sqlalchemy.exc import OperationalError, ProgrammingError

        if isinstance(exc, (OperationalError, ProgrammingError)):
            return
        raise


def is_design_review_enforcement_active(
    db: Session, tenant_id: Optional[int], project_id: Optional[int] = None
) -> bool:
    """项目或租户已启用设计评审门禁时开启。"""
    if tenant_id is None:
        return False
    q = db.query(DesignReviewGate.id).filter(DesignReviewGate.tenant_id == tenant_id)
    if project_id:
        q = q.filter(DesignReviewGate.project_id == project_id)
    return q.limit(1).first() is not None


def has_active_baseline_for_bom(
    db: Session,
    *,
    tenant_id: Optional[int],
    bom: BomHeader,
) -> Optional[BomBaseline]:
    """查找与 BOM 同范围的 ACTIVE 基线。"""
    if tenant_id is None:
        return None
    q = db.query(BomBaseline).filter(
        BomBaseline.tenant_id == tenant_id,
        BomBaseline.status == "ACTIVE",
        BomBaseline.project_id == bom.project_id,
    )
    # 优先精确匹配 bom_id
    exact = q.filter(BomBaseline.bom_id == bom.id).first()
    if exact:
        return exact
    if bom.machine_id is None:
        q = q.filter(BomBaseline.machine_id.is_(None))
    else:
        q = q.filter(BomBaseline.machine_id == bom.machine_id)
    return q.order_by(BomBaseline.id.desc()).first()


def assert_bom_release_allowed(
    db: Session,
    *,
    tenant_id: Optional[int],
    actor: User,
    bom: BomHeader,
    design_review_id: Optional[int] = None,
    skip_if_inactive: bool = True,
) -> Dict[str, Any]:
    """BOM 发布门禁：设计评审须通过，且应存在或可引用 ACTIVE 基线。

    租户/项目未启用设计评审模块时兼容放行。
    """
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过设计评审门禁"}

    active = is_design_review_enforcement_active(db, tenant_id, bom.project_id)
    if skip_if_inactive and not active:
        # 若已有 ACTIVE 基线仍校验引用有效性
        baseline = has_active_baseline_for_bom(db, tenant_id=tenant_id, bom=bom)
        if baseline is None:
            # 设计评审未启用时仍执行模块复用门禁（默认关闭，兼容存量）
            _assert_module_reuse_gate_for_bom(db, tenant_id, bom)
            return {
                "allowed": True,
                "message": "租户未启用设计评审/BOM 基线门禁，兼容放行",
            }

    gate_svc = DesignReviewGateService(db, tenant_id, actor)
    review = None
    if design_review_id:
        try:
            review = gate_svc.get(design_review_id)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail={
                    "message": "设计评审门禁单不存在或无权访问",
                    "error_code": "DESIGN_REVIEW_NOT_FOUND",
                },
            ) from exc
    else:
        # 自动查找本项目/设备下已通过的评审
        q = db.query(DesignReviewGate).filter(
            DesignReviewGate.tenant_id == tenant_id,
            DesignReviewGate.project_id == bom.project_id,
            DesignReviewGate.status.in_(("PASSED", "CONDITIONAL")),
        )
        if bom.machine_id:
            q = q.filter(
                (DesignReviewGate.machine_id == bom.machine_id)
                | (DesignReviewGate.machine_id.is_(None))
            )
        if bom.id:
            q = q.filter(
                (DesignReviewGate.bom_id == bom.id)
                | (DesignReviewGate.bom_id.is_(None))
            )
        review = q.order_by(DesignReviewGate.id.desc()).first()

    if review is None:
        raise HTTPException(
            status_code=400,
            detail={
                "message": (
                    "BOM 发布前须完成机/电/软设计评审并通过；"
                    "请先在设计评审门禁中完成会签，或提供 design_review_id"
                ),
                "error_code": "DESIGN_REVIEW_REQUIRED",
            },
        )

    if not gate_svc.can_freeze(review):
        status_info = gate_svc.gate_status(review.id)
        raise HTTPException(
            status_code=400,
            detail={
                "message": status_info.get("message")
                or "设计评审未全部通过，禁止发布 BOM",
                "error_code": "DESIGN_REVIEW_INCOMPLETE",
                "gate_status": status_info,
            },
        )

    # 基线引用校验：若已有 ACTIVE 基线则必须有效；无基线时允许发布（冻结可在专用入口完成）
    bl_svc = BomBaselineService(db, tenant_id, actor)
    existing = has_active_baseline_for_bom(db, tenant_id=tenant_id, bom=bom)
    if existing and existing.bom_id == bom.id:
        result = bl_svc.validate(
            BomBaselineValidateRequest(
                baseline_id=existing.id, bom_id=bom.id, require_active=True
            )
        )
        if not result.get("valid"):
            raise HTTPException(
                status_code=400,
                detail={
                    "message": result.get("message") or "BOM 基线校验未通过",
                    "error_code": result.get("error_code") or "BASELINE_INVALID",
                },
            )
        _assert_module_reuse_gate_for_bom(db, tenant_id, bom)
        return {
            "allowed": True,
            "design_review_id": review.id,
            "baseline_id": existing.id,
            "message": "设计评审已通过，基线有效",
        }

    _assert_module_reuse_gate_for_bom(db, tenant_id, bom)
    return {
        "allowed": True,
        "design_review_id": review.id,
        "baseline_id": existing.id if existing else None,
        "message": "设计评审已通过，允许发布 BOM",
    }


def assert_bom_mutation_allowed(
    db: Session,
    *,
    tenant_id: Optional[int],
    bom: BomHeader,
    ecn_id: Optional[int] = None,
    force_ecn: bool = False,
) -> Dict[str, Any]:
    """已冻结基线对应的 BOM 禁止直接改明细；必须走 ECN。"""
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过基线冻结校验"}

    # 精确：本 bom_id 已冻结
    frozen = (
        db.query(BomBaseline)
        .filter(
            BomBaseline.tenant_id == tenant_id,
            BomBaseline.bom_id == bom.id,
            BomBaseline.status == "ACTIVE",
        )
        .first()
    )
    if frozen is None and not force_ecn:
        return {"allowed": True, "message": "当前 BOM 无 ACTIVE 基线，允许修改"}

    if ecn_id:
        return {
            "allowed": True,
            "ecn_id": ecn_id,
            "baseline_id": frozen.id if frozen else None,
            "message": "已提供 ECN，允许变更",
        }

    raise HTTPException(
        status_code=403,
        detail={
            "message": (
                "该 BOM 已冻结基线，禁止直接修改明细；"
                "请通过 ECN 工程变更流程提交变更后再发布新版本"
            ),
            "error_code": "BASELINE_FROZEN_REQUIRE_ECN",
            "baseline_id": frozen.id if frozen else None,
            "baseline_version": frozen.version if frozen else None,
        },
    )


def assert_bom_reference_baseline(
    db: Session,
    *,
    tenant_id: Optional[int],
    actor: User,
    bom_id: Optional[int] = None,
    project_id: Optional[int] = None,
    machine_id: Optional[int] = None,
    skip_if_inactive: bool = True,
) -> Dict[str, Any]:
    """采购/生产引用 BOM 时校验正式基线。"""
    if tenant_id is None:
        return {"allowed": True, "message": "无租户上下文，跳过基线引用校验"}

    has_any = (
        db.query(BomBaseline.id)
        .filter(BomBaseline.tenant_id == tenant_id)
        .limit(1)
        .first()
        is not None
    )
    if skip_if_inactive and not has_any:
        return {"allowed": True, "message": "租户未启用 BOM 基线，兼容放行"}

    bl_svc = BomBaselineService(db, tenant_id, actor)
    result = bl_svc.validate(
        BomBaselineValidateRequest(
            bom_id=bom_id,
            project_id=project_id,
            machine_id=machine_id,
            require_active=True,
        )
    )
    if not result.get("valid"):
        raise HTTPException(
            status_code=400,
            detail={
                "message": result.get("message")
                or "未找到可用的 BOM 发布基线，禁止引用草稿或已作废基线",
                "error_code": result.get("error_code") or "BASELINE_INVALID",
            },
        )
    return result
