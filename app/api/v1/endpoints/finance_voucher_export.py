# -*- coding: utf-8 -*-
"""标准财务凭证导出 API：科目映射、预览、借贷校验、金蝶/用友/通用下载。"""

from decimal import Decimal
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api import deps
from app.common.pagination import PaginationParams, get_pagination_query
from app.common.query_filters import apply_pagination
from app.core import security
from app.models.finance_voucher_export import FinanceVoucherExportBatch
from app.models.user import User
from app.schemas.common import ResponseModel
from app.schemas.finance_voucher_export import (
    AccountMappingUpdate,
    FinanceVoucherExportSettingsUpdate,
)
from app.services.finance_voucher_export.account_mapping import (
    FinanceAccountMappingService,
)
from app.services.finance_voucher_export.constants import FIELD_DESCRIPTIONS
from app.services.finance_voucher_export.exporters import FinanceVoucherExporter
from app.services.finance_voucher_export.generator import (
    FinanceVoucherGenerator,
    VoucherBalanceError,
)

router = APIRouter(
    prefix="/finance/voucher-export", tags=["finance-voucher-export"]
)


def _tenant_id(user: User) -> int:
    if not user.tenant_id:
        raise HTTPException(400, "当前用户缺少 tenant_id")
    return int(user.tenant_id)


def _dec(v: Any) -> str:
    return f"{Decimal(str(v or 0)):.2f}"


@router.get("/settings", response_model=ResponseModel, summary="导出模块启停配置")
def get_settings(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:config")),
) -> Any:
    row = FinanceAccountMappingService(db).get_settings(_tenant_id(user))
    return ResponseModel(
        code=200,
        message="ok",
        data={
            "enabled": bool(row.enabled),
            "default_format": row.default_format,
            "tenant_id": row.tenant_id,
        },
    )


@router.put("/settings", response_model=ResponseModel, summary="更新导出启停")
def update_settings(
    body: FinanceVoucherExportSettingsUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:config")),
) -> Any:
    row = FinanceAccountMappingService(db).update_settings(
        _tenant_id(user),
        enabled=body.enabled,
        default_format=body.default_format,
        operator_id=user.id,
    )
    return ResponseModel(
        code=200,
        message="已保存",
        data={
            "enabled": bool(row.enabled),
            "default_format": row.default_format,
            "tenant_id": row.tenant_id,
        },
    )


@router.get("/account-mappings", response_model=ResponseModel, summary="科目映射列表")
def list_account_mappings(
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:read")),
) -> Any:
    svc = FinanceAccountMappingService(db)
    rows = svc.list_mappings(_tenant_id(user))
    return ResponseModel(
        code=200,
        message="ok",
        data={"items": [svc.serialize(r) for r in rows]},
    )


@router.put("/account-mappings", response_model=ResponseModel, summary="更新科目映射")
def upsert_account_mapping(
    body: AccountMappingUpdate,
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:config")),
) -> Any:
    svc = FinanceAccountMappingService(db)
    try:
        row = svc.upsert(
            _tenant_id(user),
            body.mapping_key,
            body.account_code,
            body.account_name,
            account_side=body.account_side or "both",
            category=body.category or "project",
            is_post_acceptance=bool(body.is_post_acceptance),
            description=body.description,
            operator_id=user.id,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return ResponseModel(code=200, message="已保存", data=svc.serialize(row))


@router.get("/field-descriptions", response_model=ResponseModel, summary="导出字段说明")
def field_descriptions(
    user: User = Depends(security.require_permission("finance_voucher:read")),
) -> Any:
    return ResponseModel(code=200, message="ok", data={"items": FIELD_DESCRIPTIONS})


@router.get("/preview", response_model=ResponseModel, summary="凭证预览与借贷校验")
def preview_vouchers(
    period: str = Query(..., description="YYYY-MM"),
    project_id: Optional[int] = Query(None),
    allocation_scheme: Optional[str] = Query(None),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:read")),
) -> Any:
    preview = FinanceVoucherGenerator(db).generate_preview(
        _tenant_id(user),
        period,
        project_id=project_id,
        allocation_scheme=allocation_scheme,
    )
    # Decimal -> str for JSON
    data = {
        **preview,
        "total_debit": _dec(preview["total_debit"]),
        "total_credit": _dec(preview["total_credit"]),
        "vouchers": [
            {
                **v,
                "total_debit": _dec(v["total_debit"]),
                "total_credit": _dec(v["total_credit"]),
                "lines": [
                    {
                        **ln,
                        "debit": _dec(ln["debit"]),
                        "credit": _dec(ln["credit"]),
                    }
                    for ln in v["lines"]
                ],
            }
            for v in preview["vouchers"]
        ],
        "post_acceptance_guard": {
            **preview["post_acceptance_guard"],
            "after_sales_amount": _dec(
                preview["post_acceptance_guard"]["after_sales_amount"]
            ),
            "cogs_amount": _dec(preview["post_acceptance_guard"]["cogs_amount"]),
        },
    }
    return ResponseModel(code=200, message="ok", data=data)


@router.get("/export", summary="导出金蝶/用友/通用 Excel 或 CSV")
def export_vouchers(
    period: str = Query(..., description="YYYY-MM"),
    export_format: str = Query("generic", alias="format"),
    project_id: Optional[int] = Query(None),
    allocation_scheme: Optional[str] = Query(None),
    as_csv: bool = Query(False),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:export")),
) -> Response:
    exporter = FinanceVoucherExporter(db)
    try:
        content, file_name, media, _batch = exporter.export(
            _tenant_id(user),
            period,
            export_format,
            project_id=project_id,
            allocation_scheme=allocation_scheme,
            as_csv=as_csv,
            operator_id=user.id,
        )
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except VoucherBalanceError as exc:
        raise HTTPException(
            409,
            {
                "message": str(exc),
                "imbalances": exc.imbalances,
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    return Response(
        content=content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "X-Export-Batch": _batch.batch_no,
        },
    )


@router.get("/batches", response_model=ResponseModel, summary="导出批次审计")
def list_batches(
    period: Optional[str] = Query(None),
    pagination: PaginationParams = Depends(get_pagination_query),
    db: Session = Depends(deps.get_db),
    user: User = Depends(security.require_permission("finance_voucher:read")),
) -> Any:
    q = db.query(FinanceVoucherExportBatch).filter(
        FinanceVoucherExportBatch.tenant_id == _tenant_id(user)
    )
    if period:
        q = q.filter(FinanceVoucherExportBatch.period == period)
    q = q.order_by(FinanceVoucherExportBatch.id.desc())
    total = q.count()
    rows = apply_pagination(q, pagination.offset, pagination.limit).all()
    items = [
        {
            "id": r.id,
            "batch_no": r.batch_no,
            "period": r.period,
            "project_id": r.project_id,
            "allocation_scheme": r.allocation_scheme,
            "export_format": r.export_format,
            "file_name": r.file_name,
            "voucher_count": r.voucher_count,
            "line_count": r.line_count,
            "total_debit": _dec(r.total_debit),
            "total_credit": _dec(r.total_credit),
            "is_balanced": r.is_balanced,
            "status": r.status,
            "error_detail": r.error_detail,
            "exported_at": r.exported_at,
            "created_at": r.created_at,
        }
        for r in rows
    ]
    return ResponseModel(
        code=200, message="ok", data={"items": items, "total": total}
    )
