"""RAG primitives shared by agent workflows without business-service coupling."""

from app.agent.rag.engine import HospitalRagEngine, RagEvidence

__all__ = ["HospitalRagEngine", "RagEvidence"]
