# -*- coding: utf-8 -*-
"""绩效闭环 API 公共辅助。"""

from fastapi import HTTPException, status

from app.schemas.performance_loop import (
    FeatureDisabledResponse,
    PerformanceLoopSettingsResponse,
)
from app.services.performance_loop import FeatureDisabledError


def raise_feature_disabled(exc: FeatureDisabledError) -> None:
    settings = PerformanceLoopSettingsResponse.model_validate(exc.settings)
    payload = FeatureDisabledResponse(
        feature=exc.feature,
        detail=str(exc),
        settings=settings,
    )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=payload.model_dump(),
    )


def handle_service_error(exc: Exception) -> None:
    if isinstance(exc, FeatureDisabledError):
        raise_feature_disabled(exc)
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    raise exc
