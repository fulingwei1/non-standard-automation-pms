# -*- coding: utf-8 -*-
"""
全局认证中间件 - 默认拒绝策略

实现"先关门后开窗"的安全策略：
1. 默认所有API都需要认证
2. 白名单中的路径可以公开访问
3. 验证通过后将用户信息存入 request.state
"""

import logging
from typing import List

from fastapi import HTTPException, Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

# Delayed import to avoid circular dependency
# from app.core.auth import get_current_user
from app.core.config import settings

logger = logging.getLogger(__name__)

# 与 app.services.external_audit.constants.TOKEN_PREFIX 保持一致
EXTERNAL_AUDIT_TOKEN_PREFIX = "eat_"


class GlobalAuthMiddleware(BaseHTTPMiddleware):
    """
    全局认证中间件 - 默认拒绝策略

    工作原理：
    1. 检查请求路径是否在白名单
    2. 白名单内 -> 直接放行
    3. 白名单外 -> 验证Authorization header
    4. 验证成功 -> 将用户存入request.state，继续处理
    5. 验证失败 -> 返回401
    """

    # 白名单：这些路径不需要认证
    WHITE_LIST: List[str] = [
        # 认证相关
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/2fa/login",
        # 系统接口
        "/health",
        "/api/health",
        "/api/runtime-config",
        "/metrics",
        "/",
        # API文档 - 仅在 _is_whitelisted 中通过 DEBUG 条件放行
        # "/docs",
        # "/redoc",
        # "/openapi.json",
    ]

    # 白名单前缀：以这些开头的路径都允许
    WHITE_LIST_PREFIXES: List[str] = [
        "/static/",
        "/assets/",
    ]

    async def dispatch(self, request: Request, call_next):
        """处理每个请求"""
        path = request.url.path

        # 允许 CORS 预检请求 (OPTIONS) 通过，让 CORS 中间件处理
        if request.method == "OPTIONS":
            return await call_next(request)

        # 开发环境可以通过配置临时禁用全局认证
        if hasattr(settings, "ENABLE_GLOBAL_AUTH") and not settings.ENABLE_GLOBAL_AUTH:
            logger.warning("全局认证已禁用（仅开发环境）")
            return await call_next(request)

        # 检查白名单
        if self._is_whitelisted(path):
            logger.debug(f"白名单路径: {path}")
            return await call_next(request)

        # 外部审计令牌：只读访客通道（不破坏既有 JWT / 多租户登录）
        # 仅识别带 eat_ 前缀的外部令牌，其余请求继续走原有 JWT 认证
        external_token = request.headers.get("X-External-Audit-Token")
        if isinstance(external_token, str) and external_token.strip().startswith(
            EXTERNAL_AUDIT_TOKEN_PREFIX
        ):
            from app.models.base import get_session
            from app.services.external_audit.guard import ExternalAuditGuard

            db = get_session()
            try:
                try:
                    grant = ExternalAuditGuard(db).enforce(request)
                    request.state.external_audit_grant = grant
                    request.state.external_audit_readonly = True
                    logger.debug(
                        "外部审计访问: %s %s | grant=%s",
                        request.method,
                        path,
                        getattr(grant, "grant_no", None),
                    )
                except HTTPException as e:
                    logger.warning(f"外部审计守卫拦截: {path} - {e.detail}")
                    return JSONResponse(
                        status_code=e.status_code,
                        content={
                            "code": e.status_code,
                            "message": str(e.detail),
                            "error_code": "EXTERNAL_AUDIT_FORBIDDEN",
                        },
                    )
                except Exception as e:
                    logger.error(
                        f"外部审计认证异常: {path} - {type(e).__name__}: {str(e)}",
                        exc_info=True,
                    )
                    return JSONResponse(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        content={
                            "code": 500,
                            "message": "外部审计认证服务异常",
                            "error_code": "EXTERNAL_AUDIT_AUTH_ERROR",
                            "detail": str(e) if settings.DEBUG else None,
                        },
                    )
            finally:
                db.close()
            return await call_next(request)

        # 验证Token
        # 从Authorization header获取token
        auth_header = request.headers.get("Authorization")
        if not auth_header or not auth_header.startswith("Bearer "):
            logger.warning(f"未提供认证凭据: {request.method} {path}")
            return self._unauthorized_response("未提供认证凭据", "MISSING_TOKEN")

        # 安全地提取token
        parts = auth_header.split(" ")
        if len(parts) != 2 or not parts[1]:
            logger.warning(f"认证凭据格式错误: {request.method} {path}")
            return self._unauthorized_response("认证凭据格式错误", "INVALID_TOKEN_FORMAT")

        token = parts[1]

        # 验证token并获取用户（只在认证过程捕获异常）
        # 获取数据库会话
        # Delayed import to avoid circular dependency
        from app.core.auth import verify_token_and_get_user
        from app.models.base import get_session

        db = get_session()
        try:
            try:
                user = await verify_token_and_get_user(token=token, db=db)

                # 将用户信息存入request.state供后续使用
                request.state.user = user
                request.state.user_id = user.id

                # 记录访问日志（可选）
                logger.debug(
                    f"API访问: {request.method} {path} | " f"用户: {user.username} (ID: {user.id})"
                )

            except HTTPException as e:
                logger.warning(f"认证失败: {path} - {e.detail}")
                return JSONResponse(
                    status_code=e.status_code,
                    content={
                        "code": e.status_code,
                        "message": str(e.detail),
                        "error_code": "AUTH_FAILED",
                    },
                    headers=e.headers or {},
                )
            except Exception as e:
                logger.error(f"认证服务异常: {path} - {type(e).__name__}: {str(e)}", exc_info=True)
                return JSONResponse(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    content={
                        "code": 500,
                        "message": "认证服务异常，请稍后重试",
                        "error_code": "AUTH_ERROR",
                        "detail": str(e) if settings.DEBUG else None,  # 仅在调试模式下显示详细错误
                    },
                )
        finally:
            # 确保数据库会话被关闭
            db.close()

        # 认证成功，继续处理请求（不捕获后续异常，让 FastAPI 的异常处理器处理）
        response = await call_next(request)
        return response

    def _is_whitelisted(self, path: str) -> bool:
        """
        检查路径是否在白名单中

        Args:
            path: 请求路径

        Returns:
            bool: True表示在白名单中，可以放行
        """
        # 精确匹配；兼容探针把 /health 写成 /health/
        normalized = path.rstrip("/") or "/"
        if path in self.WHITE_LIST or normalized in self.WHITE_LIST:
            return True

        # API文档路径仅在 DEBUG 模式下放行
        if settings.DEBUG and path in {"/docs", "/redoc", "/openapi.json", "/api/v1/openapi.json"}:
            return True

        # 前缀匹配
        for prefix in self.WHITE_LIST_PREFIXES:
            if path.startswith(prefix):
                return True

        return False

    @staticmethod
    def _unauthorized_response(message: str, error_code: str) -> JSONResponse:
        """
        返回401未授权响应

        Args:
            message: 错误消息
            error_code: 错误代码

        Returns:
            JSONResponse: 401响应
        """
        return JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"code": 401, "message": message, "error_code": error_code},
            headers={"WWW-Authenticate": "Bearer"},
        )


# 辅助函数：供其他模块添加白名单路径
def add_whitelist_path(path: str) -> None:
    """
    动态添加白名单路径（仅允许在应用启动阶段调用）

    Args:
        path: 要添加的路径
    """
    if not path or not path.startswith("/"):
        logger.warning(f"拒绝添加无效白名单路径: {path}")
        return
    if path not in GlobalAuthMiddleware.WHITE_LIST:
        GlobalAuthMiddleware.WHITE_LIST.append(path)
        logger.info(f"添加白名单路径: {path}")


def add_whitelist_prefix(prefix: str) -> None:
    """
    动态添加白名单前缀

    Args:
        prefix: 要添加的前缀
    """
    if prefix not in GlobalAuthMiddleware.WHITE_LIST_PREFIXES:
        GlobalAuthMiddleware.WHITE_LIST_PREFIXES.append(prefix)
        logger.info(f"添加白名单前缀: {prefix}")
