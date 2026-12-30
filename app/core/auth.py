# -*- coding: utf-8 -*-
"""
认证模块 - 密码、Token、用户获取
"""

import logging
import secrets
from datetime import datetime, timedelta, timezone
from threading import Lock
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from ..dependencies import get_db  # Moved to break circular import
from ..common.context import set_audit_context
from ..models.user import User
from ..utils.redis_client import get_redis_client
from .config import settings
from .permission_codes import canonicalize_permission_code, canonicalize_permission_codes

logger = logging.getLogger(__name__)

# 密码加密上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2配置
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login")

# Token 黑名单（优先使用Redis，不可用时降级到内存存储）
_token_blacklist = set()  # 内存黑名单（降级方案）
_token_blacklist_lock = Lock()

__all__ = [
    "pwd_context",
    "oauth2_scheme",
    "verify_password",
    "get_password_hash",
    "create_access_token",
    "create_refresh_token",
    "create_token_pair",
    "verify_refresh_token",
    "verify_token_and_get_user",
    "get_current_user",
    "get_current_active_user",
    "get_current_active_superuser",
    "is_system_admin",
    "is_superuser",
    "validate_user_tenant_consistency",
    "check_permission",
    "require_permission",
    "revoke_token",
    "revoke_token_jti",
    "is_token_revoked",
    "extract_jti_from_token",
]


def is_superuser(user: User) -> bool:
    """
    判断用户是否为超级管理员
    
    超级管理员必须同时满足：
    1. is_superuser = True
    2. tenant_id IS NULL
    
    这是统一的超级管理员判断标准，避免使用 tenant_id is None 单独判断。
    
    Args:
        user: 用户对象
        
    Returns:
        bool: 是否为超级管理员
        
    Example:
        >>> if is_superuser(current_user):
        >>>     # 超级管理员可以访问所有资源
        >>>     pass
    """
    return getattr(user, "is_superuser", False) and getattr(user, "tenant_id", 0) is None


def validate_user_tenant_consistency(user: User) -> None:
    """
    验证用户租户数据一致性
    
    确保用户数据符合以下规则：
    1. 超级管理员：is_superuser=True 且 tenant_id IS NULL
    2. 租户用户：is_superuser=False 且 tenant_id IS NOT NULL
    
    Args:
        user: 用户对象
        
    Raises:
        ValueError: 当用户数据不一致时抛出异常
        
    Example:
        >>> validate_user_tenant_consistency(user)  # 验证通过
        >>> # 或抛出 ValueError
    """
    user_is_superuser = getattr(user, "is_superuser", False)
    user_tenant_id = getattr(user, "tenant_id", 0)
    user_id = getattr(user, "id", "unknown")
    
    # 超级管理员必须 tenant_id 为 None
    if user_is_superuser and user_tenant_id is not None:
        raise ValueError(
            f"Invalid superuser data: user_id={user_id} has is_superuser=True "
            f"but tenant_id={user_tenant_id} (should be NULL)"
        )
    
    # 非超级管理员必须有 tenant_id
    if not user_is_superuser and user_tenant_id is None:
        raise ValueError(
            f"Invalid tenant user data: user_id={user_id} has is_superuser=False "
            f"but tenant_id is NULL (should have a valid tenant_id)"
        )


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """验证密码 (直接使用 bcrypt，绕过 passlib 兼容性问题)"""
    import bcrypt
    password_bytes = plain_password.encode('utf-8')[:72]
    return bcrypt.checkpw(password_bytes, hashed_password.encode('utf-8'))


def get_password_hash(password: str) -> str:
    """生成密码哈希 (直接使用 bcrypt，绕过 passlib 兼容性问题)"""
    import bcrypt
    password_bytes = password.encode('utf-8')[:72]
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode('utf-8')


