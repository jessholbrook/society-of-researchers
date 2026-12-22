from __future__ import annotations

import logging

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from .auth import authorize
from .config import settings
from .engine.llm_client import LLMClient
from .engine.orchestrator import StageOrchestrator
from .engine.runs import RunManager
from .store.database import Database
from .routes import projects, stages, agents, documents

logger = logging.getLogger(__name__)

# Module-level state accessible to routes
app_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup
    db = Database(settings.database_path)
    await db.initialize()

    llm_client = LLMClient(api_key=settings.anthropic_api_key, default_model=settings.default_model)
    orchestrator = StageOrchestrator(llm_client=llm_client, db=db)

    app_state["db"] = db
    app_state["llm_client"] = llm_client
    app_state["orchestrator"] = orchestrator
    app_state["runs"] = RunManager()
    app_state["outputs"] = {}

    if not settings.app_password:
        logger.warning("APP_PASSWORD is not set: anyone who can reach this API can use it.")

    # Seed default agents if none exist
    existing = await db.list_agents(project_id=None)
    if not existing:
        from .engine.defaults import DEFAULT_AGENTS
        for agent in DEFAULT_AGENTS:
            await db.create_agent(agent)

    yield

    # Shutdown
    await app_state["runs"].shutdown(settings.shutdown_grace_seconds)
    await llm_client.close()


app = FastAPI(
    title="Society of Researchers",
    description="Multi-agent research orchestration system",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

protected = [Depends(authorize)]
app.include_router(projects.router, dependencies=protected)
app.include_router(stages.router, dependencies=protected)
app.include_router(stages.report_router, dependencies=protected)
app.include_router(agents.router, dependencies=protected)
app.include_router(documents.router, dependencies=protected)


@app.get("/api/session", dependencies=protected)
async def session(request: Request):
    """Lets the web app hide what a visitor can't do. The server checks regardless."""
    return {"can_edit": request.state.is_owner}


@app.get("/api/health")
async def health():
    return {"status": "ok", "has_api_key": bool(settings.anthropic_api_key)}
