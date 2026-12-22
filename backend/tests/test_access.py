"""The owner has the password. Visitors can only read published projects."""

import asyncio

import pytest

from sor import main
from sor.auth import VISITOR_ROUTES
from sor.config import settings

OWNER = {"Authorization": "Bearer s3cret"}


@pytest.fixture
def locked(monkeypatch):
    monkeypatch.setattr(settings, "app_password", "s3cret")


@pytest.fixture
async def published(client, project):
    await client.put(project, json={"public": True})
    return project


def every_route(project_id: str) -> list[tuple[str, str, str]]:
    """(method, route, a real URL for it), for the whole API."""
    routes = []
    for route, methods in main.app.openapi()["paths"].items():
        url = (route.replace("{project_id}", project_id).replace("{stage_number}", "1")
               .replace("{kind}", "brief").replace("{agent_id}", "x").replace("{doc_id}", "x"))
        assert "{" not in url, route
        routes += [(method.upper(), route, url) for method in methods]
    assert len(routes) > 25
    return routes


async def statuses(client, project_id):
    return {(m, route): (await client.request(m, url)).status_code
            for m, route, url in every_route(project_id)}


async def test_visitors_can_only_read_a_published_project(client, published, locked, llm):
    allowed = {key for key, status in (await statuses(client, published.split("/")[-1])).items()
               if status != 401}
    assert allowed == {("GET", r) for r in VISITOR_ROUTES} | {("GET", "/api/health")}
    assert llm.calls == []
    assert (await client.get(published, headers=OWNER)).status_code == 200


async def test_private_and_missing_projects_look_the_same(client, project, locked):
    private = await statuses(client, project.split("/")[-1])
    assert private == await statuses(client, "nope")
    assert {r for (_, r), status in private.items() if status != 401} == {
        "/api/session", "/api/projects", "/api/health"}
    assert (await client.get("/api/projects")).json() == []


async def test_projects_are_private_until_published_and_can_be_hidden_again(client, project, locked):
    assert (await client.get(project)).status_code == 401
    await client.put(project, json={"public": True}, headers=OWNER)
    assert len((await client.get("/api/projects")).json()) == 1
    await client.put(project, json={"public": False}, headers=OWNER)
    assert (await client.get(project)).status_code == 401


async def test_wrong_password_is_refused_even_for_public_pages(client, published, locked):
    wrong = {"Authorization": "Bearer nope"}
    for path in ("/api/session", "/api/projects", published):
        assert (await client.get(path, headers=wrong)).status_code == 401


async def test_session_says_who_can_edit(client, monkeypatch):
    assert (await client.get("/api/session")).json() == {"can_edit": True}
    monkeypatch.setattr(settings, "app_password", "s3cret")
    assert (await client.get("/api/session")).json() == {"can_edit": False}
    assert (await client.get("/api/session", headers=OWNER)).json() == {"can_edit": True}


async def test_visitors_do_not_get_agent_instructions(client, published, locked):
    seen = (await client.get(f"{published}/agents")).json()
    own = (await client.get(f"{published}/agents", headers=OWNER)).json()
    assert seen and all(a["system_prompt"] == "" for a in seen)
    assert all(a["system_prompt"] for a in own)


async def test_visitors_see_saved_results_during_a_run(client, published, run_stage, llm, locked):
    llm.hold = True
    run = asyncio.create_task(client.get(f"{published}/stages/1/run", headers=OWNER))
    while not llm.calls:
        await asyncio.sleep(0.01)
    assert (await client.get(f"{published}/stages/1", headers=OWNER)).json()["status"] == "running"
    assert (await client.get(f"{published}/stages/1")).json() is None
    assert (await client.get(published)).json()["stage_results"] == []
    llm.gate.set()
    await run
    assert (await client.get(f"{published}/stages/1")).json()["status"] == "complete"


async def test_projects_can_be_renamed_but_not_to_nothing(client, project):
    await client.put(project, json={"name": "Better"})
    assert (await client.put(project, json={"name": ""})).status_code == 422
    assert (await client.get(project)).json()["name"] == "Better"


async def test_changing_the_context_marks_outputs_out_of_date(client, project, run_stage):
    await run_stage(1)
    await client.post(f"{project}/report")
    context = (await client.get(project)).json()["context"]
    await client.put(project, json={"name": "New name", "folder": "", "context": context})
    assert (await client.get(f"{project}/report")).json()["stale"] is False
    await client.put(project, json={"context": "An example company"})
    assert (await client.get(f"{project}/report")).json()["stale"] is True


async def test_an_approved_stage_can_be_run_again_and_keeps_the_notes(client, project, run_stage):
    await run_stage(1)
    await client.put(f"{project}/stages/1/override", json={"content": "", "notes": "Mind the gap"})
    await client.post(f"{project}/stages/1/approve")
    await run_stage(1)
    stage = (await client.get(f"{project}/stages/1")).json()
    assert (stage["status"], stage["human_notes"]) == ("complete", "Mind the gap")