def create_access_token(
    data: dict, 
    expires_delta: Optional[timedelta] = None,
    jti: Optional[str] = None,
) -> str:
    """
    创建访问令牌
    
    Args:
        data: 要编码的数据
        expires_delta: 过期时间增量
        jti: JWT ID（可选，用于会话管理）
    
    Returns:
        JWT token字符串
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    if not jti:
        jti = secrets.token_hex(16)
    
    to_encode.update(
        {
            "exp": expire,
            "iat": now,
            "jti": jti,
            "token_type": "access",
        }
    )
    encoded_jwt = jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )
    return encoded_jwt


def create_refresh_token(
    data: dict,
    expires_delta: Optional[timedelta] = None,
    jti: Optional[str] = None,
) -> str:
    """
    创建刷新令牌
    
    Refresh Token有效期更长，用于获取新的Access Token
    
    Args:
        data: 要编码的数据
        expires_delta: 过期时间增量（默认7天）
        jti: JWT ID（可选，用于会话管理）
    
    Returns:
        JWT refresh token字符串
    """
    to_encode = data.copy()
    now = datetime.now(timezone.utc)
    
    if expires_delta:
        expire = now + expires_delta
    else:
        # 默认7天有效期
        expire = now + timedelta(days=7)
    
    if not jti:
        jti = secrets.token_hex(16)
    
    to_encode.update(
        {
            "exp": expire,
            "iat": now,
            "jti": jti,
            "token_type": "refresh",
        }
    )
    
    encoded_jwt = jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )
    return encoded_jwt


def create_token_pair(
    data: dict,
    access_expires: Optional[timedelta] = None,
    refresh_expires: Optional[timedelta] = None,
) -> tuple[str, str, str, str]:
    """
    创建Access Token和Refresh Token对
    
    Args:
        data: 要编码的数据（通常包含用户ID）
        access_expires: Access Token过期时间
        refresh_expires: Refresh Token过期时间
    
    Returns:
        (access_token, refresh_token, access_jti, refresh_jti)
    """
    # 生成唯一的JTI
    access_jti = secrets.token_hex(16)
    refresh_jti = secrets.token_hex(16)
    
    # 创建tokens
    access_token = create_access_token(
        data=data,
        expires_delta=access_expires,
        jti=access_jti,
    )
    
    refresh_token = create_refresh_token(
        data=data,
        expires_delta=refresh_expires,
        jti=refresh_jti,
    )
    
    return access_token, refresh_token, access_jti, refresh_jti


def verify_refresh_token(refresh_token: str) -> Optional[dict]:
    """
    验证Refresh Token
    
    Args:
        refresh_token: 要验证的refresh token
    
    Returns:
        解码后的payload，验证失败返回None
    """
    try:
        # 检查是否在黑名单中
        if is_token_revoked(refresh_token):
            logger.warning("Refresh token已被撤销")
            return None
        
        # 解码token
        payload = jwt.decode(
            refresh_token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM]
        )
        
        # 验证token类型
        if payload.get("token_type") != "refresh":
            logger.warning("Token类型错误，期望refresh token")
            return None
        
        return payload
    
    except JWTError as e:
        logger.warning(f"Refresh token验证失败: {e}")
        return None


def extract_jti_from_token(token: str) -> Optional[str]:
    """
    从token中提取JTI（不验证token有效性）
    
    Args:
        token: JWT token字符串
    
    Returns:
        JTI字符串或None
    """
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": False}
        )
        return payload.get("jti")
    except JWTError:
        return None


def _memory_blacklist_jti_key(jti: str) -> str:
    """内存黑名单中用于表示JTI撤销状态的键格式。"""
    return f"jti:{jti}"


def _ensure_persistent_blacklist_table(conn) -> None:
    from sqlalchemy import text

    # PostgreSQL 没有 DATETIME 类型
    time_type = "TIMESTAMP" if conn.dialect.name == "postgresql" else "DATETIME"
    conn.execute(
        text(
            f"""
            CREATE TABLE IF NOT EXISTS jwt_token_blacklist (
                jti VARCHAR(128) PRIMARY KEY,
                expires_at {time_type} NOT NULL,
                revoked_at {time_type} NOT NULL
            )
            """
        )
    )
    conn.execute(
        text(
            """
            CREATE INDEX IF NOT EXISTS idx_jwt_token_blacklist_expires
            ON jwt_token_blacklist(expires_at)
            """
        )
    )


def _persist_blacklisted_jti(jti: str, ttl_seconds: int) -> bool:
    """将撤销的JTI写入应用数据库，作为Redis不可用时的跨进程兜底。"""
    try:
        from sqlalchemy import text

        from app.models.base import get_engine

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        expires_at = now + timedelta(seconds=ttl_seconds)
        engine = get_engine()
        with engine.begin() as conn:
            _ensure_persistent_blacklist_table(conn)
            conn.execute(
                text("DELETE FROM jwt_token_blacklist WHERE expires_at <= :now"),
                {"now": now},
            )
            conn.execute(
                text("DELETE FROM jwt_token_blacklist WHERE jti = :jti"),
                {"jti": jti},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO jwt_token_blacklist (jti, expires_at, revoked_at)
                    VALUES (:jti, :expires_at, :revoked_at)
                    """
                ),
                {"jti": jti, "expires_at": expires_at, "revoked_at": now},
            )
        return True
    except Exception as e:
        logger.warning(f"写入数据库Token黑名单失败，保留内存兜底: {e}")
        return False


