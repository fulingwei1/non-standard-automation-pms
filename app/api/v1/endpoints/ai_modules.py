# -*- coding: utf-8 -*-
"""标准模块库 2.0 API（兼容旧 list/extract/advice，扩展候选/版本/成本/风险）。"""

from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import get_pagination_query
from app.core import security
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.standard_module import (
    AdoptCandidateRequest,
    CostAllocationRequest,
    CreateVersionRequest,
    ExtractRequest,
    ModuleLinkRequest,
    TransitionVersionRequest,
    VerifyLessonRequest,
)
from app.services.permission_service import PermissionService
from app.services.standard_module import (
    CandidateService,
    ModuleCostService,
    ModuleExtractService,
    ModuleIssueLinkService,
    ModuleRiskService,
    ModuleVersionService,
    StandardModuleService,
    require_tenant_id,
)

router = APIRouter(prefix="/ai-modules", tags=["AI标准模块库"])


def _modules(db: Session, user: User) -> StandardModuleService:
    return StandardModuleService(db, require_tenant_id(user))


@router.post("/extract", response_model=ResponseModel, summary="AI从历史BOM挖出标准模块（Top20候选池）")
def extract_modules(
    body: Optional[ExtractRequest] = Body(default=None),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    """默认筛选近 3–5 年终验/出货靠前 Top20 项目已发布 BOM，结果进候选池，不覆盖已发布版本。"""
    req = body or ExtractRequest()
    result = ModuleExtractService(db, require_tenant_id(current_user)).extract(
        actor_id=current_user.id,
        project_ids=req.project_ids,
        top_n=req.top_n,
        years=req.years,
    )
    return ResponseModel(code=200, message=result.get("message") or "ok", data=result)


@router.get("/standardization-advice", response_model=ResponseModel, summary="M7 复用率量化+标准化沉淀建议")
def standardization_advice(
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    from app.services import ai_job_service
    from app.services.ai_client_service import AIClientService

    data = _modules(db, current_user).list_modules(limit=30)
    rows = data["modules"]
    if not rows:
        return ResponseModel(code=200, message="模块库为空，请先AI挖模块", data={"advice": []})
    total = sum(r.get("source_count") or 1 for r in rows) or 1
    stats = [
        {
            "module": r["module_name"],
            "category": r.get("category"),
            "ref_cost": float(r.get("ref_cost") or 0),
            "occurrences": r.get("source_count") or 1,
            "reuse_share": round(((r.get("source_count") or 1) / total) * 100, 1),
        }
        for r in rows
    ]
    brief = "；".join(
        f"{s['module']}(出现{s['occurrences']}次,占{s['reuse_share']}%)" for s in stats[:12]
    )
    prompt = (
        "你是非标自动化标准化专家。根据各模块的复用频次，建议优先标准化/产品化哪些模块，严格只输出 JSON：\n"
        '{"priority":[{"module":"模块","action":"标准化|参数化|产品化","benefit":"预期收益"}],'
        '"reuse_summary":"整体复用/标准化程度评估","next_step":"下一步标准化建议"}\n\n'
        f"模块复用数据：{brief}\n\n只返回合法 JSON。"
    )
    advice: dict = {}
    try:
        advice = (
            ai_job_service._extract_json(
                AIClientService()
                .generate_solution(
                    prompt=prompt, model="qwen3-coder-plus", temperature=0.3, max_tokens=1500
                )
                .get("content")
                or ""
            )
            or {}
        )
    except Exception:  # noqa: BLE001
        advice = {}
    return ResponseModel(code=200, message="标准化建议生成完成", data={"stats": stats, **advice})


@router.get("/candidates", response_model=ResponseModel, summary="候选池列表")
def list_candidates(
    status: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = CandidateService(db, require_tenant_id(current_user)).list_candidates(
        status=status, pagination=pagination
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.post(
    "/candidates/{candidate_id}/adopt",
    response_model=ResponseModel,
    summary="采纳候选（合并或转模块草稿）",
)
def adopt_candidate(
    candidate_id: int = Path(...),
    body: AdoptCandidateRequest = Body(default=AdoptCandidateRequest()),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    result = CandidateService(db, require_tenant_id(current_user)).adopt(
        candidate_id,
        actor_id=current_user.id,
        merge_module_id=body.merge_module_id,
        module_code=body.module_code,
        version=body.version,
    )
    return ResponseModel(code=200, message="候选已采纳为草稿", data=result)


@router.post("/versions/{vid}/submit", response_model=ResponseModel, summary="提交版本审核")
def submit_version(
    vid: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = ModuleVersionService(db, require_tenant_id(current_user)).submit(vid, current_user.id)
    return ResponseModel(
        code=200, message="已提交审核", data={"id": row.id, "status": row.status}
    )


@router.post("/versions/{vid}/transition", response_model=ResponseModel, summary="版本状态流转")
def transition_version(
    vid: int,
    body: TransitionVersionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:review")),
) -> Any:
    target = (body.target_status or "").upper().strip()
    if target == "RECOMMENDED":
        if not PermissionService.check_permission(
            db, current_user.id, "standard_module:publish", current_user
        ):
            raise HTTPException(
                status_code=403, detail="发布版本需要 standard_module:publish 权限"
            )
    row = ModuleVersionService(db, require_tenant_id(current_user)).transition(
        vid,
        target_status=target,
        actor_id=current_user.id,
        replacement_module_id=body.replacement_module_id,
    )
    return ResponseModel(
        code=200, message="状态已更新", data={"id": row.id, "status": row.status}
    )


@router.get("/versions/{vid}/cost", response_model=ResponseModel, summary="版本参考价联动")
def version_cost(
    vid: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    can_cost = PermissionService.check_permission(
        db, current_user.id, "cost:read", current_user
    ) or PermissionService.check_permission(
        db, current_user.id, "purchase:read", current_user
    )
    snapshot = ModuleCostService(db, require_tenant_id(current_user)).get_version_cost(vid)
    if not can_cost:
        snapshot = {
            "version_id": snapshot["version_id"],
            "price_status": snapshot["price_status"],
            "pending_quote_lines": snapshot["pending_quote_lines"],
            "priced_lines": snapshot["priced_lines"],
            "note": "无 cost:read/purchase:read 权限，已隐藏价格明细",
        }
    return ResponseModel(code=200, message="ok", data=snapshot)


@router.get("/versions/{vid}/risks", response_model=ResponseModel, summary="版本风险提示")
def version_risks(
    vid: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = ModuleRiskService(db, require_tenant_id(current_user)).get_version_risks(vid)
    return ResponseModel(code=200, message="ok", data=data)


@router.post("/links", response_model=ResponseModel, summary="创建模块问题关联")
def create_issue_link(
    source_type: str = Query(..., description="ECN 或 FIELD_ISSUE"),
    source_id: int = Query(...),
    body: ModuleLinkRequest = Body(...),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    link = ModuleIssueLinkService(db, require_tenant_id(current_user)).link_source(
        source_type=source_type,
        source_id=source_id,
        module_id=body.module_id,
        module_version_id=body.module_version_id,
        module_usage_id=body.module_usage_id,
        cause_code=body.cause_code,
        severity=body.severity,
        symptom=body.symptom,
        prevention=body.prevention,
        conditions_json=body.conditions_json,
        mark_non_module=body.mark_non_module,
        actor_id=current_user.id,
    )
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "id": link.id,
            "status": link.status,
            "module_version_id": link.module_version_id,
        },
    )


@router.post(
    "/links/{link_id}/allocations",
    response_model=ResponseModel,
    summary="问题关联费用分摊",
)
def allocate_cost(
    link_id: int,
    body: CostAllocationRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("cost:read")),
) -> Any:
    row = ModuleIssueLinkService(db, require_tenant_id(current_user)).allocate_cost(
        issue_link_id=link_id,
        cost_source_type=body.cost_source_type,
        cost_source_id=body.cost_source_id,
        canonical_cost_key=body.canonical_cost_key,
        ratio=body.ratio,
        amount=body.amount,
        post_acceptance=body.post_acceptance,
    )
    return ResponseModel(
        code=200,
        message="ok",
        data={"id": row.id, "ratio": float(row.ratio), "amount": float(row.amount)},
    )


@router.get("", response_model=ResponseModel, summary="标准模块库列表")
def list_modules(
    keyword: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    pagination=Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    data = _modules(db, current_user).list_modules(
        keyword=keyword,
        category=category,
        offset=pagination.offset,
        limit=pagination.limit,
    )
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/{module_id}", response_model=ResponseModel, summary="标准模块详情")
def get_module(
    module_id: int = Path(..., description="模块ID"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    try:
        data = _modules(db, current_user).get_module(module_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ResponseModel(code=200, message="ok", data=data)


@router.post("/{module_id}/versions", response_model=ResponseModel, summary="创建模块版本草稿")
def create_version(
    module_id: int,
    body: CreateVersionRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:write")),
) -> Any:
    row = ModuleVersionService(db, require_tenant_id(current_user)).create_version(
        module_id,
        version=body.version,
        actor_id=current_user.id,
        payload=body.model_dump(exclude={"version"}),
    )
    return ResponseModel(
        code=200,
        message="版本草稿已创建",
        data={"id": row.id, "version": row.version, "status": row.status},
    )


@router.get("/{module_id}/versions", response_model=ResponseModel, summary="模块版本列表")
def list_versions(
    module_id: int,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:read")),
) -> Any:
    rows = ModuleVersionService(db, require_tenant_id(current_user)).list_versions(module_id)
    items = [
        {
            "id": r.id,
            "version": r.version,
            "status": r.status,
            "submitted_by": r.submitted_by,
            "approved_by": r.approved_by,
            "change_note": r.change_note,
        }
        for r in rows
    ]
    return ResponseModel(code=200, message="ok", data={"items": items})


@router.post(
    "/{module_id}/lessons/{link_id}/verify",
    response_model=ResponseModel,
    summary="审核模块失败经验并同步踩坑库",
)
def verify_lesson(
    module_id: int,
    link_id: int,
    body: VerifyLessonRequest = Body(default=VerifyLessonRequest()),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(security.require_permission("standard_module:review")),
) -> Any:
    data = ModuleIssueLinkService(db, require_tenant_id(current_user)).verify_lesson(
        module_id=module_id,
        link_id=link_id,
        actor_id=current_user.id,
        sync_pitfall=body.sync_pitfall,
    )
    return ResponseModel(code=200, message="经验已审核", data=data)
