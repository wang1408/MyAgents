"""Pure Python Agent Core contracts.

This package contains domain values and provider protocols only. It has no
dependency on FastAPI, SQLAlchemy, LangChain, or LangGraph. A runtime may
adapt these values to those technologies at the application boundary.
"""

from .decisions import (
    Decision,
    DecisionAction,
    DecisionKind,
    DecisionType,
    ToolIntent,
)
from .engine import AgentCore, CoreEngine
from .errors import RunError, RunErrorCode
from .evidence import EvidenceItem, EvidenceSet
from .observations import (
    EvidenceUpdateMode,
    FactOperation,
    FactUpdate,
    Message,
    Observation,
)
from .ports import (
    FactCheckerPort,
    MemoryPort,
    ModelPort,
    RetrieverPort,
    ToolPort,
)
from .reducer import (
    EvidenceScopeViolation,
    NoProgressPolicy,
    ObservationTaskMismatch,
    ReducerError,
    apply_observation,
    is_no_progress,
    no_progress_reached,
    reduce_observation,
    semantic_fingerprint,
    would_make_progress,
)
from .results import AgentResult, FactCheckResult, ResultStatus
from .state import AgentState, StateStatus, Usage, initial_state
from .task import RunBudget, Task

__all__ = [
    "AgentResult",
    "AgentCore",
    "AgentState",
    "Decision",
    "DecisionAction",
    "DecisionKind",
    "DecisionType",
    "EvidenceItem",
    "EvidenceScopeViolation",
    "EvidenceSet",
    "EvidenceUpdateMode",
    "FactCheckerPort",
    "FactCheckResult",
    "FactOperation",
    "FactUpdate",
    "CoreEngine",
    "MemoryPort",
    "Message",
    "ModelPort",
    "NoProgressPolicy",
    "Observation",
    "ObservationTaskMismatch",
    "ReducerError",
    "ResultStatus",
    "RetrieverPort",
    "RunBudget",
    "RunError",
    "RunErrorCode",
    "StateStatus",
    "Task",
    "ToolIntent",
    "ToolPort",
    "Usage",
    "apply_observation",
    "initial_state",
    "is_no_progress",
    "no_progress_reached",
    "reduce_observation",
    "semantic_fingerprint",
    "would_make_progress",
]
