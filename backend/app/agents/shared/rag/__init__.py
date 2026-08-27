"""RAG primitives shared by agent workflows without business-service coupling."""

from app.agents.shared.rag.engine import HospitalRagEngine, RagEvidence

__all__ = ["HospitalRagEngine", "RagEvidence"]
