import logging

"""
AI报价单自动生成API路由
Team 5: AI Quotation Generator API
"""

from typing import List

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_permission
from app.modules.presale.services.costed_quote import MODEL, verified_calculation
from app.modules.presale.services.project_library import allowed, require_ticket, require_modules
from app.dependencies import get_db
from app.models.user import User
from app.schemas.presale_ai_quotation import (
    QuotationApprovalRequest,
    QuotationApprovalResponse,
    QuotationEmailRequest,
    QuotationGenerateRequest,
    QuotationHistoryResponse,
    QuotationPromotionRequest,
    QuotationPromotionResponse,
    QuotationResponse,
    QuotationUpdateRequest,
    ThreeTierQuotationRequest,
    ThreeTierQuotationResponse,
)
from app.modules.presale.services.presale_ai_quotation_service import (
    AIQuotationGeneratorService,
)
from app.modules.presale.services.quotation_pdf_service import QuotationPDFService

router = APIRouter(prefix="/presale/ai", tags=["AI报价单生成"])


def _own_draft(db, current_user, quotation_id, *, read_only=False):
    draft = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id).get_quotation_response(quotation_id)

    def field(key):
        return draft.get(key) if isinstance(draft, dict) else getattr(draft, key)

    # 兼容本人创建、租户列尚未启用的老格式记录，仅允许原管理员查看。
    if (
        read_only
        and isinstance(draft, dict)
        and current_user.is_superuser
        and field("tenant_id") is None
        and field("created_by") == current_user.id
        and field("ai_model") != MODEL
    ):
        return draft
    if (
        not draft
        or field("tenant_id") != current_user.tenant_id
        or (field("created_by") != current_user.id and not current_user.is_superuser)
    ):
        raise HTTPException(404, "报价不存在或不可访问")
    if field("ai_model") == MODEL:
        if not allowed(db, current_user, "cost:read"):
            raise HTTPException(403, "无成本查看权限")
        require_ticket(db, current_user, field("presale_ticket_id"))
    return draft


