# -*- coding: utf-8 -*-
"""兼容入口：跨模块流转编排服务。

实现已拆至 app.services.cross_module_flow 包，本模块仅做再导出。
"""

from app.services.cross_module_flow import (
    CrossModuleFlowService,
    get_cross_module_flow_service,
)

__all__ = ["CrossModuleFlowService", "get_cross_module_flow_service"]
