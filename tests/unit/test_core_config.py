# -*- coding: utf-8 -*-
"""
单元测试: 配置模块 (core.config)

测试内容：
- Settings 类初始化
- 环境变量加载
- 配置验证器
- 配置默认值

隔离说明：tests/conftest.py 会往 os.environ 注入 DEBUG / SQLITE_DB_PATH / REDIS_URL /
RATE_LIMIT_* 等值，仓库根目录还可能存在 .env / .env.local（CI 上没有）。为了让断言只依赖
被测代码本身，每个用例都清空环境变量并关闭 dotenv 源，用例自己显式设置需要的变量。
"""

import os
import warnings

import pytest

from app.core.config import Settings

# SECRET_KEY_MIN_LENGTH = 32，测试用密钥必须达标，否则构造 Settings 直接抛错
VALID_SECRET_KEY = "test-secret-key-with-32-chars-min!!"

# 模块导入时抓原始配置（autouse fixture 会在用例内把 env_file 置 None）
_ENV_FILE_CONFIG = Settings.model_config.get("env_file")


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch):
    """清空环境变量并关闭 .env/.env.local 源，避免用例间污染和本地文件干扰。"""
    for key in list(os.environ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", None)


class TestSettingsInitialization:
    """测试 Settings 初始化"""

    def test_settings_default_values(self, monkeypatch):
        """测试默认配置值"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()

        # 验证应用信息
        assert settings.APP_NAME == "非标自动化项目管理系统"
        assert settings.APP_VERSION == "1.0.0"

        # 验证 API 配置
        assert settings.API_V1_PREFIX == "/api/v1"

        # 验证数据库配置
        assert settings.SQLITE_DB_PATH == "data/app.db"
        assert settings.DATABASE_URL is None  # 默认未设置
        assert settings.POSTGRES_URL is None

        # 验证 JWT 配置
        assert settings.SECRET_KEY == VALID_SECRET_KEY
        assert settings.ALGORITHM == "HS256"
        assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 60 * 24  # 24 小时

        # 验证 Redis 配置
        assert settings.REDIS_URL is None  # 默认未设置
        assert settings.REDIS_CACHE_ENABLED is True
        assert settings.REDIS_CACHE_DEFAULT_TTL == 300
        assert settings.REDIS_CACHE_PROJECT_DETAIL_TTL == 600
        assert settings.REDIS_CACHE_PROJECT_LIST_TTL == 300

        # 验证 CORS 配置
        assert isinstance(settings.CORS_ORIGINS, list)
        assert len(settings.CORS_ORIGINS) > 0
        assert "http://localhost:3000" in settings.CORS_ORIGINS
        assert "http://localhost:5173" in settings.CORS_ORIGINS

    def test_settings_debug_mode_with_generated_secret(self, monkeypatch):
        """测试 DEBUG 模式自动生成 SECRET_KEY"""
        # 设置 DEBUG 模式，不设置 SECRET_KEY
        monkeypatch.setenv("DEBUG", "true")

        settings = Settings()

        # 验证 SECRET_KEY 被自动生成
        assert settings.SECRET_KEY is not None
        assert len(settings.SECRET_KEY) >= settings.SECRET_KEY_MIN_LENGTH
        assert settings.DEBUG is True

    def test_settings_production_mode_requires_secret_key(self, monkeypatch):
        """测试生产环境提供了 SECRET_KEY 时正常构造"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("DEBUG", "false")

        settings = Settings()

        assert settings.SECRET_KEY == VALID_SECRET_KEY
        assert settings.DEBUG is False

    def test_settings_invalid_secret_key_raises_error(self, monkeypatch):
        """测试生产环境没有 SECRET_KEY 应该抛出错误"""
        monkeypatch.setenv("DEBUG", "false")

        with pytest.raises(ValueError, match="生产环境必须设置 SECRET_KEY"):
            Settings()

    def test_settings_override_from_env(self, monkeypatch):
        """测试从环境变量覆盖配置"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("DATABASE_URL", "mysql://user:pass@localhost:3306/testdb")
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
        monkeypatch.setenv("POSTGRES_URL", "postgresql://user:pass@localhost:5432/testdb")

        settings = Settings()

        assert settings.DATABASE_URL == "mysql://user:pass@localhost:3306/testdb"
        assert settings.REDIS_URL == "redis://localhost:6379/0"
        assert settings.POSTGRES_URL == "postgresql://user:pass@localhost:5432/testdb"


class TestSecretKeyValidation:
    """测试 SECRET_KEY 验证器"""

    def test_validate_secret_key_missing_in_production(self, monkeypatch):
        """测试生产环境缺少 SECRET_KEY：构造阶段就报错"""
        monkeypatch.setenv("DEBUG", "false")

        with pytest.raises(ValueError, match="生产环境必须设置 SECRET_KEY"):
            Settings()

    def test_validate_secret_key_generates_in_debug(self, monkeypatch):
        """测试 DEBUG 模式自动生成 SECRET_KEY"""
        monkeypatch.setenv("DEBUG", "true")

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            settings = Settings()

        assert settings.SECRET_KEY is not None
        assert len(settings.SECRET_KEY) >= settings.SECRET_KEY_MIN_LENGTH
        assert any("临时生成" in str(item.message) for item in caught)

    def test_validate_secret_key_existing(self, monkeypatch):
        """测试已有 SECRET_KEY 不变"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("DEBUG", "false")

        settings = Settings()
        result = settings.validate_secret_key()

        assert result is settings  # 返回 self
        assert settings.SECRET_KEY == VALID_SECRET_KEY

    def test_validate_secret_key_too_short(self, monkeypatch):
        """测试 SECRET_KEY 长度不足"""
        monkeypatch.setenv("SECRET_KEY", "short-key")
        monkeypatch.setenv("DEBUG", "false")

        with pytest.raises(ValueError, match="SECRET_KEY 长度不足"):
            Settings()


class TestCorsOriginsParser:
    """测试 CORS 源解析器"""

    def test_parse_cors_origins_array_string(self, monkeypatch):
        """测试解析 JSON 数组格式"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("CORS_ORIGINS", '["http://a.com", "http://b.com"]')

        settings = Settings()

        # 验证解析结果
        assert isinstance(settings.CORS_ORIGINS, list)
        assert "http://a.com" in settings.CORS_ORIGINS
        assert "http://b.com" in settings.CORS_ORIGINS

    def test_parse_cors_origins_comma_string(self, monkeypatch):
        """测试解析逗号分隔格式（docker-compose / deploy.sh 实际使用的写法）"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("CORS_ORIGINS", "http://a.com,http://b.com")

        settings = Settings()

        assert settings.CORS_ORIGINS == ["http://a.com", "http://b.com"]

    def test_parse_cors_origins_from_dotenv_file(self, monkeypatch, tmp_path):
        """回归：.env 里的逗号格式以前会让 Settings() 直接抛 SettingsError"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        env_file = tmp_path / ".env.cors"
        env_file.write_text("CORS_ORIGINS=http://a.com,http://b.com\n", encoding="utf-8")

        settings = Settings(_env_file=str(env_file))

        assert settings.CORS_ORIGINS == ["http://a.com", "http://b.com"]

    def test_parse_cors_origins_empty_string(self, monkeypatch):
        """测试空字符串：归一为空列表，不放行任何来源"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("CORS_ORIGINS", "")

        settings = Settings()

        assert settings.CORS_ORIGINS == []

    def test_parse_cors_origins_null_env_falls_back_to_default(self, monkeypatch):
        """测试 env 里的 null：pydantic-settings 当成未设置，回落字段默认值"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("CORS_ORIGINS", "null")

        settings = Settings()

        assert isinstance(settings.CORS_ORIGINS, list)
        assert "http://localhost:3000" in settings.CORS_ORIGINS

    def test_parse_cors_origins_none_argument(self):
        """测试显式传入 None：字段是 List[str]，归一为空列表"""
        settings = Settings(SECRET_KEY=VALID_SECRET_KEY, CORS_ORIGINS=None)

        assert settings.CORS_ORIGINS == []

    def test_parse_cors_origins_with_spaces(self, monkeypatch):
        """测试带空格的格式"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("CORS_ORIGINS", " http://a.com , http://b.com , http://c.com ")

        settings = Settings()

        # 应该去除空格
        assert settings.CORS_ORIGINS == ["http://a.com", "http://b.com", "http://c.com"]


class TestRedisConfig:
    """测试 Redis 配置"""

    def test_redis_cache_disabled(self, monkeypatch):
        """测试禁用 Redis 缓存"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("REDIS_CACHE_ENABLED", "false")

        settings = Settings()
        assert settings.REDIS_CACHE_ENABLED is False

    def test_redis_custom_ttl(self, monkeypatch):
        """测试自定义 TTL"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("REDIS_CACHE_DEFAULT_TTL", "600")

        settings = Settings()
        assert settings.REDIS_CACHE_DEFAULT_TTL == 600

    def test_redis_project_specific_ttl(self, monkeypatch):
        """测试项目特定的 TTL"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("REDIS_CACHE_PROJECT_DETAIL_TTL", "1200")
        monkeypatch.setenv("REDIS_CACHE_PROJECT_LIST_TTL", "900")

        settings = Settings()
        assert settings.REDIS_CACHE_PROJECT_DETAIL_TTL == 1200
        assert settings.REDIS_CACHE_PROJECT_LIST_TTL == 900


class TestJwtConfig:
    """测试 JWT 配置"""

    def test_jwt_algorithm_default(self, monkeypatch):
        """测试默认 JWT 算法"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()
        assert settings.ALGORITHM == "HS256"

    def test_jwt_custom_expiry(self, monkeypatch):
        """测试自定义 Token 过期时间"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120")

        settings = Settings()
        assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 120

    def test_jwt_short_expiry(self, monkeypatch):
        """测试短过期时间"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")

        settings = Settings()
        assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 30


