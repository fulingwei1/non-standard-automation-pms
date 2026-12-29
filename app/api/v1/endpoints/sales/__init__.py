# -*- coding: utf-8 -*-
"""
销售管理模块路由聚合

将拆分后的各个子模块路由聚合到统一的router中
"""

from fastapi import APIRouter

# 导入所有模块
from . import (
    accountability,
    assessment_templates,
    assessments,
    collection_priority,
    contacts,
    contract_milestones,
    contracts,
    conversion_analysis,
    cost_management,
    cost_overrun,
    cross_analysis,
    customer_tags,
    customers,
    dashboard,
    delay_analysis,
    disputes,
    expenses,
    follow_up_reminders,
    funnel,
    health,
    information_gap,
    invoices,
    leads,
    loss_analysis,
    margin_alerts,
    operation_logs,
    opportunities,
    opportunity_batch,
    opportunity_health,
    payments,
    priority,
    quote_approval,
    quote_costs,
    quote_delivery,
    quote_exports,
    quote_items,
    quote_per_id_approval,
    quote_quotes_crud,
    quote_status,
    quote_templates,
    quote_versions,
    quotes,
    receivables,
    requirements,
    sales_forecast,
    sales_funnel,
    statistics,
    targets,
    team,
    templates,
)
from .contracts import contracts as contracts_contracts

# 创建主路由
from fastapi import Depends

from app.api.deps import require_module

# P2批D：报价/需求/评估/售前费用四簇已迁入 presale 模块，路由仍由本聚合器
# 按原前缀挂载（URL不变），但统一挂 presale 开通闸门。
_PRESALE_GATE = [Depends(require_module("presale"))]

router = APIRouter()

# 注意：优先级路由需要在leads之前注册，避免路径冲突
# /sales/leads/priority-ranking 需要在 /sales/leads/{lead_id} 之前匹配
router.include_router(dashboard.router, tags=["sales-dashboard"])
router.include_router(customers.router, tags=["sales-customers"])
router.include_router(contacts.router, tags=["sales-contacts"])
router.include_router(customer_tags.router, tags=["sales-customer-tags"])
router.include_router(priority.router, tags=["sales-priority"])
router.include_router(leads.router, tags=["sales-leads"])
router.include_router(opportunity_health.router, tags=["sales-opportunity-health"])
router.include_router(opportunity_batch.router, tags=["sales-opportunity-batch"])
router.include_router(opportunities.router, tags=["sales-opportunities"])
router.include_router(quotes.router, tags=["sales-quotes"], dependencies=_PRESALE_GATE)
router.include_router(quote_approval.router, tags=["sales-quote-approval"], dependencies=_PRESALE_GATE)
router.include_router(margin_alerts.router, tags=["sales-margin-alerts"], dependencies=_PRESALE_GATE)
router.include_router(contract_milestones.router, prefix="/contracts", tags=["sales-contract-milestones"])
router.include_router(contracts.router, tags=["sales-contracts"])
router.include_router(invoices.router, tags=["sales-invoices"])
router.include_router(payments.router, tags=["sales-payments"])
router.include_router(statistics.router, tags=["sales-statistics"])
router.include_router(loss_analysis.router, tags=["sales-loss-analysis"])
router.include_router(expenses.router, tags=["sales-expenses"], dependencies=_PRESALE_GATE)
router.include_router(follow_up_reminders.router, prefix="/follow-up", tags=["sales-follow-up"])
router.include_router(collection_priority.router, prefix="/collection", tags=["sales-collection"])
router.include_router(assessments.router, tags=["sales-assessments"], dependencies=_PRESALE_GATE)
router.include_router(assessment_templates.router, tags=["sales-assessment-templates"], dependencies=_PRESALE_GATE)
router.include_router(disputes.router, tags=["sales-disputes"])
router.include_router(targets.router, tags=["sales-targets"])
router.include_router(team.router, tags=["sales-team"])
router.include_router(templates.router, tags=["sales-templates"])
router.include_router(operation_logs.router, tags=["sales-operation-logs"])

# 以下模块暂时禁用（缺少 schema 定义）— 已全部启用
# from . import cost_management
# from . import receivables, requirements
# from . import accountability, health
# from . import delay_analysis, cost_overrun, information_gap, cross_analysis

