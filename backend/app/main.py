from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.database import Database
from app.agent.llm.bailian import (
    BailianEmbeddingProvider,
    BailianDepartmentRouteModel,
    BailianPreConsultationProvider,
    BailianReportAgent,
)
from app.agent.department_route import DepartmentRouteFactChecker, DeterministicDepartmentDraft
from app.agent.memory import InMemoryMemoryService
from app.agent.report_interpretation.extraction import PrivateReportStorage, ReportExtractionPipeline
from app.agent.report_interpretation.providers import FakeOcrProvider, HttpPaddleOcrProvider
from app.agent.rag.engine import HospitalRagEngine
from app.agent.rag.memory import HashEmbeddingProvider, InMemoryVectorStore
from app.agent.rag.qdrant import QdrantVectorStore
from app.business.services.session_store import InMemorySessionStore, SessionStore
from app.mcp_server.server import build_mcp_asgi_app
from app.business.services.map_tool_client import MapToolClient
from app.business.services.hospital_service import HospitalService
from app.business.services.knowledge_service import HospitalKnowledgeService
from app.business.repositories.hospital import HospitalRepository
from app.business.repositories.knowledge import KnowledgeRepository
from app.mcp_server.tools.amap import create_amap_tool
from app.mcp_server.tools.hospital import HospitalMcpTools


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_settings.validate_for_startup()
    configure_logging()
    database = Database(resolved_settings)
    report_storage = PrivateReportStorage(resolved_settings.report_storage_path)

    mcp_application = None

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        report_storage.ensure_ready()
        application.state.consultation_sessions.ensure_available()
        application.state.report_sessions.ensure_available()
        if resolved_settings.create_database_tables:
            database.create_schema()
        if mcp_application is not None:
            async with mcp_application.router.lifespan_context(mcp_application):
                yield
        else:
            yield
        database.dispose()

    application = FastAPI(
        title="MediGuide API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.database = database
    # Tests/local demo use an explicit in-process store; production uses the
    # SQL adapter from the memory API with encrypted values at rest.
    application.state.memory_service = (
        InMemoryMemoryService() if resolved_settings.environment == "test" else None
    )
    # The route explanation port is deterministic in tests/offline mode and
    # switches to LangChain structured output only when Bailian is configured.
    application.state.department_route_model = (
        BailianDepartmentRouteModel(resolved_settings)
        if resolved_settings.bailian_api_key and resolved_settings.bailian_base_url
        else DeterministicDepartmentDraft()
    )
    application.state.department_route_fact_checker = DepartmentRouteFactChecker()
    amap_tool = create_amap_tool(resolved_settings)
    application.state.map_tool_client = MapToolClient(amap_tool)
    # Compatibility for existing composition tests. This is a tool client,
    # not the former direct HTTP AMap adapter.
    application.state.amap_adapter = application.state.map_tool_client
    # Test callers replace this provider with deterministic doubles. In local
    # development an unconfigured Bailian provider fails safely at invocation.
    application.state.preconsult_provider = BailianPreConsultationProvider(resolved_settings)
    # Agent conversation state is short-lived and must not become permanent PHI.
    if resolved_settings.environment == "test":
        application.state.consultation_sessions = InMemorySessionStore(
            resolved_settings.consultation_session_ttl_seconds
        )
        application.state.report_sessions = InMemorySessionStore(
            resolved_settings.report_session_ttl_seconds
        )
    else:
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
            allow_query_time_indexing=True,
        )
        ocr_provider = FakeOcrProvider()
    elif (
        resolved_settings.qdrant_url
        and resolved_settings.bailian_api_key
        and resolved_settings.bailian_base_url
    ):
        application.state.rag_engine = HospitalRagEngine(
            BailianEmbeddingProvider(resolved_settings),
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
        BailianReportAgent(resolved_settings)
        if resolved_settings.bailian_api_key and resolved_settings.bailian_base_url
        else None
    )
    def _mcp_departments(hospital_id: int):
        with database.session_factory() as session:
            return HospitalService(
                HospitalRepository(session), application.state.map_tool_client
            ).departments(hospital_id)

    def _mcp_knowledge(hospital_id: int, question: str):
        with database.session_factory() as session:
            return HospitalKnowledgeService(
                None,
                HospitalRepository(session),
                KnowledgeRepository(session),
                application.state.rag_engine,
            ).query_knowledge(hospital_id, question)

    try:
        mcp_application = build_mcp_asgi_app(
            amap_tool, HospitalMcpTools(_mcp_departments, _mcp_knowledge)
        )
    except ImportError:
        application.state.mcp_enabled = False
    else:
        application.mount("/mcp", mcp_application)
        application.state.mcp_enabled = True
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
