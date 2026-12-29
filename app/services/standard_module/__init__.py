# -*- coding: utf-8 -*-
"""标准模块库 2.0 服务包（Phase 1 + Phase 2 + Phase 3 M5）。"""

from app.services.standard_module.analytics_service import ModuleAnalyticsService
from app.services.standard_module.candidate_service import CandidateService
from app.services.standard_module.configurator_service import PresaleConfiguratorService
from app.services.standard_module.content_service import ModuleContentService
from app.services.standard_module.cost_service import ModuleCostService
from app.services.standard_module.extract_service import ModuleExtractService
from app.services.standard_module.feedback_service import ModuleFeedbackService
from app.services.standard_module.incentive_service import ModuleIncentiveService
from app.services.standard_module.issue_link_service import ModuleIssueLinkService
from app.services.standard_module.module_service import StandardModuleService
from app.services.standard_module.reuse_gate_service import ReuseGateService
from app.services.standard_module.risk_service import ModuleRiskService
from app.services.standard_module.tenant import require_tenant_id, tenant_filter_sql
from app.services.standard_module.usage_service import ModuleUsageService
from app.services.standard_module.version_service import ModuleVersionService

__all__ = [
    "CandidateService",
    "ModuleAnalyticsService",
    "ModuleContentService",
    "ModuleCostService",
    "ModuleExtractService",
    "ModuleFeedbackService",
    "ModuleIncentiveService",
    "ModuleIssueLinkService",
    "PresaleConfiguratorService",
    "ReuseGateService",
    "ModuleRiskService",
    "ModuleUsageService",
    "ModuleVersionService",
    "StandardModuleService",
    "require_tenant_id",
    "tenant_filter_sql",
]