def _is_jti_revoked_in_database(jti: str) -> bool:
    """检查数据库兜底黑名单。"""
    try:
        from sqlalchemy import text

        from app.models.base import get_engine

        now = datetime.now(timezone.utc).replace(tzinfo=None)
        engine = get_engine()
        with engine.begin() as conn:
            _ensure_persistent_blacklist_table(conn)
            row = conn.execute(
                text(
                    """
                    SELECT 1
                    FROM jwt_token_blacklist
                    WHERE jti = :jti AND expires_at > :now
                    LIMIT 1
                    """
                ),
                {"jti": jti, "now": now},
            ).first()
        return row is not None
    except Exception as e:
        logger.warning(f"查询数据库Token黑名单失败，降级到内存检查: {e}")
        return False


def revoke_token_jti(jti: Optional[str], ttl_seconds: Optional[int] = None) -> bool:
    """
    按JTI撤销Token。

    Args:
        jti: JWT ID
        ttl_seconds: 过期时间（秒）

    Returns:
        bool: True表示已写入跨进程存储，False表示仅降级写入内存
    """
    if not jti:
        return False

    ttl = max(int(ttl_seconds or settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60), 60)
    redis_key = f"jwt:blacklist:{jti}"

    redis_client = get_redis_client()
    if redis_client:
        try:
            redis_client.setex(redis_key, ttl, "1")
            logger.debug(f"JTI已加入Redis黑名单: {jti[:8]}...")
            return True
        except Exception as e:
            logger.warning(f"写入Redis黑名单失败，降级到内存: {e}")

    with _token_blacklist_lock:
        _token_blacklist.add(_memory_blacklist_jti_key(jti))

    return _persist_blacklisted_jti(jti, ttl)


def revoke_token(token: Optional[str]) -> None:
    """
    将 Token 加入黑名单

    优先使用Redis存储，如果Redis不可用则使用内存存储。
    使用JTI (JWT ID) 作为黑名单键，并设置与token相同的过期时间。
    """
    if not token:
        return

    try:
        # 尝试从token中提取JTI和过期时间
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": False},
        )
        jti = payload.get("jti")
        exp = payload.get("exp")

        if not jti:
            # 如果没有JTI，使用整个token的哈希值
            import hashlib

            jti = hashlib.sha256(token.encode()).hexdigest()

        # 计算剩余过期时间（秒）
        if exp:
            now = datetime.now(timezone.utc).timestamp()
            ttl = max(int(exp - now), 60)  # 至少保留60秒
        else:
            ttl = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60

        stored_persistent = revoke_token_jti(jti, ttl_seconds=ttl)
        with _token_blacklist_lock:
            _token_blacklist.add(token)
            if not stored_persistent:
                logger.debug("Token已加入内存黑名单（降级模式）")
    except JWTError as e:
        logger.warning(f"无法解析token，尝试按JTI撤销: {e}")
        # 兼容误传JTI的调用（例如直接传 access_token_jti）
        if isinstance(token, str) and "." not in token:
            revoke_token_jti(token)
        with _token_blacklist_lock:
            _token_blacklist.add(token)


