"""The promises the product makes: the human has the last word, disagreement
stays visible, and work isn't lost."""

import asyncio

from sor import main
from sor.config import settings

OVERRIDE = {"content": "HUMAN-VERSION", "notes": "HUMAN-NOTE"}


# --- The human has the last word ---


async def test_override_replaces_ai_text_in_next_stage(client, project, run_stage, llm):
    await run_stage(1)
    await client.put(f"{project}/stages/1/override", json=OVERRIDE)
    await client.post(f"{project}/stages/1/approve")
    await run_stage(2)

    seen = llm.last_message("The Archivist")
    assert "HUMAN-VERSION" in seen
    assert "HUMAN-NOTE" in seen
    assert "AI-SYNTHESIS" not in seen
    assert "AGENT-OUTPUT" not in seen


async def test_without_override_next_stage_sees_ai_text(client, project, run_stage, llm):
    await run_stage(1)
    await client.post(f"{project}/stages/1/approve")
    await run_stage(2)

    seen = llm.last_message("The Archivist")
    assert "AI-SYNTHESIS" in seen
    assert "AGENT-OUTPUT" in seen


async def test_override_replaces_ai_text_in_report(client, project, run_stage, llm):
    await run_stage(1)
    await client.put(f"{project}/stages/1/override", json=OVERRIDE)
    await client.post(f"{project}/report")

    seen = llm.last_message("report writer")
    assert "HUMAN-VERSION" in seen
    assert "HUMAN-NOTE" in seen
    for overridden in ("AI-SYNTHESIS", "AGENT-OUTPUT", "AI-AGREEMENT"):
        assert overridden not in seen
    assert "AI-DISAGREEMENT" in seen  # kept, as a record of the debate


async def test_rerun_keeps_override(client, project, run_stage):
    await run_stage(1)
    before = (await client.get(f"{project}/stages/1")).json()
    await client.put(f"{project}/stages/1/override", json=OVERRIDE)
    await run_stage(1)

    after = (await client.get(f"{project}/stages/1")).json()
    assert after["id"] != before["id"]
    assert after["human_override"] == "HUMAN-VERSION"
    assert after["human_notes"] == "HUMAN-NOTE"


async def test_override_can_be_cleared(client, project, run_stage):
    await run_stage(1)
    await client.put(f"{project}/stages/1/override", json=OVERRIDE)
    await client.put(f"{project}/stages/1/override", json={"content": " ", "notes": ""})
    assert (await client.get(f"{project}/stages/1")).json()["human_override"] is None


# --- Runs survive, and report honestly ---


async def wait_until(condition):
    async with asyncio.timeout(3):
        while not await condition():
            await asyncio.sleep(0.01)


async def test_run_finishes_after_client_disconnects(client, project, run_stage, llm):
    llm.hold = True
    request = asyncio.create_task(run_stage(1))

    async def running():
        res = (await client.get(f"{project}/stages/1")).json()
        return bool(res) and res["status"] == "running"

    await wait_until(running)
    request.cancel()
    await asyncio.gather(request, return_exceptions=True)
    llm.gate.set()

    async def complete():
        return (await client.get(f"{project}/stages/1")).json()["status"] == "complete"

    await wait_until(complete)


async def test_second_viewer_joins_the_same_run(client, project, run_stage, llm):
    llm.hold = True
    first = asyncio.create_task(run_stage(1))

    async def started():
        return llm.count("The Scoper") > 0

    await wait_until(started)
    second = asyncio.create_task(run_stage(1, "?attach=true"))
    await asyncio.sleep(0.05)
    assert (await client.post(f"{project}/stages/1/approve")).status_code == 409
    llm.gate.set()

    assert await first == await second
    assert llm.count("conflict analyst") == 1


async def test_attach_never_starts_a_run(client, project, llm):
    res = await client.get(f"{project}/stages/1/run?attach=true")
    assert res.status_code == 409
    assert llm.calls == []


async def test_agents_report_as_they_finish(run_stage, llm, monkeypatch):
    monkeypatch.setattr(settings, "agent_max_concurrency", 8)
    llm.delays = {"You are The Assumption Breaker": 0.15}
    events = await run_stage(1)

    done = [data for name, data in events if name == "agent_complete"]
    assert done[-1]["agent_name"] == "The Assumption Breaker"
    assert done[0]["timestamp"] < done[-1]["timestamp"]
    assert done[0]["content"] == "AGENT-OUTPUT"


async def test_debate_event_carries_the_full_analysis(run_stage):
    debate = dict(await run_stage(1))["conflict_complete"]
    assert debate["evidence_chain_breaks"] == ["unsourced"]
    assert debate["within_agent_contradictions"] == ["contradiction"]
    assert debate["disagreements"][0]["topic"] == "Scope"


async def test_failed_rerun_keeps_the_good_result(client, project, run_stage, llm):
    await run_stage(1)
    before = (await client.get(f"{project}/stages/1")).json()
    llm.fail_agents = True
    name, data = (await run_stage(1))[-1]

    assert name == "stage_complete"
    assert "no credit" in data["error"]
    assert (await client.get(f"{project}/stages/1")).json() == before


async def test_shutdown_lets_a_run_finish(client, project, run_stage, llm):
    llm.hold = True
    request = asyncio.create_task(run_stage(1))

    async def started():
        return llm.count("The Scoper") > 0

    await wait_until(started)
    stopping = asyncio.create_task(main.app_state["runs"].shutdown(3))
    await asyncio.sleep(0)
    llm.gate.set()
    await stopping
    await request
    assert (await client.get(f"{project}/stages/1")).json()["status"] == "complete"


# --- Reports ---


async def test_report_is_saved_and_reading_it_is_free(client, project, run_stage, llm):
    await run_stage(1)
    assert (await client.get(f"{project}/report")).json()["report"] is None
    await client.post(f"{project}/report")

    for _ in range(2):
        saved = (await client.get(f"{project}/report")).json()
        assert saved["report"] == "REPORT 1"
        assert saved["stale"] is False
    assert llm.count("report writer") == 1


async def test_report_goes_stale_when_a_stage_changes(client, project, run_stage):
    await run_stage(1)
    await client.post(f"{project}/report")
    await client.put(f"{project}/stages/1/override", json=OVERRIDE)
    assert (await client.get(f"{project}/report")).json()["stale"] is True


async def test_concurrent_report_requests_share_one_call(client, project, run_stage, llm):
    await run_stage(1)
    await asyncio.gather(*(client.post(f"{project}/report") for _ in range(3)))
    assert llm.count("report writer") == 1


# --- Login ---


async def test_password_protects_everything_but_health(client, project, monkeypatch):
    monkeypatch.setattr(settings, "app_password", "s3cret")
    paths = ["/api/projects", project, f"{project}/stages/1/run", f"{project}/report",
             "/api/agents", f"{project}/documents"]
    for path in paths:
        assert (await client.get(path)).status_code == 401, path
    wrong = {"Authorization": "Bearer nope"}
    assert (await client.get("/api/projects", headers=wrong)).status_code == 401
    right = {"Authorization": "Bearer s3cret"}
    assert (await client.get("/api/projects", headers=right)).status_code == 200
    assert (await client.get("/api/health")).status_code == 200
