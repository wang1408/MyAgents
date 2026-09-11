"""Compatibility import for the shared structure-aware chunker."""

from app.core.knowledge_chunking import (
    ChunkDraft,
    MAX_CONTEXT,
    MAX_SIZE,
    MIN_SIZE,
    TARGET_SIZE,
    split_knowledge_text,
)

__all__ = ["ChunkDraft", "MAX_CONTEXT", "MAX_SIZE", "MIN_SIZE", "TARGET_SIZE", "split_knowledge_text"]
