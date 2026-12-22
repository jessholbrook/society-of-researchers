"""Four-step projects: critics that read the others' work, and outputs on request."""

import asyncio

import aiosqlite
import pytest

from sor.engine.findings import FINDINGS_AGENTS
from sor.engine.llm_client import Citation, LLMError, TextPart
from sor.engine import outputs
from sor.store.database import Database

INTERPRETERS = {a.name for a in FINDINGS_AGENTS if a.round == 1}
CRITICS = {a.name for a in FINDINGS_AGENTS if a.round == 2}


@pytest.fixture
async def project(client):
    res = await client.post(
        "/api/projects", json={"name": "P", "research_question": "Q", "steps": 4}
    )
    return f"/api/projects/{res.json()['id']}"


@pytest.fixture
def approve(client, project, run_stage):
    async def go(*stages):
        for n in stages:
            await run_stage(n)
            res = await client.post(f"{project}/stages/{n}/approve")
            assert res.status_code == 200, res.text
        return res.json()

    return go


async def test_six_stages_stay_the_default(client):
    """The iOS app doesn't say how many steps it wants, and only knows six."""
    created = (await client.post("/api/projects", json={"name": "P", "research_question": "Q"})).json()
    assert created["steps"] == 6
    agents = (await client.get("/api/agents", params={"project_id": created["id"]})).json()
    assert {a["stage"] for a in agents} == {1, 2, 3, 4, 5, 6}
    assert {a["round"] for a in agents} == {1}


async def test_four_step_panel(client, project):
    agents = (await client.get("/api/agents", params={"project_id": project.split("/")[-1]})).json()
    assert {a["stage"] for a in agents} == {1, 2, 3}
    findings = [a for a in agents if a["stage"] == 3]
    assert {a["name"] for a in findings if a["round"] == 2} == CRITICS
    assert {a["name"] for a in findings if a["round"] == 1} == INTERPRETERS


async def test_critics_run_last_and_read_the_others(approve, run_stage, llm, client, project):
    await approve(1, 2)
    llm.delays = {"The Coder": 0.05}
    events = await run_stage(3)

    names = [d["agent_name"] for e, d in events if e == "agent_complete"]
    assert set(names[:4]) == INTERPRETERS and set(names[4:]) == CRITICS

    seen = llm.last_message("You are The Verifier")
    assert "The other agents' analyses from this stage" in seen
    assert all(f"## {name}\n\nAGENT-OUTPUT" in seen for name in INTERPRETERS)
    assert not any(f"## {name}\n" in seen for name in CRITICS)
    assert "The other agents' analyses" not in llm.last_message("You are The Coder")
    assert "The Verifier (CRITIC)" in llm.last_message("conflict analyst")

    # Critics are announced as waiting, then again when they start.
    waits = [d["waiting"] for e, d in events if e == "agent_start" and d["agent_name"] == "The Verifier"]
    assert waits == [True, False]

    saved = (await client.get(f"{project}/stages/3")).json()["agent_outputs"]
    assert {o["agent_name"] for o in saved if o["round"] == 2} == CRITICS


async def test_critics_do_not_run_with_nothing_to_critique(approve, run_stage, llm):
    await approve(1, 2)
    llm.fail_agents = True
    events = await run_stage(3)
    assert llm.count("You are The Verifier") == 0
    assert events[-1][1]["status"] == "error"


async def test_a_critic_may_repeat_a_tag_from_the_work_it_read(client, project, run_stage, llm):
    agents = (await client.get("/api/agents", params={"project_id": project.split("/")[-1], "stage": 2})).json()
    skeptic = next(a for a in agents if a["name"] == "The Skeptic")
    assert (await client.put(f"/api/agents/{skeptic['id']}", json={"round": 2})).status_code == 200
    await run_stage(1)
    await client.post(f"{project}/stages/1/approve")
    llm.parts = [
        TextPart("Found", [Citation("T", "quote", url="https://a.test")]),
        TextPart(" and [S1]."),
    ]
    await run_stage(2)
    outs = {o["agent_name"]: o for o in (await client.get(f"{project}/stages/2")).json()["agent_outputs"]}
    assert "[unknown source]" in outs["The Archivist"]["content"]  # a guess
    assert "[unknown source]" not in outs["The Skeptic"]["content"]  # it was shown S1
    assert '[S1] T (https://a.test)' in llm.last_message("You are The Skeptic")


async def test_stops_after_findings(approve, client, project):
    assert await approve(1, 2, 3) == {"ok": True, "complete": True}
    saved = (await client.get(project)).json()
    assert (saved["state"], saved["current_stage"]) == ("complete", 4)
    assert (await client.get(f"{project}/stages/4/run")).status_code == 400


async def test_outputs_need_approved_findings(approve, run_stage, client, project, llm):
    await approve(1, 2)
    await run_stage(3)
    for path in ("report", "outputs/brief"):
        res = await client.post(f"{project}/{path}")
        assert res.status_code == 400 and "Findings" in res.json()["detail"]
    assert llm.count("report writer") == 0


