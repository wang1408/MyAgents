from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.database import Database
from app.integrations.amap import AmapAdapter
from app.agents.pre_consultation.provider import HttpDeepSeekProvider
from app.agents.report_interpretation.extraction import PrivateReportStorage, ReportExtractionPipeline
from app.agents.report_interpretation.providers import FakeOcrProvider, HttpDeepSeekReportAgent, HttpPaddleOcrProvider
from app.agents.shared.rag.embeddings import HttpEmbeddingProvider
from app.agents.shared.rag.engine import HospitalRagEngine
from app.agents.shared.rag.memory import HashEmbeddingProvider, InMemoryVectorStore
from app.agents.shared.rag.qdrant import QdrantVectorStore
from app.services.session_store import SessionStore


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_settings.validate_for_startup()
    configure_logging()
    database = Database(resolved_settings)
    report_storage = PrivateReportStorage(resolved_settings.report_storage_path)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        report_storage.ensure_ready()
        application.state.consultation_sessions.ensure_available()
        application.state.report_sessions.ensure_available()
        if resolved_settings.create_database_tables:
            database.create_schema()
        yield
        database.dispose()

    application = FastAPI(
        title="MediGuide API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.database = database
    application.state.amap_adapter = AmapAdapter(resolved_settings)
    application.state.preconsult_provider = HttpDeepSeekProvider(resolved_settings)
    # Agent conversation state is short-lived and must not become permanent PHI.
    application.state.consultation_sessions = SessionStore(
        resolved_settings.redis_url,
        resolved_settings.consultation_session_ttl_seconds,
    )
    application.state.report_sessions = SessionStore(
        resolved_settings.redis_url,
        resolved_settings.report_session_ttl_seconds,
    )
    if resolved_settings.environment == "test":
        application.state.rag_engine = HospitalRagEngine(
            HashEmbeddingProvider(resolved_settings.embedding_dimension),
            InMemoryVectorStore(),
        )
        ocr_provider = FakeOcrProvider()
    elif (
        resolved_settings.qdrant_url
        and resolved_settings.embedding_api_url
        and resolved_settings.embedding_api_key
    ):
        application.state.rag_engine = HospitalRagEngine(
            HttpEmbeddingProvider(
                resolved_settings.embedding_api_url,
                resolved_settings.embedding_api_key,
                resolved_settings.embedding_model,
                resolved_settings.rag_request_timeout_seconds,
            ),
            QdrantVectorStore(
                resolved_settings.qdrant_url,
                resolved_settings.qdrant_collection,
                resolved_settings.qdrant_api_key,
                resolved_settings.rag_request_timeout_seconds,
            ),
        )
    else:
        application.state.rag_engine = HospitalRagEngine(None, None)
    if resolved_settings.environment != "test":
        ocr_provider = HttpPaddleOcrProvider(resolved_settings)
    application.state.report_extraction_pipeline = ReportExtractionPipeline(
        ocr_provider,
        report_storage,
        resolved_settings.report_max_file_bytes,
    )
    application.state.report_agent_provider = (
        HttpDeepSeekReportAgent(resolved_settings)
        if resolved_settings.deepseek_api_key
        else None
    )
    application.include_router(api_router, prefix=resolved_settings.api_v1_prefix)

    @application.exception_handler(RequestValidationError)
    async def request_validation_error_handler(
        _: object, exc: RequestValidationError
    ) -> JSONResponse:
        first_error = exc.errors()[0] if exc.errors() else None
        if first_error is None:
            message = "请求参数校验失败"
        else:
            location = ".".join(str(part) for part in first_error.get("loc", ()))
            reason = first_error.get("msg", "参数无效")
            message = f"请求参数校验失败：{location}: {reason}"
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "code": "REQUEST_VALIDATION_ERROR",
                    "message": message,
                }
            },
        )

    @application.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        """Cheap async liveness probe; it performs no downstream I/O."""
        return {"status": "ok", "service": resolved_settings.app_name}

    return application
