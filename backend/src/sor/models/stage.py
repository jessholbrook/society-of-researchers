from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field

from .agent import AgentConfig, AgentOutput, Source
from .conflict import ConflictReport


def _new_id() -> str:
    return uuid4().hex[:12]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    APPROVED = "approved"
    SKIPPED = "skipped"


STAGE_NAMES: dict[int, str] = {
    1: "Problem Framing",
    2: "Evidence Gathering",
    3: "Analysis & Interpretation",
    4: "Insight Synthesis",
    5: "Communication",
    6: "Prototype & Intervention Design",
}

FOUR_STEP_NAMES: dict[int, str] = {
    1: "Framing",
    2: "Evidence",
    3: "Findings",
    4: "Outputs",
}


class StageDefinition(BaseModel):
    number: int
    name: str
    description: str
    agents: list[AgentConfig] = Field(default_factory=list)


class StageResult(BaseModel):
    id: str = Field(default_factory=_new_id)
    project_id: str
    stage_number: int
    status: StageStatus = StageStatus.PENDING
    agent_outputs: list[AgentOutput] = Field(default_factory=list)
    conflict_report: ConflictReport | None = None
    human_override: str | None = None
    human_notes: str = ""
    # Sources the researcher's text cites that came from an earlier run.
    kept_sources: list[Source] = Field(default_factory=list)
    approved_at: str | None = None
    created_at: str = Field(default_factory=_now_iso)
