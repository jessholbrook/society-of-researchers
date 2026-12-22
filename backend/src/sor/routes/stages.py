from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from ..models import StageResult, StageStatus
from ..engine.outputs import REPORT, missing_work_note, write_output
from ..engine.sources import collect_sources, link_report
from ..engine.orchestrator import StageOrchestrator
from ..engine.runs import RunManager, StageRun
from ..engine.llm_client import LLMClient
from ..store.database import Database

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects/{project_id}/stages", tags=["stages"])


class OverrideRequest(BaseModel):
    content: str
    notes: str = ""


def get_db() -> Database:
    from ..main import app_state
    return app_state["db"]


def get_orchestrator() -> StageOrchestrator:
    from ..main import app_state
    return app_state["orchestrator"]


def get_llm() -> LLMClient:
    from ..main import app_state
    return app_state["llm_client"]


def get_runs() -> RunManager:
    from ..main import app_state
    return app_state["runs"]


@router.get("", response_model=list[StageResult])
async def list_stage_results(project_id: str, request: Request) -> list[StageResult]:
    db = get_db()
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not request.state.is_owner:
        return project.stage_results
    return get_runs().overlay(project_id, project.stage_results)


@router.get("/{stage_number}", response_model=StageResult | None)
async def get_stage_result(
    project_id: str, stage_number: int, request: Request
) -> StageResult | None:
    db = get_db()
    result = await db.get_stage_result(project_id, stage_number)
    if request.state.is_owner and get_runs().get(project_id, stage_number):
        return get_runs().overlay(project_id, [result] if result else [])[-1]
    return result


@router.get("/{stage_number}/run")
async def run_stage(project_id: str, stage_number: int, attach: bool = False):
    """Start a stage and stream its progress.

    If the stage is already running this joins that run rather than starting a
    second one. With attach=true it only ever joins, and returns 409 if there
    is nothing to join.
    """
    runs = get_runs()
    if active := runs.get(project_id, stage_number):
        return _stream(active)
    if attach:
        raise HTTPException(status_code=409, detail="This stage is not running")

    db = get_db()
    orchestrator = get_orchestrator()

    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not 1 <= stage_number <= project.last_stage:
        raise HTTPException(status_code=400, detail=f"Stage must be 1-{project.last_stage}")

    # Check prior stages are approved (except stage 1)
    if stage_number > 1:
        for i in range(1, stage_number):
            prior = await db.get_stage_result(project_id, i)
            if not prior or prior.status != StageStatus.APPROVED:
                raise HTTPException(
                    status_code=400,
                    detail=f"Stage {i} must be approved before running stage {stage_number}",
                )

    # Get agents for this project and stage
    agents = await db.list_agents(stage=stage_number, project_id=project_id)
    if not any(a.enabled for a in agents):
        raise HTTPException(status_code=400, detail=f"No agents enabled for stage {stage_number}")

    # Update project state
    await db.update_project(project_id, state="in_progress", current_stage=stage_number)

    # Re-check: another request may have started this stage during the awaits above.
    run = runs.get(project_id, stage_number) or runs.start(
        project_id, stage_number, orchestrator.run_stage(project, stage_number, agents)
    )
    return _stream(run)


def _stream(run: StageRun) -> EventSourceResponse:
    async def event_generator():
        async for event in run.follow():
            yield {
                "event": event.type.value,
                "data": json.dumps({
                    "agent_id": event.agent_id,
                    "agent_name": event.agent_name,
                    "timestamp": event.timestamp,
                    **event.data,
                }),
            }

    # ping=10 sends a comment ":" every 10s during long-silent steps
    # (e.g. the ~70s conflict-detection LLM call) to keep the connection
    # warm against intermediate idle-timeouts.
    return EventSourceResponse(event_generator(), ping=10)


@router.post("/{stage_number}/approve", response_model=dict)
async def approve_stage(project_id: str, stage_number: int) -> dict:
    if get_runs().get(project_id, stage_number):
        raise HTTPException(status_code=409, detail="Wait for this stage to finish running")
    db = get_db()
    project = await db.get_project(project_id)
    result = await db.get_stage_result(project_id, stage_number)
    if not project or not result:
        raise HTTPException(status_code=404, detail="Stage result not found")
    if result.status not in (StageStatus.COMPLETE, StageStatus.APPROVED):
        raise HTTPException(status_code=400, detail="Stage must be complete before approving")

    now = datetime.now(timezone.utc).isoformat()
    await db.update_stage_result(project_id, stage_number, status="approved", approved_at=now)

    if stage_number >= project.last_stage:
        # Final stage — mark project complete
        await db.update_project(project_id, state="complete", current_stage=project.steps)
        return {"ok": True, "complete": True}

    # Advance project current_stage
    next_stage = stage_number + 1
    await db.update_project(project_id, current_stage=next_stage)
    return {"ok": True, "next_stage": next_stage}