async def test_outputs_are_saved_separately_and_go_stale(approve, client, project, llm):
    await approve(1, 2, 3)
    assert (await client.get(f"{project}/outputs/brief")).json()["report"] is None
    await client.post(f"{project}/outputs/brief")
    await client.post(f"{project}/report")
    assert "## Stage 3: Findings" in llm.last_message("report writer")
    assert "The Verifier (critic)" in llm.last_message("report writer")

    brief = (await client.get(f"{project}/outputs/brief")).json()
    assert (brief["report"], brief["stale"], brief["generating"]) == ("AGENT-OUTPUT", False, False)
    assert (await client.get(f"{project}/report")).json()["report"] == "REPORT 1"
    assert (await client.get(f"{project}/outputs/decisions")).json()["report"] is None
    assert (await client.get(f"{project}/outputs/poem")).status_code == 422

    await client.put(f"{project}/stages/3/override", json={"content": "Mine"})
    assert (await client.get(f"{project}/outputs/brief")).json()["stale"] is True


async def test_concept_critics_read_the_concepts(approve, client, project, llm):
    await approve(1, 2, 3)
    text = (await client.post(f"{project}/outputs/concepts")).json()["report"]
    assert text.index("# Concepts") < text.index("# Could it be built?") < text.index("# Would people want it?")
    for critic in ("feasibility critic", "experience critic"):
        assert "# Concepts to critique\n\nAGENT-OUTPUT" in llm.last_message(critic)


async def test_a_failed_concept_check_says_so(approve, client, project, llm, monkeypatch):
    await approve(1, 2, 3)
    real = outputs._ask

    async def flaky(client_, prompt, message):
        if prompt == outputs.FEASIBILITY_PROMPT:
            raise LLMError("no credit")
        return await real(client_, prompt, message)

    monkeypatch.setattr(outputs, "_ask", flaky)
    text = (await client.post(f"{project}/outputs/concepts")).json()["report"]
    assert "AGENT-OUTPUT" in text and "This check failed" in text


async def test_reopening_the_page_finds_a_generation_in_progress(approve, client, project, llm):
    await approve(1, 2, 3)
    llm.hold = True
    request = asyncio.create_task(client.post(f"{project}/outputs/decisions"))
    await asyncio.sleep(0.05)
    assert (await client.get(f"{project}/outputs/decisions")).json()["generating"] is True
    assert (await client.get(f"{project}/outputs/brief")).json()["generating"] is False
    llm.gate.set()
    await request
    assert (await client.get(f"{project}/outputs/decisions")).json()["generating"] is False


async def test_six_stage_projects_have_only_a_report(client):
    created = (await client.post("/api/projects", json={"name": "P", "research_question": "Q"})).json()
    assert (await client.post(f"/api/projects/{created['id']}/outputs/brief")).status_code == 400


async def test_existing_projects_keep_six_stages(tmp_path):
    """A database from before this change opens, and its projects are unchanged."""
    path = str(tmp_path / "old.db")
    async with aiosqlite.connect(path) as db:
        await db.executescript(
            "CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT NOT NULL, research_question TEXT NOT NULL,"
            " context TEXT DEFAULT '', folder TEXT DEFAULT '', state TEXT DEFAULT 'draft',"
            " current_stage INTEGER DEFAULT 1, created_at TEXT, updated_at TEXT);"
            "INSERT INTO projects VALUES ('old', 'N', 'Q', '', '', 'in_progress', 5, 'x', 'x');"
        )
    db = Database(path)
    await db.initialize()
    await db.initialize()
    project = await db.get_project("old")
    assert (project.steps, project.last_stage, project.current_stage) == (6, 6, 5)


async def test_failed_critics_are_named_downstream(approve, client, project, llm, monkeypatch):
    research = llm.research

    async def verifier_fails(system_prompt, *args, **kwargs):
        if "You are The Verifier" in system_prompt:
            raise LLMError("no text")
        return await research(system_prompt, *args, **kwargs)

    monkeypatch.setattr(llm, "research", verifier_fails)
    await approve(1, 2, 3)
    report = (await client.post(f"{project}/report")).json()["report"]
    assert report.startswith("> **Incomplete:**") and "The Verifier (Findings)" in report
    assert "never done: The Verifier" in llm.last_message("report writer")

    # Their own version replaces the panel, so a missing agent no longer matters.
    await client.put(f"{project}/stages/3/override", json={"content": "MINE"})
    assert "Incomplete" not in (await client.post(f"{project}/report")).json()["report"]


async def test_critics_see_every_quote_and_get_more_room(approve, client, project, run_stage, llm, monkeypatch):
    research, room = llm.research, {}

    async def spy(system_prompt, *args, max_tokens, **kwargs):
        room[system_prompt.split(".")[0].split(",")[0].removeprefix("You are ")] = max_tokens
        return await research(system_prompt, *args, **kwargs)

    monkeypatch.setattr(llm, "research", spy)
    await approve(1)
    quotes = [f"passage {n} " + "x" * 300 + f" end {n}" for n in range(6)]
    llm.parts = [
        TextPart("Claim.", [Citation(title="T", quote=q, url="https://a.test") for q in quotes])
    ]
    await approve(2)
    await run_stage(3)
    seen = llm.last_message("You are The Verifier")
    assert all(q in seen for q in quotes)
    assert room["The Verifier"] == 2 * room["The Coder"]