class TestDatabaseConfig:
    """测试数据库配置"""

    def test_database_default_sqlite_path(self, monkeypatch):
        """测试默认 SQLite 路径"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()
        assert settings.SQLITE_DB_PATH == "data/app.db"

    def test_database_custom_sqlite_path(self, monkeypatch):
        """测试自定义 SQLite 路径"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("SQLITE_DB_PATH", "custom.db")

        settings = Settings()
        assert settings.SQLITE_DB_PATH == "custom.db"

    def test_database_url(self, monkeypatch):
        """测试 DATABASE_URL"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("DATABASE_URL", "mysql://root:pass@localhost:3306/mydb")

        settings = Settings()
        assert settings.DATABASE_URL == "mysql://root:pass@localhost:3306/mydb"

    def test_postgres_url(self, monkeypatch):
        """测试 POSTGRES_URL"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)
        monkeypatch.setenv("POSTGRES_URL", "postgresql://user:pass@host:5432/db")

        settings = Settings()
        assert settings.POSTGRES_URL == "postgresql://user:pass@host:5432/db"


class TestSettingsModelConfig:
    """测试 Settings 模型配置"""

    def test_settings_case_sensitive(self, monkeypatch):
        """测试配置是否区分大小写"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()
        # 验证模型配置
        assert settings.model_config.get("case_sensitive", False) is True

    def test_settings_env_file_loading(self):
        """测试环境文件加载配置：指向仓库根的 .env 与 .env.local"""
        assert _ENV_FILE_CONFIG is not None
        names = [os.path.basename(str(path)) for path in _ENV_FILE_CONFIG]
        assert names == [".env", ".env.local"]


class TestAppInfo:
    """测试应用信息"""

    def test_app_name(self, monkeypatch):
        """测试应用名称"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()
        assert settings.APP_NAME == "非标自动化项目管理系统"

    def test_app_version(self, monkeypatch):
        """测试应用版本"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()
        assert settings.APP_VERSION == "1.0.0"


class TestConfigModule:
    """测试配置模块的其他方面"""

    def test_settings_is_singleton(self, monkeypatch):
        """测试 Settings 是单例（通过 pydantic-settings）"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings1 = Settings()
        settings2 = Settings()

        # Settings 实例应该可以创建多个
        # 但由于使用了 BaseSettings，它们的行为应该一致
        assert isinstance(settings1, Settings)
        assert isinstance(settings2, Settings)

    def test_all_required_fields_present(self, monkeypatch):
        """测试所有必需的字段都存在"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()

        required_fields = [
            "APP_NAME",
            "APP_VERSION",
            "API_V1_PREFIX",
            "SQLITE_DB_PATH",
            "DATABASE_URL",
            "POSTGRES_URL",
            "REDIS_URL",
            "REDIS_CACHE_ENABLED",
            "REDIS_CACHE_DEFAULT_TTL",
            "SECRET_KEY",
            "ALGORITHM",
            "ACCESS_TOKEN_EXPIRE_MINUTES",
            "CORS_ORIGINS",
            "DEBUG",
        ]

        for field in required_fields:
            assert hasattr(settings, field), f"Missing required field: {field}"

    def test_settings_serializable(self, monkeypatch):
        """测试 Settings 可以序列化为字典"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()

        # 转换为字典（Pydantic 模型支持）
        settings_dict = settings.model_dump()

        assert isinstance(settings_dict, dict)
        assert "APP_NAME" in settings_dict
        assert settings_dict["APP_NAME"] == "非标自动化项目管理系统"

    def test_settings_to_json(self, monkeypatch):
        """测试 Settings 可以序列化为 JSON"""
        monkeypatch.setenv("SECRET_KEY", VALID_SECRET_KEY)

        settings = Settings()

        # 转换为 JSON（Pydantic 模型支持）
        settings_json = settings.model_dump_json()

        assert isinstance(settings_json, str)
        assert "非标自动化项目管理系统" in settings_json

    def test_debug_mode_affects_warnings(self, monkeypatch):
        """测试 DEBUG 模式对警告的影响"""
        monkeypatch.setenv("DEBUG", "true")

        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            Settings()

        # DEBUG 模式且未设置 SECRET_KEY 时应该生成临时密钥警告
        assert any(
            "使用开发环境临时生成的 SECRET_KEY" in str(warning.message) for warning in caught
        )
