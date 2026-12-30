# -*- coding: utf-8 -*-
"""
API路由聚合 - 中等版本（跳过有问题的模块）

基于api_lazy.py，但跳过导致递归错误的模块
"""

import os

from fastapi import APIRouter, Depends
from app.api.deps import require_module

STRICT_API_ROUTER = os.getenv("STRICT_API_ROUTER", "true").lower() == "true"
ENABLE_STUB_ENDPOINTS = os.getenv("ENABLE_STUB_ENDPOINTS", "false").lower() == "true"


def create_api_router() -> APIRouter:
    """
    创建API路由（跳过有问题的模块）

    跳过的模块:
    - timesheet.analytics (Pydantic递归错误)
    - 其他可能有问题的模块
    """
    import builtins
    import logging

    logger = logging.getLogger("app.api.v1.api")
    api_router = APIRouter()
    router_load_failures = []

    def _router_print(*args, **kwargs):
        line = " ".join(str(a) for a in args)
        if line.startswith("✗"):
            logger.error(line)
            router_load_failures.append(line)
        elif line.startswith("✓"):
            logger.info(line)
        else:
            logger.info(line)
        builtins.print(*args, **kwargs)

    # 捕获路由加载失败日志，便于启动后统一汇总
    print = _router_print  # noqa: A001

    print("开始加载API路由...")
    print(
        f"路由加载策略: STRICT_API_ROUTER={STRICT_API_ROUTER}, "
        f"ENABLE_STUB_ENDPOINTS={ENABLE_STUB_ENDPOINTS}"
    )
    
    # ==================== 核心认证模块 ====================
    # auth 已在 main.py 中优先注册；此处只注册 sessions、2fa
    try:
        from app.api.v1.endpoints import sessions, two_factor
        api_router.include_router(sessions.router, prefix="/auth", tags=["sessions"])
        api_router.include_router(two_factor.router, prefix="/auth/2fa", tags=["2fa"])
        print("✓ 认证模块(sessions/2fa)加载成功")
    except Exception as e:
        print(f"✗ 认证模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[auth]: {e}") from e
    
    # ==================== 用户和组织 ====================
    try:
        from app.api.v1.endpoints import users, organization
        api_router.include_router(users.router, prefix="/users", tags=["users"])
        api_router.include_router(organization.router, prefix="/org", tags=["organization"])
        print("✓ 用户组织模块加载成功")
    except Exception as e:
        print(f"✗ 用户组织模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[users/org]: {e}") from e
    
    # ==================== 角色管理 ====================
    try:
        from app.api.v1.endpoints.roles import router as roles_router
        api_router.include_router(roles_router, tags=["roles"])  # 移除prefix（已在roles.py定义）
        print("✓ 角色管理模块加载成功")
    except Exception as e:
        print(f"✗ 角色管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[roles]: {e}") from e
    
    # ==================== 权限管理 ====================
    try:
        from app.api.v1.endpoints.permissions import router as permissions_router
        api_router.include_router(permissions_router, tags=["permissions"])
        print("✓ 权限管理模块加载成功")
    except Exception as e:
        print(f"✗ 权限管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[permissions]: {e}") from e
    
    # ==================== 项目管理 ====================
    try:
        from app.api.v1.endpoints.projects import router as projects_router
        api_router.include_router(projects_router, prefix="/projects", tags=["projects"])
        print("✓ 项目管理模块加载成功")
    except Exception as e:
        print(f"✗ 项目管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[projects]: {e}") from e
    
    # ==================== 生产管理 ====================
    try:
        from app.api.v1.endpoints.production import router as production_router
        from app.api.v1.endpoints import production_daily_reports

        api_router.include_router(production_router, prefix="/production", tags=["production"])
        api_router.include_router(
            production_daily_reports.router,
            prefix="/production-daily-reports",
            tags=["production-daily-reports"],
        )
        print("✓ 生产管理模块加载成功")
    except Exception as e:
        print(f"✗ 生产管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[production]: {e}") from e
    
    # ==================== 销售管理 ====================
    try:
        from app.api.v1.endpoints.sales import router as sales_router
        api_router.include_router(sales_router, prefix="/sales", tags=["sales"])
        print("✓ 销售管理模块加载成功")
    except Exception as e:
        print(f"✗ 销售管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sales]: {e}") from e

    # ==================== 财务报表 ====================
    try:
        from app.api.v1.endpoints import finance_reports
        api_router.include_router(finance_reports.router, prefix="/finance", tags=["finance"])
        print("✓ 财务报表模块加载成功")
    except Exception as e:
        print(f"✗ 财务报表模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[finance]: {e}") from e

    # ==================== 研发项目无尾斜杠兼容 ====================
    try:
        from app.api.v1.endpoints import rd_project_aliases
        api_router.include_router(rd_project_aliases.router, prefix="", tags=["rd-projects"])
        print("✓ 研发项目兼容路由加载成功")
    except Exception as e:
        print(f"✗ 研发项目兼容路由加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[rd-project-aliases]: {e}") from e

    # ==================== 项目结算 ====================
    try:
        from app.api.v1.endpoints import settlements
        api_router.include_router(settlements.router, prefix="", tags=["settlements"])
        print("✓ 项目结算模块加载成功")
    except Exception as e:
        print(f"✗ 项目结算模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[settlements]: {e}") from e
    
    # ==================== 工时管理 ====================
    try:
        from app.api.v1.endpoints.timesheet import router as timesheet_router
        api_router.include_router(timesheet_router, prefix="/timesheet", tags=["timesheet"])
        print("✓ 工时管理模块加载成功 (analytics已禁用)")
    except Exception as e:
        print(f"✗ 工时管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[timesheet]: {e}") from e

    # ==================== 资源负荷兼容接口 ====================
    try:
        from app.api.v1.endpoints.workload_compat import router as workload_compat_router
        api_router.include_router(workload_compat_router, prefix="/workload", tags=["workload"])
        print("✓ 资源负荷兼容接口加载成功")
    except Exception as e:
        print(f"✗ 资源负荷兼容接口加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[workload-compat]: {e}") from e
    
    # ==================== 研发项目 ====================
    try:
        from app.api.v1.endpoints.rd_project import router as rd_project_router
        api_router.include_router(rd_project_router, prefix="/rd-projects", tags=["rd-projects"])
        print("✓ 研发项目模块加载成功")
    except Exception as e:
        print(f"✗ 研发项目模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[rd-projects]: {e}") from e
    
    # ==================== 审批流程 ====================
    try:
        from app.api.v1.endpoints.approvals import router as approvals_router
        api_router.include_router(approvals_router, prefix="/approvals", tags=["approvals"])
        print("✓ 审批流程模块加载成功")
    except Exception as e:
        print(f"✗ 审批流程模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[approvals]: {e}") from e
    
    # ==================== 客户和供应商 ====================
    try:
        from app.api.v1.endpoints import customers
        from app.api.v1.endpoints.suppliers import router as suppliers_router
        from app.api.v1.endpoints.supplier_onboarding import (
            router as supplier_onboarding_router,
        )
        api_router.include_router(customers.router, prefix="/customers", tags=["customers"])
        api_router.include_router(suppliers_router, prefix="/suppliers", tags=["suppliers"])
        api_router.include_router(supplier_onboarding_router)
        print("✓ 客户供应商模块加载成功")
    except Exception as e:
        print(f"✗ 客户供应商模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[customers/suppliers]: {e}") from e
    
    # ==================== 物料和采购 ====================
    try:
        from app.api.v1.endpoints import materials, purchase, bom
        api_router.include_router(materials.router, prefix="/materials", tags=["materials"])
        api_router.include_router(purchase.router, prefix="/purchase-orders", tags=["purchase"])
        api_router.include_router(bom.router, prefix="/bom", tags=["bom"])
        print("✓ 物料采购模块加载成功")
    except Exception as e:
        print(f"✗ 物料采购模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[materials/purchase/bom]: {e}") from e
    
    # ==================== 采购智能管理 (暂时禁用 - 缺少MaterialShortage) ====================
    # try:
    #     print("✓ 采购智能管理模块加载成功")
    # except Exception as e:
    #     print(f"✗ 采购智能管理模块加载失败: {e}")
    
    # ==================== 库存管理 ====================
    try:
        from app.api.v1.endpoints.inventory.inventory_router import router as inventory_router
        api_router.include_router(inventory_router, tags=["inventory"])  # 移除prefix（已在inventory_router.py定义）
        print("✓ 库存管理模块加载成功")
    except Exception as e:
        print(f"✗ 库存管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[inventory]: {e}") from e
    
    # ==================== 缺料管理 ====================
    try:
        from app.api.v1.endpoints.shortage import router as shortage_router
        api_router.include_router(shortage_router, prefix="/shortage", tags=["shortage"])
        print("✓ 缺料管理模块加载成功")
    except Exception as e:
        print(f"✗ 缺料管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[shortage]: {e}") from e
    
    # ==================== 智能缺料预警 ====================
    try:
        from app.api.v1.endpoints.shortage.smart_alerts import router as smart_alerts_router
        api_router.include_router(smart_alerts_router, prefix="/shortage/smart-alerts", tags=["smart-alerts"])
        print("✓ 智能缺料预警模块加载成功")
    except Exception as e:
        print(f"✗ 智能缺料预警模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[shortage-smart-alerts]: {e}") from e
    
    # ==================== 预售管理 ====================
    try:
        from app.modules.presale.api import router as presale_router
        _presale_gate = [Depends(require_module("presale"))]
        api_router.include_router(presale_router, prefix="/presale", tags=["presale"], dependencies=_presale_gate)
        print("✓ 预售管理模块加载成功")
    except Exception as e:
        print(f"✗ 预售管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[presale]: {e}") from e
    
    # ==================== 预售AI ====================
    try:
        # 2026-07-03 去重：老AI方案栈 presale_ai_routes（generate-solution/solution/template*，写
        # presale_ai_solution 表，前端仅孤儿页调用）与异步栈 presale_ai_win_rate（AsyncSession 与同步
        # 栈不兼容）已下线；方案统一走 /presale/proposals，赢率统一走 /presales/predict-win-rate
        from app.modules.presale.api.presale_ai_emotion import router as presale_ai_emotion_router
        from app.modules.presale.api.presale_ai_cost import router as presale_ai_cost_router
        from app.modules.presale.api.presale_ai_knowledge import router as presale_ai_knowledge_router
        from app.modules.presale.api.presale_ai_integration import router as presale_ai_integration_router
        from app.modules.presale.api.presale_ai_quotation import router as presale_ai_quotation_router
        api_router.include_router(presale_ai_integration_router, prefix="/presale/ai", tags=["presale-ai"], dependencies=_presale_gate)
        api_router.include_router(presale_ai_cost_router, tags=["presale-ai-cost"], dependencies=_presale_gate)
        api_router.include_router(presale_ai_knowledge_router, tags=["presale-ai-knowledge"], dependencies=_presale_gate)
        api_router.include_router(presale_ai_emotion_router, tags=["presale-ai-emotion"], dependencies=_presale_gate)
        api_router.include_router(presale_ai_quotation_router, tags=["presale-ai"], dependencies=_presale_gate)
        from app.api.v1.endpoints.ai_jobs import router as ai_jobs_router
        api_router.include_router(ai_jobs_router)
        from app.modules.presale.api.presale_agent_metrics import router as presale_agent_metrics_router
        api_router.include_router(presale_agent_metrics_router, dependencies=[Depends(require_module("presale"))])
        from app.modules.presale.api.presale_agent_revisions import router as presale_agent_revisions_router
        api_router.include_router(presale_agent_revisions_router, dependencies=[Depends(require_module("presale"))])
        from app.modules.presale.api.presale_proposals import router as presale_proposals_router
        api_router.include_router(presale_proposals_router, dependencies=[Depends(require_module("presale"))])
        from app.modules.presale.api.audit_pack import router as audit_pack_router
        api_router.include_router(audit_pack_router, dependencies=[Depends(require_module("presale"))])
        from app.modules.presale.api.presale_usage_feedback import router as presale_usage_feedback_router
        api_router.include_router(presale_usage_feedback_router, dependencies=[Depends(require_module("presale"))])
        from app.api.v1.company_certifications import router as company_certifications_router
        api_router.include_router(company_certifications_router)
        from app.modules.presale.api.export_docs import router as export_docs_router
        api_router.include_router(export_docs_router, dependencies=[Depends(require_module("presale"))])
        from app.api.v1.endpoints.ai_feedback import router as ai_feedback_router
        api_router.include_router(ai_feedback_router)
        from app.api.v1.endpoints.sales.activity_minutes import router as sales_minutes_router
        api_router.include_router(sales_minutes_router)
        # 静态路径须先于 /{module_id} 注册，避免 GET /usages 被详情路由吞掉
        from app.api.v1.endpoints.ai_modules_phase2 import (
            router as ai_modules_phase2_router,
        )
        api_router.include_router(ai_modules_phase2_router)
        from app.api.v1.endpoints.ai_modules import router as ai_modules_router
        api_router.include_router(ai_modules_router)
        from app.api.v1.endpoints.ai_modules_content import (
            router as ai_modules_content_router,
        )
        api_router.include_router(ai_modules_content_router)
        from app.api.v1.endpoints.ai_modules_analytics import (
            router as ai_modules_analytics_router,
        )
        api_router.include_router(ai_modules_analytics_router)
        from app.api.v1.endpoints.ai_delivery import router as ai_delivery_router
        api_router.include_router(ai_delivery_router)
        from app.api.v1.endpoints.otd import router as otd_router
        api_router.include_router(otd_router)
        from app.api.v1.endpoints.otd_thresholds import router as otd_thresholds_router
        api_router.include_router(otd_thresholds_router)
        from app.api.v1.endpoints.margin_dashboard import router as margin_dashboard_router
        api_router.include_router(margin_dashboard_router)
        from app.api.v1.endpoints.pm_monthly_check import router as pm_monthly_check_router
        api_router.include_router(pm_monthly_check_router)
        from app.api.v1.endpoints.bom_cost_check import router as bom_cost_check_router
        api_router.include_router(bom_cost_check_router)
        from app.api.v1.endpoints.ai_engineering import router as ai_engineering_router
        api_router.include_router(ai_engineering_router)
        from app.api.v1.endpoints.ai_more import router as ai_more_router
        api_router.include_router(ai_more_router)
        from app.api.v1.endpoints.ai_planning import router as ai_planning_router
        api_router.include_router(ai_planning_router)
        from app.api.v1.endpoints.ai_advanced import router as ai_advanced_router
        api_router.include_router(ai_advanced_router)
        from app.api.v1.endpoints.ai_admin import router as ai_admin_router
        api_router.include_router(ai_admin_router)
        from app.api.v1.endpoints.ai_copilot import router as ai_copilot_router
        api_router.include_router(ai_copilot_router)
        print("✓ 预售AI模块加载成功")
    except Exception as e:
        print(f"✗ 预售AI模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[presale-ai]: {e}") from e
    
    # ==================== 验收管理 ====================
    try:
        from app.api.v1.endpoints.acceptance import router as acceptance_router
        # 2026-07-03 去重：原双挂载（/acceptance 前缀 + 裸挂）产生 32 对双生路径
        # （/acceptance/acceptance-orders 与 /acceptance-orders 同函数）；前端只用裸路径，
        # 保留裸挂、去前缀挂载
        api_router.include_router(acceptance_router, tags=["acceptance"])
        print("✓ 验收管理模块加载成功")
    except Exception as e:
        print(f"✗ 验收管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[acceptance]: {e}") from e
    
    # ==================== 进度跟踪兼容接口 ====================
    try:
        from app.api.v1.endpoints.progress_compat import router as progress_compat_router

        # 2026-07-03 去重：原同时裸挂 + /progress 两处（21端点×2）；前端已统一迁到 /progress，
        # 裸挂载（/tasks、/wbs-templates、/reports/* 顶层污染）下线
        api_router.include_router(
            progress_compat_router, prefix="/progress", tags=["progress-compat"]
        )
        print("✓ 进度跟踪兼容接口加载成功")
    except Exception as e:
        print(f"✗ 进度跟踪兼容接口加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[progress-compat]: {e}") from e

    # ==================== 报表框架 ====================
    try:
        from app.api.v1.endpoints.reports.unified import router as reports_router
        api_router.include_router(reports_router, tags=["reports"])
        print("✓ 报表框架模块加载成功")
    except Exception as e:
        print(f"✗ 报表框架模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[reports-unified]: {e}") from e
    

    # ==================== 仓储管理 ====================
    try:
        from app.api.v1.endpoints.warehouse import router as warehouse_router
        api_router.include_router(warehouse_router, prefix="/warehouse", tags=["warehouse"])
        print("✓ 仓储管理模块加载成功")
    except Exception as e:
        print(f"✗ 仓储管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[warehouse]: {e}") from e

    # 节点任务
    try:
        from app.api.v1.endpoints.node_tasks import router as node_tasks_router
        api_router.include_router(node_tasks_router, prefix="/node-tasks", tags=["node_tasks"])
        print("✓ 节点任务模块加载成功")
    except Exception as e:
        print(f"✗ 节点任务模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[node-tasks]: {e}") from e

    # Dashboard 统计
    try:
        from app.api.v1.endpoints.dashboard_stats import router as dashboard_stats_router
        api_router.include_router(dashboard_stats_router, tags=["dashboard_stats"])
        print("✓ Dashboard统计模块加载成功")
    except Exception as e:
        print(f"✗ Dashboard统计模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[dashboard-stats]: {e}") from e

    # Dashboard 统一入口
    try:
        from app.api.v1.endpoints.dashboard_unified import router as dashboard_unified_router
        api_router.include_router(dashboard_unified_router, tags=["dashboard_unified"])
        print("✓ Dashboard统一模块加载成功")
    except Exception as e:
        print(f"✗ Dashboard统一模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[dashboard-unified]: {e}") from e

    # 通知中心
    try:
        from app.api.v1.endpoints.notifications import router as notifications_router
        api_router.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
        print("✓ 通知中心模块加载成功")
    except Exception as e:
        print(f"✗ 通知中心模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[notifications]: {e}") from e


    # ==================== 预警管理 ====================
    try:
        from app.api.v1.endpoints.alerts import router as alerts_router
        api_router.include_router(alerts_router, tags=["alerts"])
        print("✓ 预警管理模块加载成功")
    except Exception as e:
        print(f"✗ 预警管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[alerts]: {e}") from e

    # ==================== 问题管理 ====================
    try:
        from app.api.v1.endpoints.issues import router as issues_router
        from app.api.v1.endpoints.issues import template_router as issue_template_router
        api_router.include_router(issues_router, prefix="/issues", tags=["issues"])
        api_router.include_router(
            issue_template_router, prefix="/issue-templates", tags=["issue-templates"]
        )
        print("✓ 问题管理模块加载成功")
    except Exception as e:
        print(f"✗ 问题管理模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[issues]: {e}") from e

    # ==================== 全局里程碑兼容 ====================
    try:
        from app.api.v1.endpoints.milestones import router as milestones_router
        api_router.include_router(milestones_router, prefix="/milestones", tags=["milestones"])
        print("✓ 全局里程碑兼容路由加载成功")
    except Exception as e:
        print(f"✗ 全局里程碑兼容路由加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[milestones]: {e}") from e

    # ==================== 奖金管理 ====================
    try:
        from app.api.v1.endpoints.bonus import router as bonus_router
        api_router.include_router(bonus_router, tags=["bonus"])
        print("✓ 奖金管理模块加载成功")
    except Exception as e:
        print(f"✗ 奖金管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[bonus]: {e}") from e

    # ==================== 工程师绩效 ====================
    try:
        from app.api.v1.endpoints.engineer_performance import router as engineer_performance_router
        api_router.include_router(engineer_performance_router, tags=["engineer-performance"])
        print("✓ 工程师绩效模块加载成功")
    except Exception as e:
        print(f"✗ 工程师绩效模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[engineer-performance]: {e}") from e

    # ==================== 绩效管理 ====================
    try:
        from app.api.v1.endpoints.performance import router as performance_router
        api_router.include_router(performance_router, tags=["performance"])
        print("✓ 绩效管理模块加载成功")
    except Exception as e:
        print(f"✗ 绩效管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[performance]: {e}") from e

    # ==================== 绩效合约 ====================
    try:
        from app.api.v1.endpoints.performance_contract import router as perf_contract_router
        api_router.include_router(perf_contract_router, prefix="/performance-contract", tags=["绩效合约"])
        print("✓ 绩效合约模块加载成功")
    except Exception as e:
        print(f"✗ 绩效合约模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[performance-contract]: {e}") from e

    # ==================== 人事管理 ====================
    try:
        from app.api.v1.endpoints.hr_management import router as hr_management_router
        api_router.include_router(hr_management_router, prefix="/hr", tags=["hr-management"])
        print("✓ 人事管理模块加载成功")
    except Exception as e:
        print(f"✗ 人事管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[hr-management]: {e}") from e

    # ==================== 外包管理 ====================
    try:
        from app.api.v1.endpoints.outsourcing import router as outsourcing_router
        api_router.include_router(outsourcing_router, tags=["outsourcing"])
        print("✓ 外包管理模块加载成功")
    except Exception as e:
        print(f"✗ 外包管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[outsourcing]: {e}") from e

    # ==================== PMO ====================
    try:
        from app.api.v1.endpoints.pmo import router as pmo_router
        api_router.include_router(pmo_router, tags=["pmo"])
        print("✓ PMO 模块加载成功")
    except Exception as e:
        print(f"✗ PMO 模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[pmo]: {e}") from e

    # ==================== 人岗匹配 ====================
    try:
        from app.api.v1.endpoints.staff_matching import router as staff_matching_router
        api_router.include_router(staff_matching_router, prefix="/staff-matching", tags=["staff-matching"])
        print("✓ 人岗匹配模块加载成功")
    except Exception as e:
        print(f"✗ 人岗匹配模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[staff-matching]: {e}") from e

    # ==================== 任务中心 ====================
    try:
        from app.api.v1.endpoints.task_center import router as task_center_router
        api_router.include_router(task_center_router, prefix="/task-center", tags=["task-center"])
        print("✓ 任务中心模块加载成功")
    except Exception as e:
        print(f"✗ 任务中心模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[task-center]: {e}") from e

    # ==================== 技术评审 ====================
    try:
        from app.api.v1.endpoints.technical_review import router as technical_review_router
        api_router.include_router(technical_review_router, tags=["technical-reviews"])
        print("✓ 技术评审模块加载成功")
    except Exception as e:
        print(f"✗ 技术评审模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[technical-reviews]: {e}") from e

    # ==================== 任务调度 ====================
    try:
        from app.api.v1.endpoints.scheduler import router as scheduler_router
        api_router.include_router(scheduler_router, prefix="/scheduler", tags=["scheduler"])
        print("✓ 任务调度模块加载成功")
    except Exception as e:
        print(f"✗ 任务调度模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[scheduler]: {e}") from e

    # ==================== 资格认证 ====================
    try:
        from app.api.v1.endpoints.qualification import router as qualification_router
        api_router.include_router(qualification_router, prefix="/qualifications", tags=["qualifications"])
        print("✓ 资格认证模块加载成功")
    except Exception as e:
        print(f"✗ 资格认证模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[qualifications]: {e}") from e

    # ==================== 文档管理 ====================
    try:
        from app.api.v1.endpoints.documents import router as documents_router
        api_router.include_router(documents_router, prefix="/documents", tags=["documents"])
        print("✓ 文档管理模块加载成功")
    except Exception as e:
        print(f"✗ 文档管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[documents]: {e}") from e

    # ==================== 工程师管理 ====================
    try:
        from app.api.v1.endpoints.engineers import router as engineers_router
        api_router.include_router(engineers_router, prefix="/engineers", tags=["engineers"])
        print("✓ 工程师管理模块加载成功")
    except Exception as e:
        print(f"✗ 工程师管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[engineers]: {e}") from e

    # ==================== 工时费率 ====================
    try:
        from app.api.v1.endpoints.hourly_rate import router as hourly_rate_router
        api_router.include_router(hourly_rate_router, prefix="/hourly-rates", tags=["hourly-rates"])
        print("✓ 工时费率模块加载成功")
    except Exception as e:
        print(f"✗ 工时费率模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[hourly-rates]: {e}") from e

    # ==================== 成套率 ====================
    try:
        from app.api.v1.endpoints.kit_rate import router as kit_rate_router
        api_router.include_router(kit_rate_router, tags=["kit-rates"])
        print("✓ 成套率模块加载成功")
    except Exception as e:
        print(f"✗ 成套率模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[kit-rates]: {e}") from e

    # ==================== 报表中心 ====================
    try:
        from app.api.v1.endpoints.report_center import router as report_center_router
        api_router.include_router(report_center_router, prefix="/report-center", tags=["report-center"])
        print("✓ 报表中心模块加载成功")
    except Exception as e:
        print(f"✗ 报表中心模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[report-center]: {e}") from e

    # ==================== 管理统计 ====================
    try:
        from app.api.v1.endpoints.admin_stats import router as admin_stats_router
        api_router.include_router(admin_stats_router, prefix="/admin", tags=["admin-stats"])
        print("✓ 管理统计模块加载成功")
    except Exception as e:
        print(f"✗ 管理统计模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[admin-stats]: {e}") from e

    # ==================== 行政管理兼容接口 ====================
    try:
        from app.api.v1.endpoints.admin_compat import router as admin_compat_router
        api_router.include_router(admin_compat_router, prefix="/admin", tags=["admin-compat"])
        print("✓ 行政管理兼容接口加载成功")
    except Exception as e:
        print(f"✗ 行政管理兼容接口加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[admin-compat]: {e}") from e

    # ==================== 行政考勤 ====================
    try:
        from app.api.v1.endpoints.admin_attendance import router as admin_attendance_router
        api_router.include_router(admin_attendance_router, prefix="/admin", tags=["admin-attendance"])
        print("✓ 行政考勤模块加载成功")
    except Exception as e:
        print(f"✗ 行政考勤模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[admin-attendance]: {e}") from e

    # ==================== 采购分析 ====================
    try:
        from app.api.v1.endpoints.procurement.analysis import router as procurement_analysis_router
        api_router.include_router(procurement_analysis_router, prefix="/procurement-analysis", tags=["procurement-analysis"])
        print("✓ 采购分析模块加载成功")
    except Exception as e:
        print(f"✗ 采购分析模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[procurement-analysis]: {e}") from e

    # ==================== 战略管理 ====================
    try:
        from app.api.v1.endpoints.strategy import router as strategy_router
        api_router.include_router(strategy_router, prefix="/strategy", tags=["战略管理"])
        print("✓ 战略管理模块加载成功")
    except Exception as e:
        print(f"✗ 战略管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[strategy]: {e}") from e

    # ==================== 供应商价格趋势 ====================
    try:
        from app.api.v1.endpoints.procurement.supplier_price_trend import router as supplier_price_trend_router
        api_router.include_router(supplier_price_trend_router, prefix="/supplier-price", tags=["supplier-price"])
        print("✓ 供应商价格趋势模块加载成功")
    except Exception as e:
        print(f"✗ 供应商价格趋势模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[supplier-price]: {e}") from e

    # ==================== ECN工程变更→BOM联动 ====================
    try:
        from app.api.v1.endpoints.ecn_bom import router as ecn_bom_router
        api_router.include_router(ecn_bom_router, prefix="", tags=["ecn-bom"])
        print("✓ ECN工程变更模块加载成功")
    except Exception as e:
        print(f"✗ ECN工程变更模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ecn-bom]: {e}") from e

    # ==================== 现场调试 ====================
    try:
        from app.api.v1.endpoints.field_commissioning import router as field_router
        api_router.include_router(field_router, prefix="", tags=["field-commissioning"])
        print("✓ 现场调试模块加载成功")
    except Exception as e:
        print(f"✗ 现场调试模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[field-commissioning]: {e}") from e

    # ==================== 验收止损闭环 ====================
    try:
        from app.api.v1.endpoints.acceptance_loss_prevention import (
            router as acceptance_loss_router,
        )
        api_router.include_router(acceptance_loss_router)
        print("✓ 验收止损闭环模块加载成功")
    except Exception as e:
        print(f"✗ 验收止损闭环模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[acceptance-loss]: {e}") from e

    # ==================== 多币种 ====================
    try:
        from app.api.v1.endpoints.multi_currency import router as currency_router
        api_router.include_router(currency_router, prefix="/currency", tags=["multi-currency"])
        print("✓ 多币种模块加载成功")
    except Exception as e:
        print(f"✗ 多币种模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[multi-currency]: {e}") from e

    # ==================== ECN 工程变更 ====================
    try:
        from app.modules.ecn.api import router as ecn_router
        api_router.include_router(
            ecn_router,
            prefix="",
            tags=["ecn"],
            dependencies=[Depends(require_module("ecn"))],
        )
        print("✓ ECN模块加载成功")
    except Exception as e:
        print(f"✗ ECN模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ecn]: {e}") from e

    # ==================== 安装派工 ====================
    try:
        from app.api.v1.endpoints.installation_dispatch import router as installation_dispatch_router
        api_router.include_router(installation_dispatch_router, prefix="/installation-dispatch", tags=["installation-dispatch"])
        print("✓ 安装派工模块加载成功")
    except Exception as e:
        print(f"✗ 安装派工模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[installation-dispatch]: {e}") from e

    # ==================== 阶段模板 ====================
    try:
        from app.api.v1.endpoints.stage_templates import router as stage_templates_router
        api_router.include_router(stage_templates_router, prefix="/stage-templates", tags=["stage-templates"])
        print("✓ 阶段模板模块加载成功")
    except Exception as e:
        print(f"✗ 阶段模板模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[stage-templates]: {e}") from e

    # ==================== 项目模板配置 ====================
    try:
        from app.api.v1.endpoints.template_configs import router as template_configs_router
        api_router.include_router(
            template_configs_router, prefix="/template-configs", tags=["template-configs"]
        )
        print("✓ 项目模板配置模块加载成功")
    except Exception as e:
        print(f"✗ 项目模板配置模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[template-configs]: {e}") from e

    # ==================== 优势产品 ====================
    try:
        from app.modules.presale.api.advantage_products import router as advantage_products_router
        api_router.include_router(advantage_products_router, prefix="/advantage-products", tags=["advantage-products"], dependencies=[Depends(require_module("presale"))])
        print("✓ 优势产品模块加载成功")
    except Exception as e:
        print(f"✗ 优势产品模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[advantage-products]: {e}") from e

    # ==================== 成套分析 ====================
    try:
        from app.api.v1.endpoints.assembly_kit import router as assembly_kit_router
        api_router.include_router(assembly_kit_router, tags=["assembly-kit"])
        print("✓ 成套分析模块加载成功")
    except Exception as e:
        print(f"✗ 成套分析模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[assembly-kit]: {e}") from e

    # ==================== AI 功能模块 ====================
    try:
        from app.api.v1.endpoints.engineer_scheduling import router as engineer_scheduling_router
        from app.modules.presale.api.requirement_extraction import router as requirement_extraction_router
        from app.api.v1.endpoints.team_generation import router as team_generation_router
        from app.api.v1.endpoints.schedule_generation import router as schedule_generation_router
        from app.api.v1.endpoints.schedule_optimization import router as schedule_optimization_router
        api_router.include_router(engineer_scheduling_router, prefix="/engineer-scheduling", tags=["engineer-scheduling"])
        api_router.include_router(requirement_extraction_router, prefix="/requirement-extraction", tags=["requirement-extraction"], dependencies=[Depends(require_module("presale"))])
        api_router.include_router(team_generation_router, prefix="/team-generation", tags=["team-generation"])
        api_router.include_router(schedule_generation_router, prefix="/schedule-generation", tags=["schedule-generation"])
        api_router.include_router(schedule_optimization_router, prefix="/schedule-optimization", tags=["schedule-optimization"])
        print("✓ AI 功能模块加载成功")
    except Exception as e:
        print(f"✗ AI 功能模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ai-modules]: {e}") from e

    # ==================== 项目旧路径兼容 ====================
    try:
        from app.api.v1.endpoints.project_legacy_compat import (
            members_router as project_legacy_members_router,
            stages_router as project_legacy_stages_router,
        )

        api_router.include_router(
            project_legacy_members_router,
            prefix="/members",
            tags=["project-legacy-compat"],
        )
        api_router.include_router(
            project_legacy_stages_router,
            prefix="/stages",
            tags=["project-legacy-compat"],
        )
        print("✓ 项目旧路径兼容模块加载成功")
    except Exception as e:
        print(f"✗ 项目旧路径兼容模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-legacy-compat]: {e}") from e

    # ==================== 预算管理 ====================
    try:
        from app.api.v1.endpoints.budget import router as budget_router
        api_router.include_router(budget_router, prefix="/budgets", tags=["budget"])
        print("✓ 预算管理模块加载成功")
    except Exception as e:
        print(f"✗ 预算管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[budget]: {e}") from e

    # ==================== 商务支持 ====================
    try:
        from app.api.v1.endpoints.business_support import router as business_support_router
        api_router.include_router(
            business_support_router, prefix="/business-support", tags=["business-support"]
        )
        print("✓ 商务支持模块加载成功")
    except Exception as e:
        print(f"✗ 商务支持模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[business-support]: {e}") from e

    # ==================== 商务支持订单 ====================
    try:
        from app.api.v1.endpoints.business_support_orders import router as business_support_orders_router
        api_router.include_router(business_support_orders_router, prefix="/business-support-orders", tags=["business-support-orders"])
        print("✓ 商务支持订单模块加载成功")
    except Exception as e:
        print(f"✗ 商务支持订单模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[business-support-orders]: {e}") from e

    # ==================== 文化墙 ====================
    try:
        from app.api.v1.endpoints.culture_wall import router as culture_wall_router
        api_router.include_router(culture_wall_router, prefix="/culture-wall", tags=["culture-wall"])
        print("✓ 文化墙模块加载成功")
    except Exception as e:
        print(f"✗ 文化墙模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[culture-wall]: {e}") from e

    # ==================== 数据导入导出 ====================
    try:
        from app.api.v1.endpoints.data_import_export import router as data_import_export_router
        api_router.include_router(data_import_export_router, prefix="/data-import-export", tags=["data-import-export"])
        print("✓ 数据导入导出模块加载成功")
    except Exception as e:
        print(f"✗ 数据导入导出模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[data-import-export]: {e}") from e

    # ==================== 部门管理 ====================
    try:
        from app.api.v1.endpoints.departments import router as departments_router
        api_router.include_router(departments_router, prefix="/departments", tags=["departments"])
        print("✓ 部门管理模块加载成功")
    except Exception as e:
        print(f"✗ 部门管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[departments]: {e}") from e

    # ==================== 成套检查 ====================
    try:
        # 2026-07-03 去重：kit_check 包内路由自带 /kit-check 前缀，此前挂载又加 prefix 导致真实现
        # 全部落在 /kit-check/kit-check/* 不可达，自然路径被硬编码演示数据的 compat 占用。
        # 现挂载去前缀让真实现（真DB查询+齐套率计算）上位，演示 compat 下线。
        from app.api.v1.endpoints.kit_check import router as kit_check_router
        api_router.include_router(kit_check_router, tags=["kit-check"])
        print("✓ 成套检查模块加载成功")
    except Exception as e:
        print(f"✗ 成套检查模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[kit-check]: {e}") from e

    # ==================== 管理节奏 ====================
    try:
        from app.api.v1.endpoints.management_rhythm_compat import router as management_rhythm_compat_router
        from app.api.v1.endpoints.management_rhythm import router as management_rhythm_router
        api_router.include_router(management_rhythm_compat_router, prefix="/management-rhythm", tags=["management-rhythm"])
        api_router.include_router(management_rhythm_router, prefix="/management-rhythm", tags=["management-rhythm"])
        print("✓ 管理节奏模块加载成功")
    except Exception as e:
        print(f"✗ 管理节奏模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[management-rhythm]: {e}") from e

    # ==================== 物料需求 ====================
    try:
        from app.api.v1.endpoints.material_demands import router as material_demands_router
        api_router.include_router(material_demands_router, prefix="/material-demands", tags=["material-demands"])
        print("✓ 物料需求模块加载成功")
    except Exception as e:
        print(f"✗ 物料需求模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[material-demands]: {e}") from e

    # ==================== 我的 ====================
    try:
        from app.api.v1.endpoints.my import router as my_router
        api_router.include_router(my_router, prefix="/my", tags=["my"])
        print("✓ 我的模块加载成功")
    except Exception as e:
        print(f"✗ 我的模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[my]: {e}") from e

    # ==================== 分析 ====================
    try:
        from app.api.v1.endpoints.analytics import router as analytics_router
        api_router.include_router(analytics_router, prefix="/analytics", tags=["analytics"])
        print("✓ 分析模块加载成功")
    except Exception as e:
        print(f"✗ 分析模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[analytics]: {e}") from e

    # ==================== 踩坑记录 ====================
    try:
        from app.api.v1.endpoints.pitfalls import router as pitfalls_router
        api_router.include_router(pitfalls_router, prefix="/pitfalls", tags=["pitfalls"])
        print("✓ 踩坑记录模块加载成功")
    except Exception as e:
        print(f"✗ 踩坑记录模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[pitfalls]: {e}") from e

    # ==================== 预售分析 ====================
    try:
        from app.modules.presale.api.presale_analytics import router as presale_analytics_router
        # 2026-07-03 去重：原同时挂 /presale-analytics 与 /presales 两前缀；前端与契约测试均用
        # /presales，故保留 /presales、去掉无消费方的 /presale-analytics
        api_router.include_router(presale_analytics_router, prefix="/presales", tags=["presales"], dependencies=[Depends(require_module("presale"))])
        print("✓ 预售分析模块加载成功")
    except Exception as e:
        print(f"✗ 预售分析模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[presale-analytics]: {e}") from e

    # ==================== 项目评审 ====================
    try:
        from app.api.v1.endpoints.project_review import router as project_review_router
        api_router.include_router(project_review_router, prefix="/project-reviews", tags=["project-reviews"])
        print("✓ 项目评审模块加载成功")
    except Exception as e:
        print(f"✗ 项目评审模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-reviews]: {e}") from e

    # ==================== 服务工单 ====================
    try:
        from app.api.v1.endpoints.service import router as service_router
        # 2026-07-03：客服包原裸挂顶层，喷出 /tickets、/records、/statistics 等通用命名空间
        # 极易撞车；对齐 api_lazy 的既有设计意图，统一挂 /service 前缀
        api_router.include_router(service_router, prefix="/service", tags=["service"])
        print("✓ 服务工单模块加载成功")
    except Exception as e:
        print(f"✗ 服务工单模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[service]: {e}") from e

    # ==================== 售后服务 ====================
    try:
        from app.api.v1.endpoints.after_sales import router as after_sales_router
        api_router.include_router(after_sales_router, prefix="/after-sales", tags=["after-sales"])
        print("✓ 售后服务模块加载成功")
    except Exception as e:
        print(f"✗ 售后服务模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[after-sales]: {e}") from e

    # ==================== 质保边界与售后备件盈利 ====================
    try:
        from app.api.v1.endpoints.warranty_spare_parts import (
            router as warranty_spare_parts_router,
        )
        api_router.include_router(warranty_spare_parts_router)
        print("✓ 质保边界与售后备件盈利模块加载成功")
    except Exception as e:
        print(f"✗ 质保边界与售后备件盈利模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[warranty-spare-parts]: {e}") from e

    # ==================== SLA ====================
    try:
        from app.api.v1.endpoints.sla import router as sla_router
        api_router.include_router(sla_router, prefix="/sla", tags=["sla"])
        print("✓ SLA模块加载成功")
    except Exception as e:
        print(f"✗ SLA模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sla]: {e}") from e

    # ==================== 方案学分 ====================
    try:
        from app.modules.presale.api.solution_credits import router as solution_credits_router
        api_router.include_router(solution_credits_router, prefix="/solution-credits", tags=["solution-credits"], dependencies=[Depends(require_module("presale"))])
        print("✓ 方案学分模块加载成功")
    except Exception as e:
        print(f"✗ 方案学分模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[solution-credits]: {e}") from e

    # ==================== 标准成本 ====================
    try:
        from app.api.v1.endpoints.standard_costs import router as standard_costs_router
        api_router.include_router(standard_costs_router, prefix="/standard-costs", tags=["standard-costs"])
        print("✓ 标准成本模块加载成功")
    except Exception as e:
        print(f"✗ 标准成本模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[standard-costs]: {e}") from e

    # ==================== 技术规格 ====================
    try:
        from app.api.v1.endpoints.technical_spec import router as technical_spec_router
        api_router.include_router(technical_spec_router, prefix="/technical-spec", tags=["technical-spec"])
        api_router.include_router(technical_spec_router, prefix="/technical-specs", tags=["technical-specs"])
        print("✓ 技术规格模块加载成功")
    except Exception as e:
        print(f"✗ 技术规格模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[technical-specs]: {e}") from e

    # ==================== 账号解锁 ====================
    try:
        from app.api.v1.endpoints.account_unlock import router as account_unlock_router
        api_router.include_router(account_unlock_router, prefix="/account-unlock", tags=["account-unlock"])
        print("✓ 账号解锁模块加载成功")
    except Exception as e:
        print(f"✗ 账号解锁模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[account-unlock]: {e}") from e

    # ==================== 审计日志 ====================
    try:
        from app.api.v1.endpoints.audits import router as audits_router
        api_router.include_router(audits_router, prefix="/audits", tags=["audits"])
        print("✓ 审计日志模块加载成功")
    except Exception as e:
        print(f"✗ 审计日志模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[audits]: {e}") from e

    # ==================== 备份 ====================
    try:
        from app.api.v1.endpoints.backup import router as backup_router
        api_router.include_router(backup_router, prefix="/backup", tags=["backup"])
        print("✓ 备份模块加载成功")
    except Exception as e:
        print(f"✗ 备份模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[backup]: {e}") from e

    # ==================== 项目变更影响 ====================
    try:
        from app.api.v1.endpoints.projects.change_impact import router as project_change_impact_router
        api_router.include_router(project_change_impact_router, prefix="", tags=["project-change-impact"])
        print("✓ 项目变更影响模块加载成功")
    except Exception as e:
        print(f"✗ 项目变更影响模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-change-impact]: {e}") from e

    # ==================== 文化墙配置 ====================
    try:
        from app.api.v1.endpoints.culture_wall_config import router as culture_wall_config_router
        api_router.include_router(culture_wall_config_router, prefix="/culture-wall-config", tags=["culture-wall-config"])
        print("✓ 文化墙配置模块加载成功")
    except Exception as e:
        print(f"✗ 文化墙配置模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[culture-wall-config]: {e}") from e

    # ==================== 库存分析 ====================
    try:
        from app.api.v1.endpoints.inventory_analysis import router as inventory_analysis_router
        api_router.include_router(inventory_analysis_router, prefix="/inventory-analysis", tags=["inventory-analysis"])
        print("✓ 库存分析模块加载成功")
    except Exception as e:
        print(f"✗ 库存分析模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[inventory-analysis]: {e}") from e

    # ==================== ITR ====================
    try:
        from app.api.v1.endpoints.itr import router as itr_router
        api_router.include_router(itr_router, prefix="/itr", tags=["itr"])
        print("✓ ITR模块加载成功")
    except Exception as e:
        print(f"✗ ITR模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[itr]: {e}") from e

    # ==================== PM参与度 ====================
    try:
        from app.api.v1.endpoints.pm_involvement import router as pm_involvement_router
        api_router.include_router(pm_involvement_router, prefix="/pm-involvement", tags=["pm-involvement"])
        print("✓ PM参与度模块加载成功")
    except Exception as e:
        print(f"✗ PM参与度模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[pm-involvement]: {e}") from e

    # ==================== 预售AI需求 ====================
    try:
        from app.api.v1.endpoints.presale.ai_requirement import router as presale_ai_requirement_router
        api_router.include_router(presale_ai_requirement_router, tags=["presale-ai-requirement"])
        print("✓ 预售AI需求模块加载成功")
    except Exception as e:
        print(f"✗ 预售AI需求模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[presale-ai-requirement]: {e}") from e

    # ==================== 预售移动端（已下线） ====================
    # 2026-07-04 PRE-15: 该路由整域为演示/硬编码实现且前端零消费，停止挂载。
    # 真实移动端生产任务入口使用 /mobile/*，售前移动助手需做实时 AI/语音/估价能力后再重新设计。

    # ==================== 车间移动端辅助 ====================
    try:
        from app.api.v1.endpoints.mobile_workshop import router as mobile_workshop_router

        api_router.include_router(
            mobile_workshop_router,
            prefix="/mobile-workshop",
            tags=["mobile-workshop"],
        )
        print("✓ 车间移动端辅助模块加载成功")
    except Exception as e:
        print(f"✗ 车间移动端辅助模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[mobile-workshop]: {e}") from e

    # ==================== 项目贡献 ====================
    try:
        from app.api.v1.endpoints.project_contributions import router as project_contributions_router
        api_router.include_router(project_contributions_router, prefix="/project-contributions", tags=["project-contributions"])
        print("✓ 项目贡献模块加载成功")
    except Exception as e:
        print(f"✗ 项目贡献模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-contributions]: {e}") from e

    # ==================== 项目工作空间 ====================
    try:
        from app.api.v1.endpoints.project_workspace import router as project_workspace_router
        api_router.include_router(project_workspace_router, prefix="/project-workspace", tags=["project-workspace"])
        print("✓ 项目工作空间模块加载成功")
    except Exception as e:
        print(f"✗ 项目工作空间模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-workspace]: {e}") from e

    # ==================== 质量风险 ====================
    try:
        from app.api.v1.endpoints.quality_risk import router as quality_risk_router
        api_router.include_router(quality_risk_router, prefix="/quality-risk", tags=["quality-risk"])
        print("✓ 质量风险模块加载成功")
    except Exception as e:
        print(f"✗ 质量风险模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[quality-risk]: {e}") from e

    from app.api.v1.endpoints.payroll_cost import router as payroll_cost_router
    api_router.include_router(payroll_cost_router)
    from app.api.v1.endpoints.cost_ledger import router as cost_ledger_router
    api_router.include_router(cost_ledger_router)
    from app.api.v1.endpoints.cost_documents import router as cost_documents_router
    api_router.include_router(cost_documents_router)
    from app.api.v1.endpoints.ap_three_way_match import router as ap_three_way_match_router
    api_router.include_router(ap_three_way_match_router)
    from app.api.v1.endpoints.acceptance_compliance import (
        router as acceptance_compliance_router,
    )
    api_router.include_router(acceptance_compliance_router)
    from app.api.v1.endpoints.ai_evidence import router as ai_evidence_router
    api_router.include_router(ai_evidence_router)

    # ==================== 研发样机与报废台账 ====================
    try:
        from app.api.v1.endpoints.rd_prototype import router as rd_prototype_router
        api_router.include_router(rd_prototype_router)
        print("✓ 研发样机与报废台账模块加载成功")
    except Exception as e:
        print(f"✗ 研发样机与报废台账模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[rd-prototype-ledger]: {e}") from e


    # ==================== 集成：26 个 PR 新增模块路由 ====================
    # 长交期齐套红绿灯
    try:
        from app.api.v1.endpoints.long_lead_kit import router as long_lead_kit_router
        from app.api.v1.endpoints.long_lead_kit_actions import (
            router as long_lead_kit_actions_router,
        )
        api_router.include_router(long_lead_kit_router, tags=["long-lead-kit"])
        api_router.include_router(long_lead_kit_actions_router, tags=["long-lead-kit"])
        print("✓ 长交期齐套红绿灯模块加载成功")
    except Exception as e:
        print(f"✗ 长交期齐套红绿灯模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[long-lead-kit]: {e}") from e

    # 车间装配联调 + 装箱发运签收闭环
    try:
        from app.api.v1.endpoints.assembly_shipping import (
            router as assembly_shipping_router,
        )
        api_router.include_router(assembly_shipping_router)
        print("✓ 装配发运闭环模块加载成功")
    except Exception as e:
        print(f"✗ 装配发运闭环模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[assembly-shipping]: {e}") from e

    # 毛利成本红线看板
    try:
        from app.api.v1.endpoints.margin_cost_redline import (
            router as margin_cost_redline_router,
        )
        api_router.include_router(margin_cost_redline_router)
        print("✓ 毛利成本红线模块加载成功")
    except Exception as e:
        print(f"✗ 毛利成本红线模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[margin-cost-redline]: {e}") from e

    # 角色工作台聚合
    try:
        from app.api.v1.endpoints.role_workbench import router as role_workbench_router

        api_router.include_router(role_workbench_router)
        print("✓ 角色工作台模块加载成功")
    except Exception as e:
        print(f"✗ 角色工作台模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[role-workbench]: {e}") from e

    # IPO 审计证据包
    try:
        from app.api.v1.endpoints.ipo_audit_pack import router as ipo_audit_pack_router
        api_router.include_router(ipo_audit_pack_router, tags=["ipo-audit-pack"])
        print("✓ IPO审计证据包模块加载成功")
    except Exception as e:
        print(f"✗ IPO审计证据包模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ipo-audit-pack]: {e}") from e

    # 发行人 IPO 四大循环迎检底稿包
    try:
        from app.api.v1.endpoints.ipo_workpaper_hub import (
            router as ipo_workpaper_hub_router,
        )
        api_router.include_router(ipo_workpaper_hub_router, tags=["ipo-workpaper-hub"])
        print("✓ IPO四大循环迎检底稿模块加载成功")
    except Exception as e:
        print(f"✗ IPO四大循环迎检底稿模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ipo-workpaper-hub]: {e}") from e

    # 设计评审门禁 + BOM 发布基线
    from app.api.v1.endpoints.design_review_gate import router as design_review_gate_router
    api_router.include_router(design_review_gate_router)
    from app.api.v1.endpoints.bom_baseline import router as bom_baseline_router
    api_router.include_router(bom_baseline_router)

    # 供应商绩效与 IPO 核查
    try:
        from app.api.v1.endpoints.supplier_performance import (
            router as supplier_performance_router,
        )
        api_router.include_router(
            supplier_performance_router, tags=["supplier-performance"]
        )
        print("✓ 供应商绩效与IPO核查模块加载成功")
    except Exception as e:
        print(f"✗ 供应商绩效与IPO核查模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[supplier-performance]: {e}") from e

    # 库存账龄减值
    from app.api.v1.endpoints.inventory_aging_impairment import (
        router as inventory_aging_impairment_router,
    )
    api_router.include_router(inventory_aging_impairment_router)

    # 应收账龄计提
    from app.api.v1.endpoints.credit_aging_provision import (
        router as credit_aging_provision_router,
    )
    api_router.include_router(credit_aging_provision_router)

    # 回款风控与资金占用
    try:
        from app.api.v1.endpoints.cashflow_risk import router as cashflow_risk_router

        api_router.include_router(cashflow_risk_router)
        print("✓ 回款风控与资金占用模块加载成功")
    except Exception as e:
        print(f"✗ 回款风控与资金占用模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[cashflow-risk]: {e}") from e

    # 企业预算
    from app.api.v1.endpoints.enterprise_budget import router as enterprise_budget_router
    api_router.include_router(enterprise_budget_router)

    # 工时成本研发桥接
    from app.api.v1.endpoints.timesheet_cost_rd_bridge import (
        router as timesheet_cost_rd_bridge_router,
    )
    api_router.include_router(timesheet_cost_rd_bridge_router)

    # FAT/SAT 标准化调试点检
    try:
        from app.api.v1.endpoints.fat_sat_checklist import router as fat_sat_checklist_router
        api_router.include_router(fat_sat_checklist_router)
        print("✓ FAT/SAT调试点检模块加载成功")
    except Exception as e:
        print(f"✗ FAT/SAT调试点检模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[fat-sat-checklist]: {e}") from e

    # 设备校准与折旧分摊
    from app.api.v1.endpoints.equipment_calibration_depreciation import (
        router as equipment_calibration_depreciation_router,
    )
    api_router.include_router(equipment_calibration_depreciation_router)

    # 跨项目调拨桥接
    from app.api.v1.endpoints.cross_project_transfer_bridge import (
        router as cross_project_transfer_bridge_router,
    )
    api_router.include_router(cross_project_transfer_bridge_router)

    # 工程师产能负荷与防冲突排程闭环
    from app.api.v1.endpoints.capacity_load_loop import (
        router as capacity_load_loop_router,
    )
    api_router.include_router(capacity_load_loop_router)

    # 质量 MRB 与索赔桥接
    from app.api.v1.endpoints.quality_mrb_claim_bridge import (
        router as quality_mrb_claim_bridge_router,
    )
    api_router.include_router(quality_mrb_claim_bridge_router)

    # 研发税务辅助账
    from app.api.v1.endpoints.rd_tax_ledger import router as rd_tax_ledger_router
    api_router.include_router(rd_tax_ledger_router)

    # 销售费用合规审查
    try:
        from app.api.v1.endpoints.sales_expense_compliance import (
            router as sales_expense_compliance_router,
        )
        api_router.include_router(
            sales_expense_compliance_router, tags=["sales-expense-compliance"]
        )
        print("✓ 销售费用合规审查模块加载成功")
    except Exception as e:
        print(f"✗ 销售费用合规审查模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sales-expense-compliance]: {e}") from e

    # 合同用印门禁
    from app.api.v1.endpoints.contract_seal_guard import router as contract_seal_guard_router
    api_router.include_router(contract_seal_guard_router)

    # 采购比价公允性
    try:
        from app.api.v1.endpoints.procurement_price_fairness import (
            router as procurement_price_fairness_router,
        )
        api_router.include_router(
            procurement_price_fairness_router, tags=["procurement-price-fairness"]
        )
        print("✓ 采购比价公允性模块加载成功")
    except Exception as e:
        print(f"✗ 采购比价公允性模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[procurement-price-fairness]: {e}") from e

    # 期间关账
    from app.api.v1.endpoints.period_closing import router as period_closing_router
    api_router.include_router(period_closing_router)

    # 飞书消息通知集成
    try:
        from app.api.v1.endpoints.feishu_integration import (
            router as feishu_integration_router,
        )
        api_router.include_router(feishu_integration_router)
        print("✓ 飞书消息通知集成模块加载成功")
    except Exception as e:
        print(f"✗ 飞书消息通知集成模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[feishu-integration]: {e}") from e

    # 标准财务凭证导出（金蝶/用友/通用）
    try:
        from app.api.v1.endpoints.finance_voucher_export import (
            router as finance_voucher_export_router,
        )
        api_router.include_router(finance_voucher_export_router)
        print("✓ 标准财务凭证导出模块加载成功")
    except Exception as e:
        print(f"✗ 标准财务凭证导出模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[finance-voucher-export]: {e}") from e

    # 凭证外部证据勾稽与缺证标红
    try:
        from app.api.v1.endpoints.voucher_evidence import (
            router as voucher_evidence_router,
        )
        api_router.include_router(voucher_evidence_router)
        print("✓ 凭证外部证据勾稽模块加载成功")
    except Exception as e:
        print(f"✗ 凭证外部证据勾稽模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[voucher-evidence]: {e}") from e

    # ERP 数据接口及清洗流水线（金蝶云星空 / 用友 U9·NC）
    try:
        from app.api.v1.endpoints.erp_connector import (
            router as erp_connector_router,
        )
        api_router.include_router(erp_connector_router)
        print("✓ ERP数据接口及清洗流水线模块加载成功")
    except Exception as e:
        print(f"✗ ERP数据接口及清洗流水线模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[erp-connector]: {e}") from e

    # IPO 收入确认合规（规则引擎 / 先备货治理 / 六单穿行）
    try:
        from app.api.v1.endpoints.revenue_compliance import (
            router as revenue_compliance_router,
        )
        api_router.include_router(revenue_compliance_router)
        print("✓ IPO收入确认合规模块加载成功")
    except Exception as e:
        print(f"✗ IPO收入确认合规模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[revenue-compliance]: {e}") from e

    # 发出商品审计
    try:
        from app.api.v1.endpoints.shipped_goods_audit import (
            router as shipped_goods_audit_router,
        )
        api_router.include_router(shipped_goods_audit_router)
        print("✓ 发出商品审计模块加载成功")
    except Exception as e:
        print(f"✗ 发出商品审计模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[shipped-goods-audit]: {e}") from e

    # IPO 存货账实核查
    try:
        from app.api.v1.endpoints.ipo_inventory_compliance import (
            router as ipo_inventory_compliance_router,
        )
        api_router.include_router(ipo_inventory_compliance_router)
        print("✓ IPO存货账实核查模块加载成功")
    except Exception as e:
        print(f"✗ IPO存货账实核查模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[ipo-inventory-compliance]: {e}") from e

    # 车间物料成本桥接
    from app.api.v1.endpoints.workshop_material_cost_bridge import (
        router as workshop_material_cost_bridge_router,
    )
    api_router.include_router(workshop_material_cost_bridge_router)

    # 项目利润核算
    from app.api.v1.endpoints.project_profit_accounting import (
        router as project_profit_accounting_router,
    )
    api_router.include_router(project_profit_accounting_router)

    # 毛利瀑布穿透与终验复盘
    from app.api.v1.endpoints.margin_waterfall import (
        router as margin_waterfall_router,
    )
    api_router.include_router(margin_waterfall_router)

    # 研发成本硬隔离
    try:
        from app.api.v1.endpoints.rd_cost_isolation import router as rd_cost_isolation_router
        api_router.include_router(rd_cost_isolation_router)
        print("✓ 研发成本硬隔离模块加载成功")
    except Exception as e:
        print(f"✗ 研发成本硬隔离模块加载失败: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[rd-cost-isolation]: {e}") from e

    # 经销商/贸易 IPO 内控
    try:
        from app.api.v1.endpoints.distributor_trade_control import (
            router as distributor_trade_control_router,
        )
        api_router.include_router(
            distributor_trade_control_router,
            prefix="/distributor-trade-control",
            tags=["distributor-trade-control"],
        )
        print("✓ 经销商/贸易IPO内控模块加载成功")
    except Exception as e:
        print(f"✗ 经销商/贸易IPO内控模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[distributor-trade-control]: {e}") from e

    # ITGC 与集团合并
    from app.api.v1.endpoints.itgc_group_consolidation import (
        router as itgc_group_consolidation_router,
    )
    api_router.include_router(itgc_group_consolidation_router)

    # 固定资产全生命周期
    try:
        from app.api.v1.endpoints.fixed_asset_lifecycle import (
            router as fixed_asset_lifecycle_router,
        )
        api_router.include_router(fixed_asset_lifecycle_router)
        print("✓ 固定资产全生命周期模块加载成功")
    except Exception as e:
        print(f"✗ 固定资产全生命周期模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[fixed-asset-lifecycle]: {e}") from e

    # 关联方及关联交易管控
    from app.api.v1.endpoints.related_party_control import (
        router as related_party_control_router,
    )
    api_router.include_router(related_party_control_router)


    # ==================== 资源辅助模块 ====================
    try:
        from app.api.v1.endpoints.margin_prediction import router as margin_prediction_router
        api_router.include_router(margin_prediction_router, prefix="/margin-prediction", tags=["margin-prediction"])

        from app.api.v1.endpoints.cost_collection import router as cost_collection_router
        api_router.include_router(cost_collection_router, prefix="/cost-collection", tags=["cost-collection"])

        from app.api.v1.endpoints.quote_actual_compare import router as quote_compare_router
        api_router.include_router(quote_compare_router, prefix="/quote-compare", tags=["quote-compare"])

        from app.api.v1.endpoints.cost_variance_analysis import router as cost_variance_router
        api_router.include_router(cost_variance_router, prefix="/cost-variance", tags=["cost-variance"])

        from app.api.v1.endpoints.gantt_dependency import router as gantt_dependency_router
        api_router.include_router(gantt_dependency_router, prefix="/gantt", tags=["gantt-dependency"])

        from app.api.v1.endpoints.labor_cost_detail import router as labor_cost_router
        api_router.include_router(labor_cost_router, prefix="/labor-cost", tags=["labor-cost"])
        print("✓ 资源调度模块加载成功")
    except Exception as e:
        print(f"✗ 资源调度模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[resource-scheduling]: {e}") from e

    # ==================== 项目交付排产 ====================
    try:
        from app.api.v1.endpoints.project_delivery import router as project_delivery_router
        api_router.include_router(project_delivery_router, prefix="/project-delivery", tags=["project-delivery"])
        print("✓ 项目交付排产模块加载成功")
    except Exception as e:
        print(f"✗ 项目交付排产模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[project-delivery]: {e}") from e

    # ==================== 经验教训库 ====================
    try:
        from app.api.v1.endpoints.lessons_learned import router as lessons_router
        api_router.include_router(lessons_router, prefix="/lessons", tags=["lessons-learned"])
        print("✓ 经验教训库模块加载成功")
    except Exception as e:
        print(f"✗ 经验教训库模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[lessons]: {e}") from e

    # ==================== 销售区域 ====================
    try:
        # 去重：sales_regions 只是 sales router 的兼容 shim（fallback 到 .sales）。
        # 挂载会导致同一套销售端点在 /sales-regions/* 下重复一遍，故取消挂载（前端未调用）。
        # from app.api.v1.endpoints.sales_regions import router as sales_regions_router
        # api_router.include_router(sales_regions_router, prefix="/sales-regions", tags=["sales-regions"])
        print("✓ 销售区域模块（已并入 /sales，不再重复挂载）")
    except Exception as e:
        print(f"✗ 销售区域模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sales-regions]: {e}") from e

    # ==================== 销售目标 ====================
    try:
        # 去重：sales_targets 同为 sales router 兼容 shim，取消重复挂载（前端未调用）。
        # from app.api.v1.endpoints.sales_targets import router as sales_targets_router
        # api_router.include_router(sales_targets_router, prefix="/sales-targets", tags=["sales-targets"])
        print("✓ 销售目标模块（已并入 /sales，不再重复挂载）")
    except Exception as e:
        print(f"✗ 销售目标模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sales-targets]: {e}") from e

    # ==================== 销售团队 ====================
    try:
        # 去重：sales_teams 同为 sales router 兼容 shim，取消重复挂载（前端仅用 /sales/sales-teams）。
        # from app.api.v1.endpoints.sales_teams import router as sales_teams_router
        # api_router.include_router(sales_teams_router, prefix="/sales-teams", tags=["sales-teams"])
        print("✓ 销售团队模块（已并入 /sales，不再重复挂载）")
    except Exception as e:
        print(f"✗ 销售团队模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sales-teams]: {e}") from e

    # ==================== 租户管理 ====================
    try:
        from app.api.v1.endpoints.tenants import router as tenants_router
        api_router.include_router(tenants_router, tags=["tenants"])
        print("✓ 租户管理模块加载成功")
    except Exception as e:
        print(f"✗ 租户管理模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[tenants]: {e}") from e

    # ==================== 租户模块开通 ====================
    try:
        from app.api.v1.endpoints.tenant_modules import router as tenant_modules_router
        api_router.include_router(tenant_modules_router, tags=["tenant-modules"])
        print("✓ 租户模块开通模块加载成功")
    except Exception as e:
        print(f"✗ 租户模块开通模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[tenant-modules]: {e}") from e

    # ==================== 工时提醒 ====================
    try:
        from app.api.v1.endpoints.timesheet_reminders import router as timesheet_reminders_router
        api_router.include_router(timesheet_reminders_router, prefix="/timesheet-reminders", tags=["timesheet-reminders"])
        print("✓ 工时提醒模块加载成功")
    except Exception as e:
        print(f"✗ 工时提醒模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[timesheet-reminders]: {e}") from e

    # ==================== Dashboard ====================
    try:
        from app.api.v1.endpoints.dashboard import router as dashboard_router
        api_router.include_router(dashboard_router, prefix="/dashboard", tags=["dashboard"])
        print("✓ Dashboard模块加载成功")
    except Exception as e:
        print(f"✗ Dashboard模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[dashboard]: {e}") from e

    # ==================== 报表 ====================
    try:
        from app.api.v1.endpoints.report import router as report_router
        api_router.include_router(report_router, prefix="/report", tags=["report"])
        print("✓ 报表模块加载成功")
    except Exception as e:
        print(f"✗ 报表模块加载失败：{e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[report]: {e}") from e

    # ==================== SOD 不相容岗位分离与权限复核 ====================
    try:
        from app.api.v1.endpoints.sod_access_review import router as sod_access_review_router

        api_router.include_router(sod_access_review_router, tags=["sod-access-review"])
        print("✓ SOD权限复核模块加载成功")
    except Exception as e:
        print(f"✗ SOD权限复核模块加载失败：{e}")
        router_load_failures.append(f"sod-access-review: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[sod-access-review]: {e}") from e

    # ==================== 外部审计只读授权（券商/会计师/律师） ====================
    try:
        from app.api.v1.endpoints.external_audit import router as external_audit_router

        api_router.include_router(external_audit_router, tags=["external-audit"])
        print("✓ 外部审计授权模块加载成功")
    except Exception as e:
        print(f"✗ 外部审计授权模块加载失败：{e}")
        router_load_failures.append(f"external-audit: {e}")
        if STRICT_API_ROUTER:
            raise RuntimeError(f"关键模块加载失败[external-audit]: {e}") from e

    # ==================== Stub Endpoints (必须放最后作为fallback) ====================
    if ENABLE_STUB_ENDPOINTS:
        try:
            from app.api.v1.endpoints.stub_endpoints import router as stub_router
            api_router.include_router(stub_router, tags=["stub-未实现"])
            print("✓ Stub Endpoints加载成功（未实现API的兜底响应）")
        except Exception as e:
            print(f"✗ Stub模块加载失败：{e}")
            if STRICT_API_ROUTER:
                raise RuntimeError(f"Stub模块加载失败: {e}") from e
    else:
        print("! Stub Endpoints已禁用（ENABLE_STUB_ENDPOINTS=false）")

    if router_load_failures:
        print(f"\n⚠ 路由加载失败汇总（{len(router_load_failures)}项）:")
        for item in router_load_failures:
            print(f"  - {item}")
    else:
        print("\n✓ 路由加载失败汇总：0项")

    print(f"✓ API路由加载完成，共 {len(api_router.routes)} 个路由")
    return api_router

# 创建全局API路由实例
print("[DEBUG] app/api/v1/api.py: 准备调用 create_api_router()")
api_router = create_api_router()
print(f"[DEBUG] app/api/v1/api.py: 成功创建api_router，路由数={len(api_router.routes)}")
