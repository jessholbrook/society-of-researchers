from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..models import AgentConfig, Project
from ..store.database import Database

router = APIRouter(prefix="/api/projects", tags=["projects"])


class CreateProjectRequest(BaseModel):
    name: str
    research_question: str
    context: str = ""
    folder: str = ""
    # The iOS app only knows six stages and doesn't send this, so six is the default.
    steps: Literal[4, 6] = 6


class UpdateProjectRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1)
    research_question: str | None = None
    context: str | None = None
    folder: str | None = None
    web_search: bool | None = None
    public: bool | None = None


def get_db() -> Database:
    from ..main import app_state
    return app_state["db"]


@router.post("", response_model=Project)
async def create_project(req: CreateProjectRequest) -> Project:
    db = get_db()
    project = Project(**req.model_dump())
    await db.create_project(project)
    # Clone default agents for this project
    await db.clone_defaults_for_project(project)
    return project


@router.get("", response_model=list[Project])
async def list_projects(request: Request) -> list[Project]:
    db = get_db()
    projects = await db.list_projects()
    return [p for p in projects if p.public or request.state.is_owner]


@router.get("/{project_id}", response_model=Project)
async def get_project(project_id: str, request: Request) -> Project:
    db = get_db()
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    # Visitors can't follow a run, so they keep seeing the last saved results.
    if not request.state.is_owner:
        return project
    from ..main import app_state
    project.stage_results = app_state["runs"].overlay(project_id, project.stage_results)
    return project


@router.get("/{project_id}/agents", response_model=list[AgentConfig])
async def list_project_agents(project_id: str, request: Request) -> list[AgentConfig]:
    agents = await get_db().list_agents(project_id=project_id)
    if not request.state.is_owner:
        agents = [a.model_copy(update={"system_prompt": ""}) for a in agents]
    return agents


@router.put("/{project_id}", response_model=dict)
async def update_project(project_id: str, req: UpdateProjectRequest) -> dict:
    db = get_db()
    project = await db.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    fields = {k: v for k, v in req.model_dump().items() if v is not None}
    if fields:
        await db.update_project(project_id, **fields)
    return {"ok": True}


@router.delete("/{project_id}", response_model=dict)
async def delete_project(project_id: str) -> dict:
    db = get_db()
    await db.delete_project(project_id)
    return {"ok": True}
