from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Resolve this from the source tree instead of the process working directory.
# IDE, service-manager, and repository-root launches otherwise skip
# ``backend/.env`` and silently leave optional model settings unset.
SETTINGS_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=SETTINGS_ENV_FILE,
        env_prefix="MEDIGUIDE_",
        extra="ignore",
    )

    app_name: str = "mediguide-api"
    environment: Literal["development", "test", "production"] = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = (
        "mysql+pymysql://mediguide:change-me@localhost:3306/mediguide?charset=utf8mb4"
    )
    database_echo: bool = False
    create_database_tables: bool = False
    jwt_secret_key: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_expire_seconds: int = 3600
    profile_encryption_secret: str = Field(min_length=32)
    amap_api_key: str | None = None
    amap_api_base_url: str = "https://restapi.amap.com"
    amap_request_timeout_seconds: float = 3.0
    # In the simple deployment this is the same FastAPI process, mounted at
    # /mcp. It remains configurable so Agent code never imports MCP tools.
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"
    # Alibaba Cloud Model Studio (Bailian) OpenAI-compatible endpoint.  The
    # concrete URL contains the workspace and region, so it is deployment
    # configuration rather than application code.
    bailian_api_key: str | None = None
    bailian_base_url: str | None = None
    bailian_chat_model: str = "qwen-plus"
    bailian_embedding_model: str = "text-embedding-v4"
    # Structured extraction on multi-turn conversations can take longer than a
    # short chat completion; a 15-second cutoff caused routine turns to enter
    # the fallback path under normal provider latency.
    bailian_request_timeout_seconds: float = 45.0
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection: str = "mediguide_knowledge"
    embedding_dimension: int = 256
    rag_request_timeout_seconds: float = 5.0
    report_storage_path: str = "./data/private/reports"
    report_max_file_bytes: int = 10 * 1024 * 1024
    redis_url: str = "redis://127.0.0.1:6379/0"
    consultation_session_ttl_seconds: int = 3600
    report_session_ttl_seconds: int = 3600
    paddleocr_api_url: str | None = None
    paddleocr_api_key: str | None = None
    report_ocr_timeout_seconds: float = 15.0

    def validate_for_startup(self) -> None:
        if self.environment != "production":
            return
        problems: list[str] = []
        if self.create_database_tables:
            problems.append("生产环境禁止 create_database_tables；请使用 Alembic")
        if self.database_echo:
            problems.append("生产环境禁止 database_echo")
        if self.database_url.startswith("sqlite") or "change-me" in self.database_url:
            problems.append("生产环境必须配置非占位 MySQL DATABASE_URL")
        placeholders = ("replace-with", "change-me", "example-only")
        if any(token in self.jwt_secret_key.lower() for token in placeholders):
            problems.append("JWT_SECRET_KEY 仍为占位值")
        if any(token in self.profile_encryption_secret.lower() for token in placeholders):
            problems.append("PROFILE_ENCRYPTION_SECRET 仍为占位值")
        if self.jwt_secret_key == self.profile_encryption_secret:
            problems.append("JWT 与资料加密密钥必须彼此独立")
        if not self.bailian_api_key or not self.bailian_base_url:
            problems.append("缺少百炼 OpenAI 兼容 API Key 或 Base URL")
        if not self.qdrant_url:
            problems.append("缺少 Qdrant URL")
        if not self.paddleocr_api_url:
            problems.append("缺少 PaddleOCR provider URL")
        if not self.redis_url.startswith(("redis://", "rediss://", "unix://")):
            problems.append("REDIS_URL 必须使用 redis://、rediss:// 或 unix://")
        from pathlib import Path
        if not (
            self.report_storage_path.startswith("/")
            or Path(self.report_storage_path).is_absolute()
        ):
            problems.append("生产报告存储目录必须是绝对路径")
        if problems:
            raise ValueError("生产配置无效：" + "；".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
