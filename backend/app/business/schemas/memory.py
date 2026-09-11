from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MemoryCandidateView(BaseModel):
    id: str
    kind: str
    key: str
    value: str
    reason: str
    source_turn_id: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MemoryActionResponse(BaseModel):
    id: str
    status: str
    persisted: bool