@router.post(
    "/generate-quotation", response_model=QuotationResponse, summary="生成报价单"
)
async def generate_quotation(
    request: QuotationGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    生成AI报价单

    - **presale_ticket_id**: 售前工单ID
    - **customer_id**: 客户ID（可选）
    - **quotation_type**: 报价单类型（basic/standard/premium）
    - **items**: 报价项清单
    - **tax_rate**: 税率（默认0.13）
    - **discount_rate**: 折扣率（默认0）
    - **validity_days**: 有效期天数（默认30）
    - **payment_terms**: 付款条款（可选，不提供则AI生成）
    """
    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quotation = service.generate_quotation(request, current_user.id)
        return quotation
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成报价单失败: {str(e)}",
        )


@router.post(
    "/generate-three-tier-quotations",
    response_model=ThreeTierQuotationResponse,
    summary="生成三档报价方案",
)
async def generate_three_tier_quotations(
    request: ThreeTierQuotationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    生成三档报价方案（基础版、标准版、高级版）

    - **presale_ticket_id**: 售前工单ID
    - **customer_id**: 客户ID（可选）
    - **base_requirements**: 基础需求描述
    - **budget_range**: 预算范围（可选）
    - **priority_features**: 优先功能列表（可选）

    返回三档方案及智能推荐
    """
    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        basic, standard, premium = service.generate_three_tier_quotations(
            request, current_user.id
        )

        # 生成对比和推荐
        comparison = {
            "price_range": {
                "basic": float(basic.total),
                "standard": float(standard.total),
                "premium": float(premium.total),
            },
            "features_count": {
                "basic": len(basic.items),
                "standard": len(standard.items),
                "premium": len(premium.items),
            },
            "discount": {
                "basic": float(basic.discount),
                "standard": float(standard.discount),
                "premium": float(premium.discount),
            },
        }

        # 智能推荐逻辑
        recommendation = "standard"
        if request.budget_range:
            avg_budget = (
                request.budget_range.get("min", 0)
                + request.budget_range.get("max", 999999)
            ) / 2
            if avg_budget < float(standard.total):
                recommendation = "basic"
            elif avg_budget > float(standard.total) * 1.5:
                recommendation = "premium"

        return {
            "basic": basic,
            "standard": standard,
            "premium": premium,
            "recommendation": recommendation,
            "comparison": comparison,
        }
    except ValueError as e:
        raise HTTPException(422, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"生成三档方案失败: {str(e)}",
        )


@router.get(
    "/quotation/{quotation_id}", response_model=QuotationResponse, summary="获取报价单"
)
async def get_quotation(
    quotation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取指定报价单详情
    """
    return _own_draft(db, current_user, quotation_id, read_only=True)


@router.put(
    "/quotation/{quotation_id}", response_model=QuotationResponse, summary="更新报价单"
)
async def update_quotation(
    quotation_id: int,
    request: QuotationUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    更新报价单

    - 支持更新报价项、税率、折扣、有效期、付款条款、状态等
    - 每次更新会自动创建新版本快照
    """
    _own_draft(db, current_user, quotation_id)

    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quotation = service.update_quotation(quotation_id, request, current_user.id)
        return quotation
    except ValueError as e:
        raise HTTPException(
            status_code=404 if "not found" in str(e) else 422, detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新报价单失败: {str(e)}",
        )


@router.post(
    "/quotation/{quotation_id}/promote-to-sales-quote",
    response_model=QuotationPromotionResponse,
    summary="采纳AI报价草稿为正式销售报价",
    dependencies=[
        Depends(require_permission("quote:create")),
        Depends(require_permission("cost:read")),
    ],
)
async def promote_quotation_to_sales_quote(
    quotation_id: int,
    request: QuotationPromotionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    将售前AI报价草稿复制到正式销售报价链路。
    """
    require_modules(db,current_user,"sales","project","cost-finance")
    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quote = service.promote_to_sales_quote(
            quotation_id=quotation_id,
            user_id=current_user.id,
            opportunity_id=request.opportunity_id,
        )
        return {
            "quotation_id": quotation_id,
            "quote_id": quote.id,
            "quote_code": quote.quote_code,
            "quote_version_id": quote.current_version_id,
            "status": quote.status,
        }
    except ValueError as e:
        detail = str(e)
        if "not found" in detail:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@router.post("/export-quotation-pdf/{quotation_id}", summary="导出报价单PDF")
async def export_quotation_pdf(
    quotation_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    导出报价单为PDF

    返回PDF文件URL
    """
    draft = _own_draft(db, current_user, quotation_id)

    if (
        isinstance(draft, dict)
        or draft.ai_model != MODEL
        or draft.status.value != "approved"
    ):
        raise HTTPException(409, "此报价缺少核价或审批，不能导出或发送")
    try:
        verified_calculation(db, current_user, draft)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    try:
        quotation_service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quotation = quotation_service.get_quotation(quotation_id)

        if not quotation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"报价单 {quotation_id} 不存在",
            )

        # 生成PDF
        pdf_service = QuotationPDFService()
        pdf_path = pdf_service.generate_pdf(quotation)

        # 更新报价单PDF URL
        quotation.pdf_url = pdf_path
        db.commit()

        return {
            "quotation_id": quotation_id,
            "pdf_url": pdf_path,
            "message": "PDF生成成功",
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"导出PDF失败: {str(e)}",
        )


@router.post("/send-quotation-email/{quotation_id}", summary="发送报价单邮件")
async def send_quotation_email(
    quotation_id: int,
    request: QuotationEmailRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    发送报价单邮件

    - **to_email**: 收件人邮箱
    - **cc_emails**: 抄送邮箱列表（可选）
    - **subject**: 邮件主题（可选）
    - **message**: 邮件正文（可选）
    - **include_pdf**: 是否包含PDF附件（默认true）
    """
    draft = _own_draft(db, current_user, quotation_id)

    if (
        isinstance(draft, dict)
        or draft.ai_model != MODEL
        or draft.status.value != "approved"
    ):
        raise HTTPException(409, "此报价缺少核价或审批，不能导出或发送")
    try:
        verified_calculation(db, current_user, draft)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    try:
        quotation_service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quotation = quotation_service.get_quotation(quotation_id)

        if not quotation:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"报价单 {quotation_id} 不存在",
            )

        # 如果需要PDF但还没有生成，先生成PDF
        if request.include_pdf and not quotation.pdf_url:
            pdf_service = QuotationPDFService()
            pdf_path = pdf_service.generate_pdf(quotation)
            quotation.pdf_url = pdf_path
            db.commit()

        # 异步发送邮件（这里暂时返回成功，实际应该调用邮件服务）
        background_tasks.add_task(
            _send_email_task,
            to_email=request.to_email,
            cc_emails=request.cc_emails or [],
            subject=request.subject or f"报价单 - {quotation.quotation_number}",
            message=request.message or "请查收附件中的报价单。",
            pdf_path=quotation.pdf_url if request.include_pdf else None,
        )

        # 更新报价单状态为已发送
        quotation.status = "sent"
        db.commit()

        return {
            "quotation_id": quotation_id,
            "to_email": request.to_email,
            "message": "邮件发送成功",
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"发送邮件失败: {str(e)}",
        )


@router.get(
    "/quotation-history/{ticket_id}",
    response_model=QuotationHistoryResponse,
    summary="获取报价单版本历史",
)
async def get_quotation_history(
    ticket_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取指定工单的所有报价单及版本历史
    """
    if not allowed(db, current_user, "cost:read"):
        raise HTTPException(403, "无成本查看权限")
    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        quotations = [
            q
            for q in service.get_quotation_history(ticket_id)
            if q.get("tenant_id") == current_user.tenant_id
            and (q.get("created_by") == current_user.id or current_user.is_superuser)
        ]

        if not quotations:
            return {
                "quotation_id": None,
                "current_version": 0,
                "versions": [],
                "total_versions": 0,
            }

        require_ticket(db, current_user, ticket_id)
        # 获取最新报价单的所有版本
        latest_quotation = quotations[0]
        latest_quotation_id = latest_quotation["id"]
        latest_version = latest_quotation["version"]
        versions = service.get_quotation_versions(latest_quotation_id)

        return {
            "quotation_id": latest_quotation_id,
            "current_version": latest_version,
            "versions": versions,
            "total_versions": len(versions),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取历史失败: {str(e)}",
        )


@router.post(
    "/approve-quotation/{quotation_id}",
    response_model=QuotationApprovalResponse,
    summary="审批报价单",
    dependencies=[
        Depends(require_permission("quote:approve")),
        Depends(require_permission("cost:read")),
    ],
)
async def approve_quotation(
    quotation_id: int,
    request: QuotationApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    审批报价单

    - **status**: 审批状态 (approved/rejected)
    - **comments**: 审批意见（可选）
    """
    require_modules(db,current_user,"sales","project","cost-finance")
    draft = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id).get_quotation(quotation_id)
    if not draft or draft.tenant_id != current_user.tenant_id:
        raise HTTPException(404, "报价不存在")
    require_ticket(db, current_user, draft.presale_ticket_id)
    if draft.created_by == current_user.id:
        raise HTTPException(403, "草稿编制人不能审核自己的报价")
    try:
        service = AIQuotationGeneratorService(db, tenant_id=current_user.tenant_id)
        approval = service.approve_quotation(
            quotation_id=quotation_id,
            approver_id=current_user.id,
            status=request.status,
            comments=request.comments,
        )
        return approval
    except ValueError as e:
        raise HTTPException(
            status_code=404 if "not found" in str(e) else 422, detail=str(e)
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"审批失败: {str(e)}",
        )


# ========== 辅助函数 ==========


async def _send_email_task(
    to_email: str,
    cc_emails: List[str],
    subject: str,
    message: str,
    pdf_path: str = None,
):
    """
    异步发送邮件任务
    TODO: 集成实际的邮件服务（如SendGrid, AWS SES等）
    """
    # 这里应该调用实际的邮件服务
    logging.getLogger(__name__).info("发送邮件到 %s", to_email)
    logging.getLogger(__name__).debug("主题: %s", subject)
    logging.getLogger(__name__).debug("内容: %s", message)
    if pdf_path:
        logging.getLogger(__name__).debug("附件: %s", pdf_path)
    # 实际实现：
    # email_service = EmailService()
    # await email_service.send_email(to_email, cc_emails, subject, message, pdf_path)