# 已启用的模块（包含 schema 定义）
router.include_router(cost_management.router, tags=["sales-cost-management"])
router.include_router(receivables.router, tags=["sales-receivables"])
router.include_router(requirements.router, tags=["sales-requirements"], dependencies=_PRESALE_GATE)
router.include_router(sales_funnel.pipeline_router, tags=["sales-pipeline-analysis"])
router.include_router(funnel.router, tags=["sales-funnel-state-machine"])
router.include_router(accountability.router, tags=["sales-accountability"])
router.include_router(health.router, tags=["sales-health"])
router.include_router(delay_analysis.router, tags=["sales-delay-analysis"])
router.include_router(cost_overrun.router, tags=["sales-cost-overrun"])
router.include_router(information_gap.router, tags=["sales-information-gap"])
router.include_router(cross_analysis.router, tags=["sales-cross-analysis"])

# 合同创建项目路由
router.include_router(contracts_contracts.router, tags=["sales-contracts-projects"])

# 报价成本管理（合并模块）
router.include_router(quote_costs.router, tags=["sales-quote-costs"])
router.include_router(quote_delivery.router, tags=["sales-quote-delivery"], dependencies=_PRESALE_GATE)
router.include_router(quote_exports.router, tags=["sales-quote-exports"], dependencies=_PRESALE_GATE)
router.include_router(quote_items.router, tags=["sales-quote-items"], dependencies=_PRESALE_GATE)
router.include_router(quote_per_id_approval.router, tags=["sales-quote-per-id-approval"], dependencies=_PRESALE_GATE)
router.include_router(quote_quotes_crud.router, tags=["sales-quote-crud"], dependencies=_PRESALE_GATE)
router.include_router(quote_status.router, tags=["sales-quote-status"], dependencies=_PRESALE_GATE)
router.include_router(quote_templates.router, tags=["sales-quote-templates"], dependencies=_PRESALE_GATE)
router.include_router(quote_versions.router, tags=["sales-quote-versions"], dependencies=_PRESALE_GATE)

# 新增AI销售助手、报价智能化、销售自动化路由
from app.api.v1.endpoints import ai_sales_assistant
from . import automation as sales_automation
from . import intelligent_quote as sales_intelligent_quote

router.include_router(ai_sales_assistant.router, prefix="/ai", tags=["sales-ai-assistant"])
router.include_router(sales_intelligent_quote.router, tags=["sales-intelligent-quote"], dependencies=_PRESALE_GATE)
router.include_router(sales_automation.router, tags=["sales-automation"])

# 销售漏斗优化路由（合并模块）
router.include_router(
    sales_funnel.optimization_router, prefix="/funnel", tags=["sales-funnel-optimization"]
)

# 销售漏斗综合数据路由（合并模块）
router.include_router(
    sales_funnel.overview_router, tags=["sales-funnel-overview"]
)

# 客户 360°画像路由
from app.api.v1.endpoints import customer_360

router.include_router(customer_360.router, prefix="/customer-360", tags=["sales-customer-360"])

# 销售绩效与激励路由
from . import performance as sales_performance

router.include_router(
    sales_performance.router, prefix="/performance", tags=["sales-performance-incentive"]
)

# 销售协同路由
from . import collaboration as sales_collaboration

router.include_router(
    sales_collaboration.router, prefix="/collaboration", tags=["sales-collaboration"]
)

# 移动端支持路由
from . import mobile as sales_mobile

router.include_router(sales_mobile.router, prefix="/mobile", tags=["sales-mobile"])

# 销售预测路由（合并模块）
router.include_router(sales_forecast.forecast_router, prefix="/forecast", tags=["sales-forecast-dashboard"])

# 增强版销售预测路由（合并模块）
router.include_router(
    sales_forecast.forecast_enhanced_router, prefix="/forecast-enhanced", tags=["sales-forecast-enhanced"]
)

# 商务关系成熟度路由
from app.api.v1.endpoints import relationship_maturity

router.include_router(
    relationship_maturity.router, prefix="/relationship", tags=["sales-relationship-maturity"]
)

# 综合赢单率预测路由
from app.api.v1.endpoints import win_rate_prediction

router.include_router(
    win_rate_prediction.router, prefix="/win-rate", tags=["sales-win-rate-prediction"]
)

# 竞争对手分析路由
from app.api.v1.endpoints import competitor_analysis

router.include_router(
    competitor_analysis.router, prefix="/competitor", tags=["sales-competitor-analysis"]
)

# 销售组织架构路由
from . import organization as sales_organization

router.include_router(
    sales_organization.router, prefix="/organization", tags=["sales-organization"]
)
router.include_router(conversion_analysis.router, tags=["sales-conversion-analysis"])