def is_token_revoked(token: Optional[str]) -> bool:
    """
    判断 Token 是否已撤销

    优先检查Redis，如果Redis不可用则检查内存黑名单。
    """
    if not token:
        return False

    try:
        # 尝试从token中提取JTI
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            options={"verify_exp": False},
        )
        jti = payload.get("jti")

        if not jti:
            # 如果没有JTI，使用整个token的哈希值
            import hashlib

            jti = hashlib.sha256(token.encode()).hexdigest()

        # 优先检查Redis
        redis_client = get_redis_client()
        if redis_client:
            try:
                if redis_client.exists(f"jwt:blacklist:{jti}"):
                    return True
            except Exception as e:
                logger.warning(f"Redis查询失败，降级到内存检查: {e}")

        if _is_jti_revoked_in_database(jti):
            return True

        # 降级到内存检查（同时兼容按token和按jti的撤销）
        with _token_blacklist_lock:
            return (
                token in _token_blacklist
                or _memory_blacklist_jti_key(jti) in _token_blacklist
            )
    except JWTError:
        # token可能本身就是jti（例如内部调用误传jti）
        redis_client = get_redis_client()
        if redis_client:
            try:
                if redis_client.exists(f"jwt:blacklist:{token}"):
                    return True
            except Exception:
                pass

        token_str = str(token)
        if _is_jti_revoked_in_database(token_str):
            return True

        with _token_blacklist_lock:
            return (
                token in _token_blacklist
                or token_str in _token_blacklist
                or _memory_blacklist_jti_key(token_str) in _token_blacklist
            )


def _ensure_access_session_active(db: Session, token_jti: Optional[str]) -> None:
    """
    校验access token对应会话是否仍处于活跃状态。

    说明：
    - 找到会话且已失效 -> 拒绝访问（登出/强制下线后立即生效）
    - 找不到会话 -> 兼容历史token，允许继续（避免会话写入异常导致全量登录失效）
    """
    if not token_jti:
        return

    try:
        from app.services.session_service import SessionService

        session = SessionService.get_session_by_jti(db, token_jti, token_type="access")
        if session and not session.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="会话已失效，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"会话状态校验失败，降级放行: {e}")


