# -*- coding: utf-8 -*-
"""
成本预测与优化AI端点
提供AI驱动的成本预测、超支预警和优化建议功能
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import (
    CostOptimizationSuggestion,
    CostPrediction,
    User,
)
from app.services.project_cost_prediction import ProjectCostPredictionService

router = APIRouter()


# ==================== Pydantic Schemas ====================


class PredictionResultSchema(BaseModel):
    """预测结果响应"""

    id: int
    project_id: int
    project_code: str
    prediction_date: date
    prediction_version: str

    # 当前状态
    current_bac: Decimal
    current_ac: Decimal
    current_ev: Decimal
    current_cpi: Optional[Decimal]
    current_percent_complete: Optional[Decimal]

    # 预测结果
    predicted_eac: Decimal
    predicted_eac_confidence: Optional[Decimal]
    eac_lower_bound: Optional[Decimal]
    eac_upper_bound: Optional[Decimal]
    eac_most_likely: Optional[Decimal]

    # 超支风险
    overrun_probability: Optional[Decimal]
    expected_overrun_amount: Optional[Decimal]
    overrun_percentage: Optional[Decimal]
    risk_level: Optional[str]
    risk_score: Optional[Decimal]

    # 趋势
    cost_trend: Optional[str]

    # 方法
    prediction_method: Optional[str]
    model_version: Optional[str]
    data_quality_score: Optional[Decimal]

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_nulls(cls, value):
        if isinstance(value, dict):
            data = dict(value)
        elif hasattr(value, "id"):
            data = {
                "id": getattr(value, "id", None),
                "project_id": getattr(value, "project_id", None),
                "project_code": getattr(value, "project_code", None),
                "prediction_date": getattr(value, "prediction_date", None),
                "prediction_version": getattr(value, "prediction_version", None),
                "current_bac": getattr(value, "current_bac", None),
                "current_ac": getattr(value, "current_ac", None),
                "current_ev": getattr(value, "current_ev", None),
                "current_cpi": getattr(value, "current_cpi", None),
                "current_percent_complete": getattr(value, "current_percent_complete", None),
                "predicted_eac": getattr(value, "predicted_eac", None),
                "predicted_eac_confidence": getattr(value, "predicted_eac_confidence", None),
                "eac_lower_bound": getattr(value, "eac_lower_bound", None),
                "eac_upper_bound": getattr(value, "eac_upper_bound", None),
                "eac_most_likely": getattr(value, "eac_most_likely", None),
                "overrun_probability": getattr(value, "overrun_probability", None),
                "expected_overrun_amount": getattr(value, "expected_overrun_amount", None),
                "overrun_percentage": getattr(value, "overrun_percentage", None),
                "risk_level": getattr(value, "risk_level", None),
                "risk_score": getattr(value, "risk_score", None),
                "cost_trend": getattr(value, "cost_trend", None),
                "prediction_method": getattr(value, "prediction_method", None),
                "model_version": getattr(value, "model_version", None),
                "data_quality_score": getattr(value, "data_quality_score", None),
            }
        else:
            return value

        data["project_code"] = data.get("project_code") or ""
        for field in ("current_bac", "current_ac", "current_ev"):
            if data.get(field) is None:
                data[field] = Decimal("0")
        return data


class PredictionDetailSchema(PredictionResultSchema):
    """预测详情（包含完整分析）"""

    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    # 完整分析数据
    # 注意：模型里 risk_factors / cpi_trend_data 是 JSON 数组（见
    # app/models/cost_prediction.py 的字段注释与示例），服务写入的也是 list。
    # 早先声明成 Optional[dict]，任何一条真实预测都会在响应序列化阶段抛
    # ResponseValidationError（接口 500）。这里放宽为 dict/list 兼容，
    # 兼容存量行可能出现的两种形状。
    risk_factors: Optional[Union[dict, List[Any]]]
    trend_analysis: Optional[str]
    cpi_trend_data: Optional[Union[dict, List[Any]]]
    ai_analysis_summary: Optional[str]
    ai_insights: Optional[dict]
    sensitivity_analysis: Optional[dict]

    # 元数据
    is_approved: bool
    approved_by: Optional[int]
    approved_at: Optional[date]
    created_by: Optional[int]
    created_at: Optional[date]
    notes: Optional[str]

    @model_validator(mode="before")
    @classmethod
    def normalize_detail_legacy_nulls(cls, value):
        data = super().normalize_legacy_nulls(value)
        if not isinstance(data, dict):
            return data
        if not isinstance(value, dict) and hasattr(value, "id"):
            data.update(
                {
                    "risk_factors": getattr(value, "risk_factors", None),
                    "trend_analysis": getattr(value, "trend_analysis", None),
                    "cpi_trend_data": getattr(value, "cpi_trend_data", None),
                    "ai_analysis_summary": getattr(value, "ai_analysis_summary", None),
                    "ai_insights": getattr(value, "ai_insights", None),
                    "sensitivity_analysis": getattr(value, "sensitivity_analysis", None),
                    "is_approved": getattr(value, "is_approved", None),
                    "approved_by": getattr(value, "approved_by", None),
                    "approved_at": getattr(value, "approved_at", None),
                    "created_by": getattr(value, "created_by", None),
                    "created_at": getattr(value, "created_at", None),
                    "notes": getattr(value, "notes", None),
                }
            )
        if data.get("is_approved") is None:
            data["is_approved"] = False
        if isinstance(data.get("created_at"), datetime):
            data["created_at"] = data["created_at"].date()
        if isinstance(data.get("approved_at"), datetime):
            data["approved_at"] = data["approved_at"].date()
        return data


class CreatePredictionRequest(BaseModel):
    """创建预测请求"""

    project_id: int = Field(..., description="项目ID")
    prediction_version: str = Field(default="V1.0", description="预测版本号")
    use_ai: bool = Field(default=True, description="是否使用AI预测")
    notes: Optional[str] = Field(None, description="备注")


class OptimizationSuggestionSchema(BaseModel):
    """优化建议响应"""

    id: int
    suggestion_code: str
    suggestion_title: str
    suggestion_type: Optional[str]
    priority: Optional[str]

    description: str
    proposed_action: Optional[str]

    # 财务影响
    estimated_cost_saving: Optional[Decimal]
    implementation_cost: Optional[Decimal]
    net_benefit: Optional[Decimal]
    roi_percentage: Optional[Decimal]

    # 影响评估
    impact_on_schedule: Optional[str]
    impact_on_quality: Optional[str]
    implementation_risk: Optional[str]

    # AI信息
    ai_confidence_score: Optional[Decimal]

    # 状态
    status: Optional[str]

    class Config:
        from_attributes = True


class OptimizationSuggestionDetailSchema(OptimizationSuggestionSchema):
    """优化建议详情"""

    current_situation: Optional[str]
    # 同上：模型里这两个字段是 JSON 数组
    implementation_steps: Optional[Union[dict, List[Any]]]
    ai_reasoning: Optional[str]
    similar_cases: Optional[Union[dict, List[Any]]]

    # 实施跟踪
    assigned_to: Optional[int]
    start_date: Optional[date]
    target_completion_date: Optional[date]
    actual_completion_date: Optional[date]

    # 实施结果
    actual_cost_saving: Optional[Decimal]
    actual_implementation_cost: Optional[Decimal]
    effectiveness_rating: Optional[int]
    lessons_learned: Optional[str]

    # 审核
    reviewed_by: Optional[int]
    reviewed_at: Optional[date]
    review_decision: Optional[str]
    review_comments: Optional[str]

    created_by: Optional[int]
    created_at: Optional[date]

    @model_validator(mode="before")
    @classmethod
    def normalize_legacy_datetimes(cls, value):
        if isinstance(value, dict):
            data = dict(value)
        elif hasattr(value, "id"):
            data = {
                "id": getattr(value, "id", None),
                "suggestion_code": getattr(value, "suggestion_code", None),
                "suggestion_title": getattr(value, "suggestion_title", None),
                "suggestion_type": getattr(value, "suggestion_type", None),
                "priority": getattr(value, "priority", None),
                "description": getattr(value, "description", None),
                "proposed_action": getattr(value, "proposed_action", None),
                "estimated_cost_saving": getattr(value, "estimated_cost_saving", None),
                "implementation_cost": getattr(value, "implementation_cost", None),
                "net_benefit": getattr(value, "net_benefit", None),
                "roi_percentage": getattr(value, "roi_percentage", None),
                "impact_on_schedule": getattr(value, "impact_on_schedule", None),
                "impact_on_quality": getattr(value, "impact_on_quality", None),
                "implementation_risk": getattr(value, "implementation_risk", None),
                "ai_confidence_score": getattr(value, "ai_confidence_score", None),
                "status": getattr(value, "status", None),
                "current_situation": getattr(value, "current_situation", None),
                "implementation_steps": getattr(value, "implementation_steps", None),
                "ai_reasoning": getattr(value, "ai_reasoning", None),
                "similar_cases": getattr(value, "similar_cases", None),
                "assigned_to": getattr(value, "assigned_to", None),
                "start_date": getattr(value, "start_date", None),
                "target_completion_date": getattr(value, "target_completion_date", None),
                "actual_completion_date": getattr(value, "actual_completion_date", None),
                "actual_cost_saving": getattr(value, "actual_cost_saving", None),
                "actual_implementation_cost": getattr(value, "actual_implementation_cost", None),
                "effectiveness_rating": getattr(value, "effectiveness_rating", None),
                "lessons_learned": getattr(value, "lessons_learned", None),
                "reviewed_by": getattr(value, "reviewed_by", None),
                "reviewed_at": getattr(value, "reviewed_at", None),
                "review_decision": getattr(value, "review_decision", None),
                "review_comments": getattr(value, "review_comments", None),
                "created_by": getattr(value, "created_by", None),
                "created_at": getattr(value, "created_at", None),
            }
        else:
            return value

        for field in ("created_at", "reviewed_at", "start_date", "target_completion_date", "actual_completion_date"):
            if isinstance(data.get(field), datetime):
                data[field] = data[field].date()
        return data


class ApprovalRequest(BaseModel):
    """审批请求"""

    decision: str = Field(..., description="审批决定：APPROVED/REJECTED/NEED_MORE_INFO")
    comments: Optional[str] = Field(None, description="审批意见")


class AssignmentRequest(BaseModel):
    """分配请求"""

    assigned_to: int = Field(..., description="责任人ID")
    target_completion_date: Optional[date] = Field(None, description="目标完成日期")


class ImplementationResultRequest(BaseModel):
    """实施结果记录"""

    actual_cost_saving: Decimal = Field(..., description="实际成本节约")
    actual_implementation_cost: Decimal = Field(..., description="实际实施成本")
    effectiveness_rating: int = Field(..., ge=1, le=5, description="有效性评分（1-5星）")
    lessons_learned: Optional[str] = Field(None, description="经验教训")


# ==================== API Endpoints ====================


@router.post(
    "/predictions", response_model=PredictionDetailSchema, status_code=status.HTTP_201_CREATED
)
def create_cost_prediction(
    project_id: int,
    request: CreatePredictionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    创建成本预测

    使用AI（GLM-5）或传统方法预测项目最终成本，并进行超支风险评估。

    - **project_id**: 项目ID
    - **prediction_version**: 预测版本号（如：V1.0, V2.0）
    - **use_ai**: 是否使用AI预测（默认：true）
    - **notes**: 备注说明

    返回完整的预测结果，包括：
    - 预测的EAC（完工估算）
    - 超支风险评估
    - 成本趋势分析
    - AI洞察（如启用AI）
    """
    service = ProjectCostPredictionService(db)

    if request.project_id != project_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="路径项目ID与请求项目ID不一致",
        )

    try:
        prediction = service.create_prediction(
            project_id=request.project_id,
            prediction_version=request.prediction_version,
            use_ai=request.use_ai,
            created_by=current_user.id,
            notes=request.notes,
        )

        return prediction

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"预测创建失败: {str(e)}"
        )


