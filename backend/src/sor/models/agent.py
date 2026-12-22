from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field

from ..config import DEFAULT_MODEL


def _new_id() -> str:
    return uuid4().hex[:12]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Claim(BaseModel):
    text: str
    evidence: str = ""
    confidence: float = 0.0
    source: str = ""


class Source(BaseModel):
    """Something an agent read and cited: a web page or an uploaded document."""

    id: str  # "S1", "S2", ... unique within a project
    title: str
    url: str | None = None  # set for web pages
    document_id: str | None = None  # set for uploaded documents
    quotes: list[str] = Field(default_factory=list)


class AgentConfig(BaseModel):
    id: str = Field(default_factory=_new_id)
    name: str
    role: str
    perspective: str = ""
    system_prompt: str
    stage: int
    temperature: float = 0.7  # unused: current models reject it. The iOS app reads it.
    model: str = DEFAULT_MODEL
    conflict_partners: list[str] = Field(default_factory=list)
    enabled: bool = True
    round: int = 1  # round 2 agents are critics: they run after round 1 and read its work
    project_id: str | None = None


class AgentOutput(BaseModel):
    id: str = Field(default_factory=_new_id)
    agent_id: str
    agent_name: str
    stage: int
    project_id: str
    content: str = ""
    claims: list[Claim] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    searches: list[str] = Field(default_factory=list)  # web searches it ran
    round: int = 1
    status: str = "pending"
    error: str | None = None
    created_at: str = Field(default_factory=_now_iso)