@router.put("/{stage_number}/override", response_model=dict)
async def save_override(project_id: str, stage_number: int, req: OverrideRequest) -> dict:
    db = get_db()
    result = await db.get_stage_result(project_id, stage_number)
    if not result:
        raise HTTPException(status_code=404, detail="Stage result not found")

    await db.update_stage_result(
        project_id, stage_number,
        human_override=req.content.strip() or None, human_notes=req.notes.strip(),
    )
    return {"ok": True}


# --- Outputs: the report, and in four-step projects the other formats ---

report_router = APIRouter(prefix="/api/projects/{project_id}", tags=["outputs"])

ExtraKind = Literal["brief", "decisions", "concepts"]


@report_router.get("/report")
async def get_report(project_id: str) -> dict:
    """Return the saved report, if there is one. Never calls the model."""
    return await _saved_output(project_id, REPORT)


@report_router.post("/report")
async def generate_report(project_id: str) -> dict:
    return await _generate(project_id, REPORT)


@report_router.get("/outputs/{kind}")
async def get_output(project_id: str, kind: ExtraKind) -> dict:
    """Same as /report, for the other outputs. The text is in `report` here too."""
    return await _saved_output(project_id, kind)


@report_router.post("/outputs/{kind}")
async def generate_output(project_id: str, kind: ExtraKind) -> dict:
    return await _generate(project_id, kind)


def _in_flight() -> dict[tuple[str, str], asyncio.Task]:
    from ..main import app_state
    return app_state["outputs"]


async def _saved_output(project_id: str, kind: str) -> dict:
    db = get_db()
    if not await db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    # Checked before reading, so that a write finishing in between isn't missed.
    generating = (project_id, kind) in _in_flight()
    saved = await (db.get_report(project_id) if kind == REPORT else db.get_output(project_id, kind))
    return {**(saved or {"report": None, "generated_at": None, "stale": False}),
            "generating": generating}


async def _generate(project_id: str, kind: str) -> dict:
    """Write a new version and save it. Concurrent requests share one generation."""
    in_flight = _in_flight()
    key = (project_id, kind)
    task = in_flight.get(key)
    if task is None:
        task = asyncio.create_task(_write(project_id, kind))
        in_flight[key] = task
        task.add_done_callback(lambda _: in_flight.pop(key, None))
    # Shielded so a client that disconnects doesn't throw away the work.
    return await asyncio.shield(task)


async def _write(project_id: str, kind: str) -> dict:
    db = get_db()
    # Read the revision first, so any edit made after this marks the output stale.
    revision = await db.get_revision(project_id)
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if project.steps == 4:
        approved = {r.stage_number for r in project.stage_results if r.status == StageStatus.APPROVED}
        for number in range(1, project.last_stage + 1):
            if number not in approved:
                raise HTTPException(
                    status_code=400,
                    detail=f"Approve {project.stage_name(number)} before making outputs",
                )
    elif kind != REPORT:
        raise HTTPException(status_code=400, detail="Six-stage projects only have a report")
    elif not project.stage_results:
        raise HTTPException(status_code=400, detail="Run at least one stage before writing a report")

    try:
        text = await write_output(get_llm(), project, kind)
    except Exception as exc:
        logger.exception("Writing the %s for project %s failed", kind, project_id)
        raise HTTPException(status_code=500, detail=f"Writing failed: {exc}")

    text = missing_work_note(project) + link_report(text, collect_sources(project.stage_results))
    generated_at = datetime.now(timezone.utc).isoformat()
    if kind == REPORT:
        await db.save_report(project_id, text, generated_at, revision)
        saved = await db.get_report(project_id)
    else:
        await db.save_output(project_id, kind, text, generated_at, revision)
        saved = await db.get_output(project_id, kind)
    return {"ok": True, "report": text, "generated_at": generated_at,
            "stale": bool(saved and saved["stale"]), "generating": False}