@router.get("/predictions/latest", response_model=PredictionDetailSchema)
def get_latest_prediction(
    project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """
    获取项目最新预测

    返回指定项目的最新成本预测结果。
    """
    service = ProjectCostPredictionService(db)
    prediction = service.get_latest_prediction(project_id)

    if not prediction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"项目暂无预测数据: project_id={project_id}",
        )

    return prediction


@router.get("/predictions/history", response_model=List[PredictionResultSchema])
def get_prediction_history(
    project_id: int,
    limit: int = Query(default=10, ge=1, le=50, description="返回数量限制"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取预测历史

    返回项目的历史预测记录，用于趋势分析。
    """
    service = ProjectCostPredictionService(db)
    predictions = service.get_prediction_history(project_id, limit=limit)

    return predictions


@router.get("/predictions/{prediction_id}", response_model=PredictionDetailSchema)
def get_prediction_detail(
    project_id: int,
    prediction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取预测详情

    返回指定预测的完整详情，包括AI分析结果和风险因素。
    """
    prediction = (
        db.query(CostPrediction)
        .filter(
            CostPrediction.id == prediction_id,
            CostPrediction.project_id == project_id,
        )
        .first()
    )

    if not prediction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"预测不存在: id={prediction_id}"
        )

    return prediction


@router.post("/predictions/{prediction_id}/approve", response_model=PredictionDetailSchema)
def approve_prediction(
    project_id: int,
    prediction_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    审批预测

    审批通过后，预测结果可用于正式决策。
    """
    prediction = (
        db.query(CostPrediction)
        .filter(
            CostPrediction.id == prediction_id,
            CostPrediction.project_id == project_id,
        )
        .first()
    )

    if not prediction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"预测不存在: id={prediction_id}"
        )

    prediction.is_approved = True
    prediction.approved_by = current_user.id
    prediction.approved_at = date.today()

    db.commit()
    db.refresh(prediction)

    return prediction


# ==================== 优化建议端点 ====================


@router.get(
    "/predictions/{prediction_id}/suggestions", response_model=List[OptimizationSuggestionSchema]
)
def get_optimization_suggestions(
    project_id: int,
    prediction_id: int,
    status_filter: Optional[str] = Query(None, description="状态筛选"),
    priority_filter: Optional[str] = Query(None, description="优先级筛选"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取优化建议列表

    返回指定预测的所有优化建议。

    - **status_filter**: 按状态筛选（PENDING/APPROVED/REJECTED/IN_PROGRESS/COMPLETED）
    - **priority_filter**: 按优先级筛选（CRITICAL/HIGH/MEDIUM/LOW）
    """
    query = db.query(CostOptimizationSuggestion).filter(
        CostOptimizationSuggestion.prediction_id == prediction_id,
        CostOptimizationSuggestion.project_id == project_id,
    )

    if status_filter:
        query = query.filter(CostOptimizationSuggestion.status == status_filter)

    if priority_filter:
        query = query.filter(CostOptimizationSuggestion.priority == priority_filter)

    suggestions = query.all()

    return suggestions


@router.get("/suggestions/{suggestion_id}", response_model=OptimizationSuggestionDetailSchema)
def get_suggestion_detail(
    project_id: int,
    suggestion_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取优化建议详情

    返回指定建议的完整信息，包括AI推理、实施步骤等。
    """
    suggestion = (
        db.query(CostOptimizationSuggestion)
        .filter(
            CostOptimizationSuggestion.id == suggestion_id,
            CostOptimizationSuggestion.project_id == project_id,
        )
        .first()
    )

    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"优化建议不存在: id={suggestion_id}"
        )

    return suggestion


@router.post(
    "/suggestions/{suggestion_id}/review", response_model=OptimizationSuggestionDetailSchema
)
def review_suggestion(
    project_id: int,
    suggestion_id: int,
    request: ApprovalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    审核优化建议

    - **decision**: APPROVED（批准）/ REJECTED（拒绝）/ NEED_MORE_INFO（需要更多信息）
    - **comments**: 审核意见
    """
    suggestion = (
        db.query(CostOptimizationSuggestion)
        .filter(
            CostOptimizationSuggestion.id == suggestion_id,
            CostOptimizationSuggestion.project_id == project_id,
        )
        .first()
    )

    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"优化建议不存在: id={suggestion_id}"
        )

    suggestion.reviewed_by = current_user.id
    suggestion.reviewed_at = date.today()
    suggestion.review_decision = request.decision
    suggestion.review_comments = request.comments

    if request.decision == "APPROVED":
        suggestion.status = "APPROVED"
    elif request.decision == "REJECTED":
        suggestion.status = "REJECTED"

    db.commit()
    db.refresh(suggestion)

    return suggestion


@router.post(
    "/suggestions/{suggestion_id}/assign", response_model=OptimizationSuggestionDetailSchema
)
def assign_suggestion(
    project_id: int,
    suggestion_id: int,
    request: AssignmentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    分配优化建议

    将建议分配给责任人执行。
    """
    from app.models import User as UserModel

    suggestion = (
        db.query(CostOptimizationSuggestion)
        .filter(
            CostOptimizationSuggestion.id == suggestion_id,
            CostOptimizationSuggestion.project_id == project_id,
        )
        .first()
    )

    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"优化建议不存在: id={suggestion_id}"
        )

    # 验证责任人存在
    assignee = db.query(UserModel).filter(UserModel.id == request.assigned_to).first()
    if not assignee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"用户不存在: id={request.assigned_to}"
        )

    suggestion.assigned_to = request.assigned_to
    suggestion.target_completion_date = request.target_completion_date
    suggestion.status = "IN_PROGRESS"
    suggestion.start_date = date.today()

    db.commit()
    db.refresh(suggestion)

    return suggestion


@router.post(
    "/suggestions/{suggestion_id}/complete", response_model=OptimizationSuggestionDetailSchema
)
def complete_suggestion(
    project_id: int,
    suggestion_id: int,
    request: ImplementationResultRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    完成优化建议

    记录实施结果和实际效果。
    """
    suggestion = (
        db.query(CostOptimizationSuggestion)
        .filter(
            CostOptimizationSuggestion.id == suggestion_id,
            CostOptimizationSuggestion.project_id == project_id,
        )
        .first()
    )

    if not suggestion:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"优化建议不存在: id={suggestion_id}"
        )

    suggestion.actual_cost_saving = request.actual_cost_saving
    suggestion.actual_implementation_cost = request.actual_implementation_cost
    suggestion.effectiveness_rating = request.effectiveness_rating
    suggestion.lessons_learned = request.lessons_learned
    suggestion.actual_completion_date = date.today()
    suggestion.status = "COMPLETED"

    db.commit()
    db.refresh(suggestion)

    return suggestion


@router.get("/cost-health", response_model=dict)
def get_project_cost_health(
    project_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    """
    获取项目成本健康度

    综合评估项目的成本状态，包括：
    - 最新预测结果
    - 超支风险等级
    - 待处理的优化建议
    - 成本趋势
    """
    service = ProjectCostPredictionService(db)

    try:
        health_analysis = service.get_cost_health_analysis(project_id)
        return health_analysis

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
