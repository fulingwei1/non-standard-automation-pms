# -*- coding: utf-8 -*-
"""毛利瀑布穿透与终验复盘 API。"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.core import security
from app.models.project import Project
from app.models.user import User
from app.schemas.margin_waterfall import (
    PostMortemGenerateRequest,
    PostMortemUpdateRequest,
)
from app.services import margin_waterfall as mw


router = APIRouter(
    prefix="/margin-waterfall",
    tags=["毛利瀑布穿透与终验复盘"],
)


def _tenant(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(403, "请选择有效公司")
    return int(user.tenant_id)


def _project(db: Session, user: User, project_id: int) -> Project:
    tenant_id = _tenant(user)
    project = (
        db.query(Project)
        .filter(Project.id == project_id, Project.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(404, "项目不存在或不属于当前公司")
    return project


@router.get(
    "/projects/{project_id}",
    summary="单项目毛利瀑布穿透",
)
def get_project_waterfall(
    project_id: int = Path(..., gt=0),
    allocation_scheme: Optional[str] = Query(
        None, description="STANDARD_SCIENTIFIC / SIMPLE_REVENUE"
    ),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:margin_waterfall:read")
    ),
) -> Any:
    _project(db, current_user, project_id)
    result = mw.build_margin_waterfall(
        db,
        project_id,
        tenant_id=current_user.tenant_id,
        allocation_scheme=allocation_scheme,
    )
    if result.get("error"):
        raise HTTPException(404, result["error"])
    return result


@router.get(
    "/redlight",
    summary="全局毛利红灯榜单",
)
def get_redlight_board(
    allocation_scheme: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    only_erosion: bool = Query(True, description="仅返回滑坡/亏损项目"),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("finance:margin_waterfall:read")
    ),
) -> Any:
    tenant_id = _tenant(current_user)
    board = mw.build_redlight_board(
        db,
        tenant_id=tenant_id,
        allocation_scheme=allocation_scheme,
        limit=limit,
        only_erosion=only_erosion,
    )
    items = board.get("items") or []
    # 内存列表分页：统一用 offset/limit 切片（禁止手写 page 换算）
    board["items"] = items[
        pagination.offset : pagination.offset + pagination.limit
    ]
    board["total"] = len(items)
    board["page"] = pagination.page
    board["page_size"] = pagination.page_size
    return board


@router.post(
    "/post-mortems/generate",
    summary="一键生成复盘草稿",
)
def generate_post_mortem(
    body: PostMortemGenerateRequest,
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:write")
    ),
) -> Any:
    _project(db, current_user, body.project_id)
    result = mw.generate_draft(
        db,
        project_id=body.project_id,
        tenant_id=int(current_user.tenant_id),
        user_id=current_user.id,
        allocation_scheme=body.allocation_scheme,
        lessons_learned=body.lessons_learned,
        improvement_actions=body.improvement_actions,
    )
    if result.get("error"):
        raise HTTPException(400, result["error"])
    db.commit()
    return result


@router.get(
    "/post-mortems",
    summary="复盘报告列表",
)
def list_post_mortems(
    project_id: Optional[int] = Query(None, gt=0),
    status: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:read")
    ),
) -> Any:
    tenant_id = _tenant(current_user)
    return mw.list_post_mortems(
        db,
        tenant_id=tenant_id,
        project_id=project_id,
        status=status,
        offset=pagination.offset,
        limit=pagination.limit,
    )


@router.get(
    "/post-mortems/{post_mortem_id}",
    summary="复盘报告详情",
)
def get_post_mortem(
    post_mortem_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:read")
    ),
) -> Any:
    result = mw.get_post_mortem(
        db,
        post_mortem_id=post_mortem_id,
        tenant_id=_tenant(current_user),
    )
    if result.get("error"):
        raise HTTPException(404, result["error"])
    return result


@router.patch(
    "/post-mortems/{post_mortem_id}",
    summary="编辑复盘报告",
)
def update_post_mortem(
    body: PostMortemUpdateRequest,
    post_mortem_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:write")
    ),
) -> Any:
    result = mw.update_post_mortem(
        db,
        post_mortem_id=post_mortem_id,
        tenant_id=_tenant(current_user),
        user_id=current_user.id,
        lessons_learned=body.lessons_learned,
        improvement_actions=body.improvement_actions,
        feed_back_to_presale=body.feed_back_to_presale,
        remark=body.remark,
        status=body.status,
    )
    if result.get("error"):
        raise HTTPException(400, result["error"])
    db.commit()
    return result


@router.post(
    "/post-mortems/{post_mortem_id}/approve",
    summary="评审定稿复盘报告",
)
def approve_post_mortem(
    post_mortem_id: int = Path(..., gt=0),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:approve")
    ),
) -> Any:
    result = mw.approve_post_mortem(
        db,
        post_mortem_id=post_mortem_id,
        tenant_id=_tenant(current_user),
        user_id=current_user.id,
    )
    if result.get("error"):
        raise HTTPException(400, result["error"])
    db.commit()
    return result


@router.get(
    "/post-mortems/{post_mortem_id}/export",
    summary="导出复盘报告 JSON/CSV/Markdown",
)
def export_post_mortem(
    post_mortem_id: int = Path(..., gt=0),
    fmt: str = Query("json", description="json / csv / markdown"),
    db: Session = Depends(deps.get_db),
    current_user: User = Depends(
        security.require_permission("project:post_mortem:read")
    ),
) -> Any:
    result = mw.export_post_mortem(
        db,
        post_mortem_id=post_mortem_id,
        tenant_id=_tenant(current_user),
        fmt=fmt,
    )
    if result.get("error"):
        raise HTTPException(400, result["error"])
    content = result["content"]
    export_fmt = result["format"]
    if export_fmt == "csv":
        return Response(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="post_mortem_{post_mortem_id}.csv"'
                )
            },
        )
    if export_fmt == "markdown":
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Content-Disposition": (
                    f'attachment; filename="post_mortem_{post_mortem_id}.md"'
                )
            },
        )
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="post_mortem_{post_mortem_id}.json"'
            )
        },
    )