def _ensure_user_access_allowed(user: User, token_iat: Optional[object] = None) -> None:
    """统一校验账号启用状态与令牌吊销时间（离职/停用后旧 JWT 立即失效）。"""
    if not getattr(user, "is_active", True):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户已被禁用",
            headers={"WWW-Authenticate": "Bearer"},
        )

    revoked_at = getattr(user, "token_revoked_at", None)
    if revoked_at is None or token_iat is None:
        return

    try:
        if isinstance(token_iat, (int, float)):
            iat_dt = datetime.fromtimestamp(float(token_iat), tz=timezone.utc).replace(
                tzinfo=None
            )
        elif isinstance(token_iat, datetime):
            iat_dt = (
                token_iat.astimezone(timezone.utc).replace(tzinfo=None)
                if token_iat.tzinfo
                else token_iat
            )
        else:
            return

        revoked_cmp = (
            revoked_at.astimezone(timezone.utc).replace(tzinfo=None)
            if getattr(revoked_at, "tzinfo", None)
            else revoked_at
        )
        if iat_dt < revoked_cmp:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token已吊销，请重新登录",
                headers={"WWW-Authenticate": "Bearer"},
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("token_revoked_at 校验失败，拒绝访问: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token已吊销，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


async def verify_token_and_get_user(token: str, db: Session) -> User:
    """
    验证Token并获取用户（供中间件使用，不使用Depends）
    
    Args:
        token: JWT token字符串
        db: 数据库会话
    
    Returns:
        User对象
    
    Raises:
        HTTPException: 认证失败时抛出
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的认证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )

    logger.debug(f"中间件验证token，长度: {len(token) if token else 0}")
    
    if is_token_revoked(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token已失效，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    token_iat = None
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id_str = payload.get("sub")
        token_jti = payload.get("jti")
        token_iat = payload.get("iat")
        if user_id_str is None:
            raise credentials_exception
        
        try:
            user_id = int(user_id_str)
        except (ValueError, TypeError):
            raise credentials_exception

        _ensure_access_session_active(db, token_jti)
    except JWTError as e:
        logger.warning(f"JWT解析失败: {e}")
        raise credentials_exception

    try:
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            logger.warning(f"用户不存在: user_id={user_id}")
            raise credentials_exception

        _ensure_user_access_allowed(user, token_iat)

        # 设置审计上下文
        set_audit_context(operator_id=user.id, tenant_id=user.tenant_id)
        
        logger.debug(f"中间件认证成功: user_id={user.id}, username={user.username}")
        return user
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询用户失败: {e}", exc_info=True)
        raise credentials_exception


async def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:
    """获取当前用户"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="无效的认证凭据",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # 调试日志（生产环境建议禁用DEBUG级别）
    logger.debug(f"收到认证请求，token长度: {len(token) if token else 0}")
    if is_token_revoked(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token已失效，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token_iat = None
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
        )
        user_id_str = payload.get("sub")
        token_jti = payload.get("jti")
        token_iat = payload.get("iat")
        if user_id_str is None:
            raise credentials_exception
        # sub字段是字符串，需要转换为整数
        try:
            user_id = int(user_id_str)
        except (ValueError, TypeError):
            raise credentials_exception

        _ensure_access_session_active(db, token_jti)
    except JWTError:
        raise credentials_exception

    try:
        # 查询用户（User.roles 是 lazy="dynamic"，不需要预加载）
        user = db.query(User).filter(User.id == user_id).first()
        if user is None:
            raise credentials_exception

        _ensure_user_access_allowed(user, token_iat)

        # 将操作人ID和租户ID设置到上下文中，用于审计日志和数据隔离
        set_audit_context(operator_id=user.id, tenant_id=user.tenant_id)

        return user
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"ORM查询用户失败: {e}", exc_info=True)
        # 如果是因为其他模型关系错误，尝试使用SQL查询
        try:
            from sqlalchemy import text

            result = db.execute(
                text(
                    "SELECT id, username, is_active, is_superuser, tenant_id FROM users WHERE id = :user_id"
                ),
                {"user_id": user_id},
            )
            user_row = result.fetchone()
            if user_row:
                # 检查查询结果是否包含 tenant_id（无法确定租户ID则认证失败）
                if hasattr(user_row, "_mapping"):
                    row_map = user_row._mapping
                    if "tenant_id" not in row_map and len(user_row) < 5:
                        logger.error("SQL查询用户结果缺少tenant_id，拒绝认证")
                        raise credentials_exception
                    user_id_val = row_map.get("id", user_row[0])
                    username_val = row_map.get("username", user_row[1])
                    is_active_val = row_map.get("is_active", user_row[2])
                    is_superuser_val = row_map.get("is_superuser", user_row[3] if len(user_row) > 3 else False)
                    tenant_id_val = row_map.get("tenant_id") if "tenant_id" in row_map else user_row[4]
                else:
                    if len(user_row) < 5:
                        logger.error("SQL查询用户结果缺少tenant_id，拒绝认证")
                        raise credentials_exception
                    user_id_val = user_row[0]
                    username_val = user_row[1]
                    is_active_val = user_row[2]
                    is_superuser_val = user_row[3] if len(user_row) > 3 else False
                    tenant_id_val = user_row[4]

                is_superuser_bool = bool(is_superuser_val) if is_superuser_val is not None else False

                # 非超级管理员必须关联有效租户；无法确定租户ID时拒绝认证，防止绕过租户隔离
                if not is_superuser_bool and tenant_id_val is None:
                    logger.error(f"SQL查询用户缺少tenant_id且非超级管理员: user_id={user_id}，拒绝认证")
                    raise credentials_exception

                # 创建一个简单的User对象
                user = User()
                user.id = user_id_val
                user.username = username_val
                user.is_active = bool(is_active_val)
                user.is_superuser = is_superuser_bool
                user.tenant_id = tenant_id_val
                # 设置其他必需字段的默认值
                user.employee_id = 0
                user.password_hash = None  # B105: 使用 None 而不是空字符串
                user.auth_type = "password"
                user.token_revoked_at = None

                _ensure_user_access_allowed(user, token_iat)

                # 验证用户与租户数据一致性
                validate_user_tenant_consistency(user)

                # 将操作人ID和租户ID设置到上下文中，用于审计日志和数据隔离
                set_audit_context(operator_id=user.id, tenant_id=user.tenant_id)

                return user
            else:
                raise credentials_exception
        except HTTPException:
            raise
        except Exception as sql_e:
            logger.error(f"SQL查询用户也失败: {sql_e}", exc_info=True)
            raise credentials_exception


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """获取当前活跃用户"""
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户已被禁用",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return current_user


