from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.seed_data import _index_demo_knowledge


def _settings(**changes):
    values = {
        "qdrant_url": "https://qdrant.example",
        "qdrant_collection": "knowledge",
        "qdrant_api_key": "key",
        "rag_request_timeout_seconds": 3,
        "bailian_api_key": "key",
        "bailian_base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
    }
    values.update(changes)
    return SimpleNamespace(**values)


def test_seed_data_indexes_demo_chunks_when_vector_dependencies_are_configured() -> None:
    session = Mock()
    chunks = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    session.scalars.return_value = chunks
    with (
        patch("scripts.seed_data.BailianEmbeddingProvider") as embedding,
        patch("scripts.seed_data.QdrantVectorStore") as vector_store,
        patch("scripts.seed_data.HospitalRagEngine") as engine,
    ):
        indexed = _index_demo_knowledge(session, _settings())

    assert indexed == 2
    embedding.assert_called_once()
    vector_store.assert_called_once()
    engine.return_value.index.assert_called_once_with(chunks)


def test_seed_data_skips_vector_indexing_when_not_configured() -> None:
    session = Mock()

    indexed = _index_demo_knowledge(session, _settings(qdrant_url=None))

    assert indexed == 0
    session.scalars.assert_not_called()
