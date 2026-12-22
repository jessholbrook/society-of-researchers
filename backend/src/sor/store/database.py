from __future__ import annotations

import json
import os
from pathlib import Path

import aiosqlite

from ..config import DEFAULT_MODEL
from ..models import (
    AgentConfig,
    AgentOutput,
    ConflictReport,
    Project,
    ProjectState,
    StageResult,
    StageStatus,
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    research_question TEXT NOT NULL,
    context TEXT DEFAULT '',
    folder TEXT DEFAULT '',
    state TEXT DEFAULT 'draft',
    current_stage INTEGER DEFAULT 1,
    created_at TEXT DEFAULT (datetime('now')),
    updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL,
    perspective TEXT DEFAULT '',
    system_prompt TEXT NOT NULL,
    stage INTEGER NOT NULL,
    temperature REAL DEFAULT 0.7,
    model TEXT NOT NULL,
    conflict_partners TEXT DEFAULT '[]',
    enabled INTEGER DEFAULT 1,
    project_id TEXT,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS stage_results (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    stage_number INTEGER NOT NULL,
    status TEXT DEFAULT 'pending',
    conflict_report TEXT DEFAULT NULL,
    human_override TEXT DEFAULT NULL,
    human_notes TEXT DEFAULT '',
    approved_at TEXT DEFAULT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    UNIQUE(project_id, stage_number)
);

CREATE TABLE IF NOT EXISTS agent_outputs (
    id TEXT PRIMARY KEY,
    agent_id TEXT NOT NULL,
    agent_name TEXT NOT NULL,
    stage INTEGER NOT NULL,
    project_id TEXT NOT NULL,
    stage_result_id TEXT NOT NULL,
    content TEXT DEFAULT '',
    claims TEXT DEFAULT '[]',
    status TEXT DEFAULT 'pending',
    error TEXT DEFAULT NULL,
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (stage_result_id) REFERENCES stage_results(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    extracted_text TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS outputs (
    project_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    revision INTEGER NOT NULL,
    PRIMARY KEY (project_id, kind)
);
"""


class Database:
    def __init__(self, path: str):
        self._path = path

    async def initialize(self) -> None:
        os.makedirs(os.path.dirname(self._path) or ".", exist_ok=True)
        async with aiosqlite.connect(self._path) as db:
            await db.executescript(SCHEMA)
            # Migrate: add folder column to existing databases
            cursor = await db.execute("PRAGMA table_info(projects)")
            columns = {row[1] for row in await cursor.fetchall()}
            if "folder" not in columns:
                await db.execute("ALTER TABLE projects ADD COLUMN folder TEXT DEFAULT ''")

            # Migrate: persisted reports. `revision` counts changes to stage
            # content; a report is out of date once it no longer matches.
            for column, definition in {
                "report": "TEXT DEFAULT NULL",
                "report_generated_at": "TEXT DEFAULT NULL",
                "report_revision": "INTEGER DEFAULT NULL",
                "revision": "INTEGER NOT NULL DEFAULT 0",
                "web_search": "INTEGER NOT NULL DEFAULT 1",
                "last_source": "INTEGER NOT NULL DEFAULT 0",
                "steps": "INTEGER NOT NULL DEFAULT 6",
                "public": "INTEGER NOT NULL DEFAULT 0",
            }.items():
                if column not in columns:
                    await db.execute(f"ALTER TABLE projects ADD COLUMN {column} {definition}")

            cursor = await db.execute("PRAGMA table_info(stage_results)")
            if "kept_sources" not in {row[1] for row in await cursor.fetchall()}:
                await db.execute(
                    "ALTER TABLE stage_results ADD COLUMN kept_sources TEXT NOT NULL DEFAULT '[]'"
                )

            # Migrate: what each agent read
            cursor = await db.execute("PRAGMA table_info(agent_outputs)")
            columns = {row[1] for row in await cursor.fetchall()}
            for column in ("sources", "searches"):
                if column not in columns:
                    await db.execute(
                        f"ALTER TABLE agent_outputs ADD COLUMN {column} TEXT NOT NULL DEFAULT '[]'"
                    )

            # Migrate: critics, which run in a second round
            for table in ("agents", "agent_outputs"):
                cursor = await db.execute(f"PRAGMA table_info({table})")
                if "round" not in {row[1] for row in await cursor.fetchall()}:
                    await db.execute(
                        f"ALTER TABLE {table} ADD COLUMN round INTEGER NOT NULL DEFAULT 1"
                    )

            # Migrate: seed new surprise-focused agents if missing
            cursor = await db.execute(
                "SELECT id FROM agents WHERE id = 'assumption-breaker' AND project_id IS NULL"
            )
            if not await cursor.fetchone():
                from ..engine.defaults import DEFAULT_AGENTS

                surprise_ids = {
                    'assumption-breaker', 'outlier-hunter', 'pattern-breaker',
                    'surprise-synthesizer', 'revelation-writer', 'wild-card',
                }
                surprise_agents = [a for a in DEFAULT_AGENTS if a.id in surprise_ids]

                # Check if any global agents exist (i.e. this isn't a fresh DB)
                existing_cursor = await db.execute(
                    "SELECT COUNT(*) FROM agents WHERE project_id IS NULL"
                )
                (existing_count,) = await existing_cursor.fetchone()

                if existing_count > 0:
                    # Seed as global defaults
                    for agent in surprise_agents:
                        await db.execute(
                            "INSERT INTO agents (id, name, role, perspective, system_prompt, "
                            "stage, temperature, model, conflict_partners, enabled, project_id) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (agent.id, agent.name, agent.role, agent.perspective,
                             agent.system_prompt, agent.stage, agent.temperature,
                             agent.model, json.dumps(agent.conflict_partners),
                             int(agent.enabled), None),
                        )

                    # Clone into all existing projects
                    proj_cursor = await db.execute("SELECT id FROM projects")
                    projects = await proj_cursor.fetchall()
                    for (project_id,) in projects:
                        for agent in surprise_agents:
                            clone_id = f"{agent.id}-{project_id[:6]}"
                            await db.execute(
                                "INSERT OR IGNORE INTO agents "
                                "(id, name, role, perspective, system_prompt, "
                                "stage, temperature, model, conflict_partners, enabled, project_id) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                (clone_id, agent.name, agent.role, agent.perspective,
                                 agent.system_prompt, agent.stage, agent.temperature,
                                 agent.model, json.dumps(agent.conflict_partners),
                                 int(agent.enabled), project_id),
                            )

            # Migrate: agents still on the previous default model. No screen
            # offers a choice of model, so nobody picked it on purpose.
            await db.execute(
                "UPDATE agents SET model = ? WHERE model = 'claude-sonnet-4-6'", (DEFAULT_MODEL,)
            )

            await db.commit()

    def _connect(self) -> aiosqlite.Connection:
        return aiosqlite.connect(self._path)

    # --- Projects ---

    async def create_project(self, project: Project) -> Project:
        async with self._connect() as db:
            await db.execute(
                "INSERT INTO projects (id, name, research_question, context, folder, state, steps, current_stage, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (project.id, project.name, project.research_question, project.context,
                 project.folder, project.state, project.steps, project.current_stage, project.created_at, project.updated_at),
            )
            await db.commit()
        return project

    async def get_project(self, project_id: str) -> Project | None:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
            row = await cursor.fetchone()
            if not row:
                return None
            project = Project(
                id=row["id"], name=row["name"], research_question=row["research_question"],
                context=row["context"], folder=row["folder"] or "",
                public=bool(row["public"]), web_search=bool(row["web_search"]), last_source=row["last_source"],
                state=ProjectState(row["state"]), steps=row["steps"],
                current_stage=row["current_stage"], created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
            project.stage_results = await self._get_stage_results(db, project_id)
            return project

    async def list_projects(self) -> list[Project]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM projects ORDER BY created_at DESC")
            rows = await cursor.fetchall()
            projects = []
            for row in rows:
                p = Project(
                    id=row["id"], name=row["name"], research_question=row["research_question"],
                    context=row["context"], folder=row["folder"] or "",
                    public=bool(row["public"]), web_search=bool(row["web_search"]), last_source=row["last_source"],
                    state=ProjectState(row["state"]), steps=row["steps"],
                    current_stage=row["current_stage"], created_at=row["created_at"],
                    updated_at=row["updated_at"],
                )
                p.stage_results = await self._get_stage_results(db, p.id)
                projects.append(p)
            return projects

    async def update_project(self, project_id: str, **fields: object) -> None:
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [project_id]
        async with self._connect() as db:
            # Outputs are written from these. The edit form always sends the context,
            # so only a real change to the text makes the outputs out of date.
            cursor = await db.execute(
                "SELECT context, research_question FROM projects WHERE id = ?", (project_id,)
            )
            row = await cursor.fetchone()
            before = dict(zip(("context", "research_question"), row)) if row else {}
            await db.execute(f"UPDATE projects SET {sets}, updated_at = datetime('now') WHERE id = ?", vals)
            if any(k in fields and str(fields[k]).strip() != (v or "").strip() for k, v in before.items()):
                await self._bump_revision(db, project_id)
            await db.commit()

    async def delete_project(self, project_id: str) -> None:
        async with self._connect() as db:
            # SQLite doesn't enforce the schema's cascades unless told to, so be explicit.
            for table in ("documents", "agent_outputs", "stage_results", "agents", "outputs"):
                await db.execute(f"DELETE FROM {table} WHERE project_id = ?", (project_id,))
            await db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            await db.commit()

    # --- Stage Results ---

    async def _get_stage_results(self, db: aiosqlite.Connection, project_id: str) -> list[StageResult]:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM stage_results WHERE project_id = ? ORDER BY stage_number", (project_id,)
        )
        rows = await cursor.fetchall()
        results = []
        for row in rows:
            sr = StageResult(
                id=row["id"], project_id=row["project_id"], stage_number=row["stage_number"],
                status=StageStatus(row["status"]),
                conflict_report=json.loads(row["conflict_report"]) if row["conflict_report"] else None,
                human_override=row["human_override"], human_notes=row["human_notes"],
                kept_sources=json.loads(row["kept_sources"]),
                approved_at=row["approved_at"], created_at=row["created_at"],
            )
            # Load agent outputs
            out_cursor = await db.execute(
                "SELECT * FROM agent_outputs WHERE stage_result_id = ? ORDER BY created_at", (sr.id,)
            )
            out_rows = await out_cursor.fetchall()
            sr.agent_outputs = [
                AgentOutput(
                    id=r["id"], agent_id=r["agent_id"], agent_name=r["agent_name"],
                    stage=r["stage"], project_id=r["project_id"], content=r["content"],
                    claims=json.loads(r["claims"]), sources=json.loads(r["sources"]),
                    searches=json.loads(r["searches"]), round=r["round"], status=r["status"], error=r["error"],
                    created_at=r["created_at"],
                )
                for r in out_rows
            ]
            results.append(sr)
        return results

    async def get_stage_result(self, project_id: str, stage_number: int) -> StageResult | None:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM stage_results WHERE project_id = ? AND stage_number = ?",
                (project_id, stage_number),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            sr = StageResult(
                id=row["id"], project_id=row["project_id"], stage_number=row["stage_number"],
                status=StageStatus(row["status"]),
                conflict_report=json.loads(row["conflict_report"]) if row["conflict_report"] else None,
                human_override=row["human_override"], human_notes=row["human_notes"],
                kept_sources=json.loads(row["kept_sources"]),
                approved_at=row["approved_at"], created_at=row["created_at"],
            )
            out_cursor = await db.execute(
                "SELECT * FROM agent_outputs WHERE stage_result_id = ? ORDER BY created_at", (sr.id,)
            )
            out_rows = await out_cursor.fetchall()
            sr.agent_outputs = [
                AgentOutput(
                    id=r["id"], agent_id=r["agent_id"], agent_name=r["agent_name"],
                    stage=r["stage"], project_id=r["project_id"], content=r["content"],
                    claims=json.loads(r["claims"]), sources=json.loads(r["sources"]),
                    searches=json.loads(r["searches"]), round=r["round"], status=r["status"], error=r["error"],
                    created_at=r["created_at"],
                )
                for r in out_rows
            ]
            return sr

    async def save_stage_result(self, sr: StageResult) -> None:
        """Save a stage run. The researcher's own text survives a re-run."""
        conflict_json = sr.conflict_report.model_dump_json() if sr.conflict_report else None
        async with self._connect() as db:
            await db.execute("BEGIN IMMEDIATE")
            cursor = await db.execute(
                "SELECT human_override, human_notes FROM stage_results "
                "WHERE project_id = ? AND stage_number = ?",
                (sr.project_id, sr.stage_number),
            )
            previous = await cursor.fetchone()
            if previous:
                sr.human_override, sr.human_notes = previous[0], previous[1] or ""
            await db.execute(
                "INSERT OR REPLACE INTO stage_results "
                "(id, project_id, stage_number, status, conflict_report, human_override, human_notes, kept_sources, approved_at, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sr.id, sr.project_id, sr.stage_number, sr.status, conflict_json,
                 sr.human_override, sr.human_notes,
                 json.dumps([s.model_dump() for s in sr.kept_sources]), sr.approved_at, sr.created_at),
            )
            for out in sr.agent_outputs:
                await db.execute(
                    "INSERT OR REPLACE INTO agent_outputs "
                    "(id, agent_id, agent_name, stage, project_id, stage_result_id, content, claims, sources, searches, round, status, error, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (out.id, out.agent_id, out.agent_name, out.stage, out.project_id, sr.id,
                     out.content, json.dumps([c.model_dump() for c in out.claims]),
                     json.dumps([s.model_dump() for s in out.sources]), json.dumps(out.searches),
                     out.round, out.status, out.error, out.created_at),
                )
            numbers = [int(s.id[1:]) for out in sr.agent_outputs for s in out.sources]
            await db.execute(
                "UPDATE projects SET last_source = MAX(last_source, ?) WHERE id = ?",
                (max(numbers, default=0), sr.project_id),
            )
            await self._bump_revision(db, sr.project_id)
            await db.commit()

    async def update_stage_result(self, project_id: str, stage_number: int, **fields: object) -> None:
        if not fields:
            return
        sets = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [project_id, stage_number]
        async with self._connect() as db:
            await db.execute(
                f"UPDATE stage_results SET {sets} WHERE project_id = ? AND stage_number = ?", vals
            )
            await self._bump_revision(db, project_id)
            await db.commit()

    @staticmethod
    async def _bump_revision(db: aiosqlite.Connection, project_id: str) -> None:
        await db.execute("UPDATE projects SET revision = revision + 1 WHERE id = ?", (project_id,))

    # --- Reports ---

    async def get_revision(self, project_id: str) -> int:
        async with self._connect() as db:
            cursor = await db.execute("SELECT revision FROM projects WHERE id = ?", (project_id,))
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def save_report(
        self, project_id: str, report: str, generated_at: str, revision: int
    ) -> None:
        async with self._connect() as db:
            await db.execute(
                "UPDATE projects SET report = ?, report_generated_at = ?, report_revision = ? "
                "WHERE id = ?",
                (report, generated_at, revision, project_id),
            )
            await db.commit()

    async def get_report(self, project_id: str) -> dict | None:
        async with self._connect() as db:
            cursor = await db.execute(
                "SELECT report, report_generated_at, report_revision != revision "
                "FROM projects WHERE id = ? AND report IS NOT NULL",
                (project_id,),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return {"report": row[0], "generated_at": row[1], "stale": bool(row[2])}

    # --- Outputs other than the report ---

    async def save_output(
        self, project_id: str, kind: str, content: str, generated_at: str, revision: int
    ) -> None:
        async with self._connect() as db:
            await db.execute(
                "INSERT OR REPLACE INTO outputs (project_id, kind, content, generated_at, revision) "
                "VALUES (?, ?, ?, ?, ?)",
                (project_id, kind, content, generated_at, revision),
            )
            await db.commit()

    async def get_output(self, project_id: str, kind: str) -> dict | None:
        """Same shape as get_report."""
        async with self._connect() as db:
            cursor = await db.execute(
                "SELECT o.content, o.generated_at, o.revision != p.revision "
                "FROM outputs o JOIN projects p ON p.id = o.project_id "
                "WHERE o.project_id = ? AND o.kind = ?",
                (project_id, kind),
            )
            row = await cursor.fetchone()
            if not row:
                return None
            return {"report": row[0], "generated_at": row[1], "stale": bool(row[2])}

    # --- Agents ---

    async def create_agent(self, agent: AgentConfig) -> AgentConfig:
        async with self._connect() as db:
            await db.execute(
                "INSERT INTO agents (id, name, role, perspective, system_prompt, stage, temperature, model, conflict_partners, enabled, round, project_id) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (agent.id, agent.name, agent.role, agent.perspective, agent.system_prompt,
                 agent.stage, agent.temperature, agent.model,
                 json.dumps(agent.conflict_partners), int(agent.enabled), agent.round, agent.project_id),
            )
            await db.commit()
        return agent

    async def get_agent(self, agent_id: str) -> AgentConfig | None:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM agents WHERE id = ?", (agent_id,))
            row = await cursor.fetchone()
            if not row:
                return None
            return self._row_to_agent(row)

    async def list_agents(self, stage: int | None = None, project_id: str | None = None) -> list[AgentConfig]:
        query = "SELECT * FROM agents WHERE 1=1"
        params: list[object] = []
        if stage is not None:
            query += " AND stage = ?"
            params.append(stage)
        if project_id is not None:
            query += " AND project_id = ?"
            params.append(project_id)
        else:
            query += " AND project_id IS NULL"
        query += " ORDER BY stage, round, name"
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(query, params)
            rows = await cursor.fetchall()
            return [self._row_to_agent(r) for r in rows]

    async def update_agent(self, agent_id: str, **fields: object) -> None:
        if not fields:
            return
        # Handle conflict_partners specially
        if "conflict_partners" in fields:
            fields["conflict_partners"] = json.dumps(fields["conflict_partners"])
        if "enabled" in fields:
            fields["enabled"] = int(fields["enabled"])
        sets = ", ".join(f"{k} = ?" for k in fields)
        vals = list(fields.values()) + [agent_id]
        async with self._connect() as db:
            await db.execute(f"UPDATE agents SET {sets} WHERE id = ?", vals)
            await db.commit()

    async def delete_agent(self, agent_id: str) -> None:
        async with self._connect() as db:
            await db.execute("DELETE FROM agents WHERE id = ?", (agent_id,))
            await db.commit()

    async def clone_defaults_for_project(self, project: Project) -> list[AgentConfig]:
        """Give a new project its own copy of the default agents."""
        from ..engine.findings import FINDINGS_AGENTS, FINDINGS_STAGE

        project_id = project.id
        defaults = await self.list_agents(project_id=None)
        if project.steps == 4:
            defaults = [a for a in defaults if a.stage < FINDINGS_STAGE] + FINDINGS_AGENTS
        cloned = []
        for agent in defaults:
            clone = agent.model_copy(update={"id": agent.id + f"-{project_id[:6]}", "project_id": project_id})
            await self.create_agent(clone)
            cloned.append(clone)
        return cloned

    @staticmethod
    def _row_to_agent(row: aiosqlite.Row) -> AgentConfig:
        return AgentConfig(
            id=row["id"], name=row["name"], role=row["role"],
            perspective=row["perspective"], system_prompt=row["system_prompt"],
            stage=row["stage"], temperature=row["temperature"], model=row["model"],
            conflict_partners=json.loads(row["conflict_partners"]),
            enabled=bool(row["enabled"]), round=row["round"], project_id=row["project_id"],
        )

    # --- Documents ---

    async def create_document(
        self, doc_id: str, project_id: str, filename: str, content_type: str, extracted_text: str
    ) -> dict:
        async with self._connect() as db:
            await db.execute(
                "INSERT INTO documents (id, project_id, filename, content_type, extracted_text) "
                "VALUES (?, ?, ?, ?, ?)",
                (doc_id, project_id, filename, content_type, extracted_text),
            )
            await db.commit()
        return {
            "id": doc_id,
            "project_id": project_id,
            "filename": filename,
            "content_type": content_type,
            "text_length": len(extracted_text),
        }

    async def list_documents(self, project_id: str) -> list[dict]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT id, project_id, filename, content_type, "
                "LENGTH(extracted_text) as text_length, created_at "
                "FROM documents WHERE project_id = ? ORDER BY created_at", (project_id,)
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def delete_document(self, project_id: str, doc_id: str) -> None:
        async with self._connect() as db:
            await db.execute(
                "DELETE FROM documents WHERE id = ? AND project_id = ?", (doc_id, project_id)
            )
            await db.commit()

    async def get_documents(self, project_id: str) -> list[dict]:
        """Return the id, filename and text of every document in a project."""
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT id, filename, extracted_text FROM documents "
                "WHERE project_id = ? ORDER BY created_at, id",
                (project_id,),
            )
            return [dict(r) for r in await cursor.fetchall()]
