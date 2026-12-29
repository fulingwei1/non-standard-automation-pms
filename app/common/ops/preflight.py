# -*- coding: utf-8 -*-
"""生产上线安全自检。"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.common.db_migration.dialect import detect_dialect, project_root
from app.common.db_migration.engine_utils import get_upgrade_engine, resolve_database_url


CRITICAL = "CRITICAL"
WARNING = "WARNING"
PASS = "PASS"

WEAK_SECRETS = {
    "changeme",
    "secret",
    "password",
    "your-secret-key",
    "your-jwt-secret",
    "dev-secret",
    "test-secret",
    "insecure",
}

WEAK_ADMIN_PASSWORDS = {
    "admin",
    "admin123",
    "password",
    "password123",
    "123456",
    "12345678",
    "pms123",
    "admin@123",
}


@dataclass
class CheckItem:
    name: str
    level: str
    message: str
    fix: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PreflightReport:
    ok: bool
    strict: bool
    items: List[CheckItem] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ok": self.ok,
            "strict": self.strict,
            "critical_count": sum(1 for i in self.items if i.level == CRITICAL),
            "warning_count": sum(1 for i in self.items if i.level == WARNING),
            "pass_count": sum(1 for i in self.items if i.level == PASS),
            "items": [i.to_dict() for i in self.items],
        }


def _env_truthy(name: str, default: str = "") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


def _check_secret_key(items: List[CheckItem], strict: bool) -> None:
    secret = os.getenv("SECRET_KEY") or os.getenv("JWT_SECRET") or os.getenv("JWT_SECRET_KEY")
    if not secret:
        items.append(
            CheckItem(
                name="SECRET_KEY",
                level=CRITICAL if strict or not _env_truthy("DEBUG", "false") else WARNING,
                message="未设置 SECRET_KEY / JWT_SECRET",
                fix="python scripts/manage_secrets.py generate && 写入环境变量 SECRET_KEY",
            )
        )
        return
    lowered = secret.lower()
    if len(secret) < 32:
        items.append(
            CheckItem(
                name="SECRET_KEY",
                level=CRITICAL,
                message=f"SECRET_KEY 长度不足 32（当前 {len(secret)}）",
                fix="使用至少 32 字符的高熵密钥",
            )
        )
        return
    if lowered in WEAK_SECRETS or re.fullmatch(r"(.)\1{7,}", secret):
        items.append(
            CheckItem(
                name="SECRET_KEY",
                level=CRITICAL,
                message="SECRET_KEY 疑似默认/弱密钥",
                fix="重新生成高强度密钥并轮转 OLD_SECRET_KEYS",
            )
        )
        return
    items.append(CheckItem(name="SECRET_KEY", level=PASS, message="密钥长度与弱值检查通过"))


def _check_debug_cors(items: List[CheckItem]) -> None:
    debug = _env_truthy("DEBUG", "false")
    if debug:
        items.append(
            CheckItem(
                name="DEBUG",
                level=CRITICAL,
                message="DEBUG=True（生产禁止）",
                fix="设置 DEBUG=false",
            )
        )
    else:
        items.append(CheckItem(name="DEBUG", level=PASS, message="DEBUG=False"))

    cors = os.getenv("CORS_ORIGINS", "")
    if cors.strip() in {"*", "[\"*\"]", "['*']"} or "*" in [
        p.strip().strip('"').strip("'") for p in cors.strip("[]").split(",") if p.strip()
    ]:
        items.append(
            CheckItem(
                name="CORS",
                level=CRITICAL,
                message="CORS_ORIGINS 含通配符 *",
                fix="改为明确的前端 Origin 列表，如 https://pms.example.com",
            )
        )
    else:
        items.append(
            CheckItem(
                name="CORS",
                level=PASS,
                message="未检测到 CORS 通配符" if cors else "未显式设置 CORS（将使用代码默认开发列表，生产请覆盖）",
            )
        )


def _check_https_cookies(items: List[CheckItem]) -> None:
    force_https = _env_truthy("FORCE_HTTPS") or _env_truthy("HTTPS_ONLY")
    secure_cookie = _env_truthy("SECURE_COOKIE") or _env_truthy("SESSION_COOKIE_SECURE")
    if not force_https:
        items.append(
            CheckItem(
                name="HTTPS",
                level=WARNING,
                message="未设置 FORCE_HTTPS/HTTPS_ONLY",
                fix="生产反向代理终止 TLS，并设置 FORCE_HTTPS=true",
            )
        )
    else:
        items.append(CheckItem(name="HTTPS", level=PASS, message="已启用 HTTPS 强制标志"))

    if not secure_cookie:
        items.append(
            CheckItem(
                name="SecureCookie",
                level=WARNING,
                message="未设置 SECURE_COOKIE/SESSION_COOKIE_SECURE（若使用 Cookie 会话）",
                fix="设置 SECURE_COOKIE=true；纯 Bearer JWT 可保留 WARNING",
            )
        )
    else:
        items.append(CheckItem(name="SecureCookie", level=PASS, message="Secure Cookie 已启用"))


def _check_database(items: List[CheckItem], database_url: Optional[str]) -> None:
    try:
        url = resolve_database_url(database_url)
        dialect = detect_dialect(url)
        engine, _ = get_upgrade_engine(url)
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        items.append(
            CheckItem(
                name="DatabaseConnectivity",
                level=PASS,
                message=f"数据库连通（dialect={dialect}）",
            )
        )
        from app.common.db_migration.verify import verify_schema

        report = verify_schema(engine)
        if report.ok:
            items.append(
                CheckItem(
                    name="SchemaVerify",
                    level=PASS,
                    message=f"结构校验通过（表 {report.db_table_count}）",
                )
            )
        else:
            items.append(
                CheckItem(
                    name="SchemaVerify",
                    level=CRITICAL,
                    message=(
                        f"缺表 {len(report.missing_tables)} / "
                        f"缺列表 {len(report.missing_columns)}"
                    ),
                    fix="python scripts/db_upgrade.py && python scripts/verify_db_schema.py",
                )
            )
        engine.dispose()
    except Exception as exc:
        items.append(
            CheckItem(
                name="DatabaseConnectivity",
                level=CRITICAL,
                message=f"数据库检查失败: {exc}",
                fix="检查 DATABASE_URL / SQLITE_DB_PATH 与网络连通性",
            )
        )


def _check_admin_password(items: List[CheckItem], database_url: Optional[str]) -> None:
    """检测默认管理员是否仍使用弱口令（通过环境变量提示或登录哈希对照）。"""
    admin_user = os.getenv("ADMIN_USERNAME", "admin")
    candidate = os.getenv("ADMIN_PASSWORD")
    if candidate and candidate.lower() in WEAK_ADMIN_PASSWORDS:
        items.append(
            CheckItem(
                name="AdminPassword",
                level=CRITICAL,
                message=f"环境变量 ADMIN_PASSWORD 为弱口令（用户 {admin_user}）",
                fix="更换强密码并 python scripts/init_production_baseline.py --force-password-change",
            )
        )
        return

    try:
        from app.core import security
        from app.models.base import get_db_session
        from app.models.user import User

        url = resolve_database_url(database_url)
        get_upgrade_engine(url)
        with get_db_session() as db:
            user = db.query(User).filter(User.username == admin_user).first()
            if not user:
                items.append(
                    CheckItem(
                        name="AdminPassword",
                        level=WARNING,
                        message=f"未找到管理员账号 {admin_user}",
                        fix="python scripts/init_production_baseline.py",
                    )
                )
                return
            weak_hit = False
            for pwd in WEAK_ADMIN_PASSWORDS:
                if security.verify_password(pwd, user.password_hash):
                    weak_hit = True
                    break
            must_change = bool(getattr(user, "must_change_password", False))
            if weak_hit:
                items.append(
                    CheckItem(
                        name="AdminPassword",
                        level=CRITICAL,
                        message=f"管理员 {admin_user} 仍使用弱口令",
                        fix="立即改密，并启用 must_change_password",
                    )
                )
            elif must_change:
                items.append(
                    CheckItem(
                        name="AdminPassword",
                        level=WARNING,
                        message=f"管理员 {admin_user} 标记为首次登录强制改密",
                        fix="首次登录后完成改密即可消除",
                    )
                )
            else:
                items.append(
                    CheckItem(
                        name="AdminPassword",
                        level=PASS,
                        message=f"管理员 {admin_user} 未命中弱口令字典",
                    )
                )
    except Exception as exc:
        items.append(
            CheckItem(
                name="AdminPassword",
                level=WARNING,
                message=f"无法检测管理员口令: {exc}",
                fix="确认数据库已初始化后再跑自检",
            )
        )


def _check_directory_perms(items: List[CheckItem]) -> None:
    root = project_root()
    critical_paths = [
        root / "data",
        root / "data" / "backups",
        root / ".env",
        root / "secrets",
    ]
    for path in critical_paths:
        if not path.exists():
            continue
        mode = path.stat().st_mode
        if path.is_file() and (mode & (stat.S_IROTH | stat.S_IWOTH)):
            items.append(
                CheckItem(
                    name=f"Perms:{path.name}",
                    level=CRITICAL,
                    message=f"{path} 对其他用户可读/写",
                    fix=f"chmod 600 {path}",
                )
            )
        elif path.is_dir() and (mode & stat.S_IWOTH):
            items.append(
                CheckItem(
                    name=f"Perms:{path.name}",
                    level=WARNING,
                    message=f"{path} 对其他用户可写",
                    fix=f"chmod 750 {path}",
                )
            )
    items.append(
        CheckItem(
            name="DirectoryPerms",
            level=PASS,
            message="关键路径权限抽查完成（无额外 CRITICAL）"
            if not any(i.name.startswith("Perms:") and i.level == CRITICAL for i in items)
            else "见上方权限项",
        )
    )


def run_preflight(
    *,
    strict: bool = False,
    database_url: Optional[str] = None,
    skip_db: bool = False,
) -> PreflightReport:
    items: List[CheckItem] = []
    _check_secret_key(items, strict=strict)
    _check_debug_cors(items)
    _check_https_cookies(items)
    if not skip_db:
        _check_database(items, database_url)
        _check_admin_password(items, database_url)
    _check_directory_perms(items)

    has_critical = any(i.level == CRITICAL for i in items)
    ok = not has_critical if strict else True
    # 非 strict 也返回 ok=False 当存在 CRITICAL，便于报告；退出码由脚本决定
    if not strict:
        ok = not has_critical
    return PreflightReport(ok=ok, strict=strict, items=items)
