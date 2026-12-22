from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse

from ..models import StageResult, StageStatus, Project
from ..engine.context import stage_findings
from ..engine.sources import collect_sources, link_report
from ..engine.orchestrator import StageOrchestrator
from ..engine.runs import RunManager, StageRun
from ..engine.llm_client import LLMClient
from ..store.database import Database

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
async def list_stage_results(project_id: str) -> list[StageResult]:
    db = get_db()
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return get_runs().overlay(project_id, project.stage_results)


@router.get("/{stage_number}", response_model=StageResult | None)
async def get_stage_result(project_id: str, stage_number: int) -> StageResult | None:
    db = get_db()
    result = await db.get_stage_result(project_id, stage_number)
    if get_runs().get(project_id, stage_number):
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

    if stage_number < 1 or stage_number > 6:
        raise HTTPException(status_code=400, detail="Stage must be 1-6")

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
    result = await db.get_stage_result(project_id, stage_number)
    if not result:
        raise HTTPException(status_code=404, detail="Stage result not found")
    if result.status not in (StageStatus.COMPLETE, StageStatus.APPROVED):
        raise HTTPException(status_code=400, detail="Stage must be complete before approving")

    now = datetime.now(timezone.utc).isoformat()
    await db.update_stage_result(project_id, stage_number, status="approved", approved_at=now)

    if stage_number >= 6:
        # Final stage — mark project complete
        await db.update_project(project_id, state="complete", current_stage=6)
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


# --- Report generation (separate prefix for project-level endpoint) ---

report_router = APIRouter(prefix="/api/projects/{project_id}", tags=["report"])


REPORT_SYSTEM_PROMPT = """\
You are a research report writer. Given the outputs from a 6-stage multi-agent research pipeline, \
produce a comprehensive final report in Markdown format.

The report should include:
1. **Executive Summary** — 2-3 paragraph overview of the research question and key findings
2. **Research Question & Scope** — from Stage 1
3. **Key Evidence** — from Stage 2
4. **Analysis & Patterns** — from Stage 3
5. **Synthesized Insights** — from Stage 4
6. **Communication Deliverables** — from Stage 5
7. **Prototypes & Interventions** — from Stage 6, with descriptions of each prototype/intervention proposed
8. **Areas of Agreement** — where the research agents converged
9. **Unresolved Tensions** — where agents disagreed and what remains open
10. **Recommended Next Steps**

Write in clear, professional prose. Use markdown headers, bullets, and bold for readability. \
Attribute key claims to the agents that made them where relevant.

Some stages contain a "Researcher's version". That text is the human researcher's final word \
for the stage: report it as the finding, and never contradict it or reinstate what it replaced. \
Debate records list where agents differed; use them for the tensions section, not as findings.

Source tags like [S3] mark claims that cite something an agent read. Keep the tag on every claim \
you repeat, and never invent one. Do not write a list of sources: it is added automatically. \
Say plainly where an important claim has no source.\
"""


@report_router.get("/report")
async def get_report(project_id: str) -> dict:
    """Return the saved report, if there is one. Never calls the model."""
    db = get_db()
    if not await db.get_project(project_id):
        raise HTTPException(status_code=404, detail="Project not found")
    saved = await db.get_report(project_id)
    return saved or {"report": None, "generated_at": None, "stale": False}


@report_router.post("/report")
async def generate_report(project_id: str) -> dict:
    """Write a new report and save it. Concurrent requests share one generation."""
    from ..main import app_state
    in_flight: dict[str, asyncio.Task] = app_state["reports"]

    task = in_flight.get(project_id)
    if task is None:
        task = asyncio.create_task(_write_report(project_id))
        in_flight[project_id] = task
        task.add_done_callback(lambda _: in_flight.pop(project_id, None))
    # Shielded so a client that disconnects doesn't throw away the report.
    return await asyncio.shield(task)


async def _write_report(project_id: str) -> dict:
    db = get_db()
    # Read the revision first, so any edit made after this marks the report stale.
    revision = await db.get_revision(project_id)
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    if not project.stage_results:
        raise HTTPException(status_code=400, detail="Run at least one stage before writing a report")

    try:
        report = await get_llm().complete(
            system_prompt=REPORT_SYSTEM_PROMPT,
            user_message=build_report_message(project),
            temperature=0.3,
            max_tokens=16000,
            require_complete=True,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}")

    report = link_report(report, collect_sources(project.stage_results))
    generated_at = datetime.now(timezone.utc).isoformat()
    await db.save_report(project_id, report, generated_at, revision)
    saved = await db.get_report(project_id)
    return {"ok": True, "report": report, "generated_at": generated_at,
            "stale": bool(saved and saved["stale"])}


def build_report_message(project: Project) -> str:
    sections = [f"# Research Question\n{project.research_question}"]
    if project.context:
        sections.append(f"# Project Context\n{project.context}")

    for sr in sorted(project.stage_results, key=lambda s: s.stage_number):
        sections.append(f"## Stage {sr.stage_number}: {_stage_name(sr.stage_number)}")
        sections.append(f"Status: {sr.status}")
        sections.append(stage_findings(sr))

        report = sr.conflict_report
        if not report:
            continue
        if report.agreements and not sr.human_override:
            sections.append(f"### Agreements ({len(report.agreements)})")
            sections.extend(f"- **{a.topic}**: {a.summary}" for a in report.agreements)
        if report.disagreements:
            sections.append(f"### Debate record: where agents differed ({len(report.disagreements)})")
            sections.extend(f"- **{d.topic}**: {d.summary}" for d in report.disagreements)

    return "\n\n".join(sections)


def _stage_name(num: int) -> str:
    names = {
        1: "Problem Framing",
        2: "Evidence Gathering",
        3: "Analysis & Interpretation",
        4: "Insight Synthesis",
        5: "Communication",
        6: "Prototype & Intervention",
    }
    return names.get(num, f"Stage {num}")
