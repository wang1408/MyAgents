import logging

import pytest

from app.core.config import Settings
from app.core.logging import SensitiveDataFilter


def _production(**changes):
    values = dict(
        environment="production",
        database_url="mysql+pymysql://mediguide:strong-db-pass@mysql/mediguide",
        jwt_secret_key="production-jwt-key-32-characters-minimum",
        profile_encryption_secret="production-profile-key-32-characters-min",
        deepseek_api_key="deepseek-key",
        qdrant_url="http://qdrant:6333",
        embedding_api_url="http://embedding:8000/embed",
        embedding_api_key="embedding-key",
        paddleocr_api_url="http://paddleocr:8000/ocr",
        report_storage_path="/data/private/reports",
    )
    values.update(changes)
    return Settings(**values)


def test_complete_production_configuration_passes_startup_validation():
    _production().validate_for_startup()


@pytest.mark.parametrize(
    "changes",
    [
        {"database_url": "sqlite:///prod.db"},
        {"jwt_secret_key": "replace-with-at-least-32-random-characters"},
        {"profile_encryption_secret": "production-jwt-key-32-characters-minimum", "jwt_secret_key": "production-jwt-key-32-characters-minimum"},
        {"deepseek_api_key": None},
        {"qdrant_url": None},
        {"embedding_api_key": None},
        {"paddleocr_api_url": None},
        {"report_storage_path": "relative/reports"},
        {"database_echo": True},
        {"create_database_tables": True},
    ],
)
def test_invalid_production_configuration_fails_fast(changes):
    with pytest.raises(ValueError):
        _production(**changes).validate_for_startup()


def test_logging_filter_redacts_credentials_and_patient_identifiers():
    record = logging.LogRecord(
        "test", logging.ERROR, __file__, 1,
        "Authorization: Bearer abc token=xyz password=hello phone=13812345678 id=11010519491231002X",
        (), None,
    )
    assert SensitiveDataFilter().filter(record)
    message = record.getMessage()
    assert "abc" not in message and "xyz" not in message and "hello" not in message
    assert "13812345678" not in message and "11010519491231002X" not in message
    assert "[REDACTED]" in message


def test_logging_filter_preserves_uvicorn_access_formatter_arguments():
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:50000", "GET", "/health", "1.1", 200),
        None,
    )

    assert SensitiveDataFilter().filter(record)
    assert record.args == (
        "127.0.0.1:50000",
        "GET",
        "/health",
        "1.1",
        200,
    )
