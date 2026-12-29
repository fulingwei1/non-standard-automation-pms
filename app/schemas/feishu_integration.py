# -*- coding: utf-8 -*-
"""飞书集成 API Schema。"""

from typing import Any, Dict, Optional

from pydantic import BaseModel, Field


class FeishuSettingsUpdate(BaseModel):
    enabled: Optional[bool] = None
    approval_todo_enabled: Optional[bool] = None
    project_overdue_enabled: Optional[bool] = None
    acceptance_payment_enabled: Optional[bool] = None
    ipo_control_enabled: Optional[bool] = None
    connection_mode: Optional[str] = Field(None, description="webhook / app")
    webhook_url: Optional[str] = None
    webhook_secret: Optional[str] = Field(
        None, description="传空串表示不修改已有 secret"
    )
    app_id: Optional[str] = None
    app_secret: Optional[str] = Field(None, description="传空串表示不修改")
    default_receive_id: Optional[str] = None
    default_receive_id_type: Optional[str] = None
    link_base_url: Optional[str] = None


class FeishuTestSendRequest(BaseModel):
    scenario: str = Field(
        "test",
        description="approval_todo/project_overdue/acceptance_payment/ipo_control/test",
    )
    dry_run: bool = True
    force: bool = True
    context: Optional[Dict[str, Any]] = None