async def get_current_active_superuser(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """获取当前超级管理员用户"""
    if not (current_user.is_superuser or is_system_admin(current_user)):
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return current_user


def _load_user_permissions_from_db(
    user_id: int, db: Session, tenant_id: Optional[int] = None
) -> set:
    """从数据库加载用户权限 — 委托给统一权限引擎。

    保留此函数签名以兼容可能的直接调用方，但实现已收敛到
    permission_engine._load_permissions_from_db。
    """
    from .permission_engine import _load_permissions_from_db
    return _load_permissions_from_db(user_id, db, tenant_id)


def is_system_admin(user: User) -> bool:
    """
    判断用户是否为系统管理员角色

    仅通过数据库标志位判断，不使用硬编码角色名，防止通过创建特定角色名提权。
    检查条件：
    1. is_superuser(user) = True (统一判断：is_superuser=True AND tenant_id IS NULL)
    2. User.is_tenant_admin = True
    3. 用户拥有 is_system=True 且 role_code='ADMIN' 的系统预置角色
    """
    # 优先检查超级管理员标志位（使用统一判断函数）
    if is_superuser(user):
        return True
    
    # 检查租户管理员
    if getattr(user, "is_tenant_admin", False):
        return True

    # 仅检查系统预置的 ADMIN 角色（is_system=True），防止用户自建同名角色提权
    roles = getattr(user, "roles", None)
    if not roles:
        return False

    if hasattr(roles, "all"):
        roles = roles.all()

    for user_role in roles or []:
        role = getattr(user_role, "role", user_role)
        role_code = getattr(role, "role_code", "")
        is_system = getattr(role, "is_system", False)
        # 只有系统预置角色（is_system=True）的 ADMIN 才被认可
        if is_system and role_code == "ADMIN":
            return True

    return False


def _extract_permission_codes_from_roles(user: User) -> set[str]:
    """Best-effort ORM/对象图回退：从 user.roles 中提取权限编码。

    用于没有数据库会话时的兼容性权限判断，支持如下常见结构：
    - user.roles -> user_role.role -> role.api_permissions -> rap.permission.perm_code
    - user.roles -> role.api_permissions -> rap.permission.perm_code
    """
    roles = getattr(user, "roles", None)
    if not roles:
        return set()

    if hasattr(roles, "all"):
        roles = roles.all()

    permissions = set()
    for user_role in roles or []:
        role = getattr(user_role, "role", user_role)
        api_permissions = getattr(role, "api_permissions", None) or []
        if hasattr(api_permissions, "all"):
            api_permissions = api_permissions.all()

        for role_api_permission in api_permissions:
            permission = getattr(role_api_permission, "permission", role_api_permission)
            perm_code = getattr(permission, "perm_code", None)
            is_active = getattr(permission, "is_active", True)
            if perm_code and is_active:
                permissions.add(perm_code)

    return permissions


def check_permission(user: User, permission_code: str, db: Session = None) -> bool:
    """
    检查用户权限（带缓存，支持多租户隔离）

    快速放行：超管 / 系统管理员直接通过。
    普通用户：优先查缓存，其次查 DB；没有 DB 时回退到 user.roles 对象图。
    """
    logger.info(
        f"Checking permission: user_id={user.id}, username={user.username}, code={permission_code}, is_superuser={user.is_superuser}"
    )
    if user.is_superuser or is_system_admin(user):
        logger.info(f"Permission GRANTED (superuser/admin): user_id={user.id}")
        return True

    tenant_id = getattr(user, "tenant_id", None)
    normalized_permission = canonicalize_permission_code(permission_code)

    if db is not None:
        permissions = _load_user_permissions_from_db(user.id, db, tenant_id)
        return normalized_permission in canonicalize_permission_codes(permissions)

    try:
        from app.services.permission_cache_service import get_permission_cache_service

        cache_svc = get_permission_cache_service()
        cached_permissions = cache_svc.get_user_permissions(user.id, tenant_id)
        if cached_permissions is not None:
            return normalized_permission in canonicalize_permission_codes(cached_permissions)
    except Exception as e:
        logger.warning("check_permission cache lookup failed: %s", e)

    logger.warning("check_permission: no db session for user=%s, falling back to user.roles", user.id)
    return normalized_permission in canonicalize_permission_codes(
        _extract_permission_codes_from_roles(user)
    )



def require_permission(permission_code: str):
    """
    权限检查 - 兼容两种用法:
    1. 作为装饰器: @require_permission("some:permission")
    2. 作为依赖:   Depends(require_permission("some:permission"))
    """
    import inspect
    import functools
    from fastapi import Depends as _Depends

    def _enforce_permission(current_user: "User", db: Optional[Session] = None) -> None:
        """统一权限校验，失败时抛出 403。"""
        if check_permission(current_user, permission_code, db):
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"权限不足: {permission_code}",
        )

    # When called as Depends(), FastAPI will introspect this function's signature.
    # Return a dependency function that performs real permission checks.
    def permission_dependency(
        current_user: "User" = _Depends(get_current_active_user),
        db: Session = _Depends(get_db),
    ) -> "User":
        _enforce_permission(current_user, db)
        return current_user

    # Support decorator use: @require_permission("x")
    def decorator(func):
        sig = inspect.signature(func)
        
        def _resolve_context(args, kwargs):
            bound = sig.bind_partial(*args, **kwargs)
            current_user = bound.arguments.get("current_user")
            db = bound.arguments.get("db")

            # Best-effort fallback: infer user-like object from bound args.
            if current_user is None:
                for value in bound.arguments.values():
                    if all(
                        hasattr(value, attr)
                        for attr in ("id", "username", "is_superuser")
                    ):
                        current_user = value
                        break

            if current_user is None:
                logger.error(
                    "Permission decorator misconfigured: function %s missing current_user parameter",
                    func.__name__,
                )
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="权限校验配置错误：缺少 current_user 参数",
                )
            return current_user, db

        if inspect.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs):
                current_user, db = _resolve_context(args, kwargs)
                _enforce_permission(current_user, db)
                return await func(*args, **kwargs)
            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs):
            current_user, db = _resolve_context(args, kwargs)
            _enforce_permission(current_user, db)
            return func(*args, **kwargs)

        return sync_wrapper

    # Make the returned object work as both a Depends-callable AND a decorator.
    # FastAPI calls it with keyword arguments; decorator usage calls it with a function.
    class _PermissionGuard:
        """Callable that works as Depends-dependency and as decorator."""

        def __call__(self, *args, **kwargs):
            # If called with a single callable argument (decorator use): return wrapped func
            if len(args) == 1 and callable(args[0]) and not kwargs:
                return decorator(args[0])
            # Otherwise behave as the dependency (should not be called directly)
            return permission_dependency(*args, **kwargs)

        # FastAPI inspects __call__'s signature for Depends resolution;
        # copy signature from permission_dependency so it sees (current_user) not (*args, **kwargs).
        __wrapped__ = permission_dependency

    guard = _PermissionGuard()
    # Copy the signature so FastAPI can resolve the dependency correctly
    guard.__signature__ = inspect.signature(permission_dependency)
    return guard
