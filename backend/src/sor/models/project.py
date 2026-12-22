from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, Field

from .stage import FOUR_STEP_NAMES, STAGE_NAMES, StageResult


def _new_id() -> str:
    return uuid4().hex[:12]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProjectState(StrEnum):
    DRAFT = "draft"
    IN_PROGRESS = "in_progress"
    COMPLETE = "complete"


class Project(BaseModel):
    id: str = Field(default_factory=_new_id)
    name: str
    research_question: str
    context: str = ""
    folder: str = ""
    public: bool = False  # can visitors without the password read it?
    web_search: bool = True  # may Stage 2 agents search the web?
    last_source: int = 0  # highest source number ever used, so none is reused
    state: ProjectState = ProjectState.DRAFT
    # 6: the original six stages, each approved. 4: three approved stages (framing,
    # evidence, findings), then outputs written on request.
    steps: int = 6
    current_stage: int = 1
    stage_results: list[StageResult] = Field(default_factory=list)
    created_at: str = Field(default_factory=_now_iso)
    updated_at: str = Field(default_factory=_now_iso)

    @property
    def last_stage(self) -> int:
        """The last stage that agents run and the researcher approves."""
        return 3 if self.steps == 4 else 6

    def stage_name(self, number: int) -> str:
        names = FOUR_STEP_NAMES if self.steps == 4 else STAGE_NAMES
        return names.get(number, f"Stage {number}")
