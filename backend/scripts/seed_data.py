from sqlalchemy import select

from app.agent.llm.bailian import BailianEmbeddingProvider
from app.agent.rag.engine import HospitalRagEngine
from app.agent.rag.qdrant import QdrantVectorStore
from app.core.config import get_settings
from app.database import Database
from app.business.models.hospital import Hospital, HospitalDataSource
from app.business.models.knowledge import KnowledgeChunk
from app.business.services.demo_seed import seed_demo_hospitals


def _index_demo_knowledge(session, settings) -> int:
    """Publish seeded demo chunks to the configured vector store."""
    if not (
        settings.qdrant_url
        and settings.bailian_api_key
        and settings.bailian_base_url
    ):
        return 0
    chunks = list(
        session.scalars(
            select(KnowledgeChunk)
            .join(Hospital, KnowledgeChunk.hospital_id == Hospital.id)
            .where(Hospital.data_source == HospitalDataSource.DEMO)
        )
    )
    HospitalRagEngine(
        BailianEmbeddingProvider(settings),
        QdrantVectorStore(
            settings.qdrant_url,
            settings.qdrant_collection,
            settings.qdrant_api_key,
            settings.rag_request_timeout_seconds,
        ),
    ).index(chunks)
    return len(chunks)


def main() -> None:
    settings = get_settings()
    if settings.environment != "test":
        raise SystemExit(
            "演示种子仅可作为测试 fixture 使用。请运行 import_hospitals.py 和 index_knowledge.py 导入已审核官方资料。"
        )
    database = Database(settings)
    try:
        with database.session_factory() as session:
            seed_demo_hospitals(session)
            indexed = _index_demo_knowledge(session, settings)
            if indexed:
                print(f"已同步 {indexed} 个示例知识分块到向量库")
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
