"""Requests must suit the current models, and still work on the previous ones."""

import json

import httpx
import pytest

from sor import main
from sor.config import DEFAULT_MODEL
from sor.engine.llm_client import THINKING_ALLOWANCE, LLMClient, LLMError


def llm_returning(**body):
    requests = []

    def respond(request):
        requests.append(request)
        return httpx.Response(200, json=body)

    llm = LLMClient(api_key="test")
    llm._client = httpx.AsyncClient(
        base_url="https://example.test", transport=httpx.MockTransport(respond)
    )
    return llm, requests


# Current models start with a thinking block, whose text is empty by default.
ANSWER = [{"type": "thinking", "thinking": "", "signature": "x"}, {"type": "text", "text": "hi"}]


@pytest.mark.parametrize(
    "model, fallback",
    [(DEFAULT_MODEL, True), ("claude-haiku-5-5", False), ("claude-haiku-4-5-20251001", False)],
)
async def test_request_shape(model, fallback):
    llm, requests = llm_returning(stop_reason="end_turn", content=ANSWER)
    assert await llm.complete("s", "u", model=model) == "hi"
    result = await llm.research("s", "u", model=model, max_tokens=1200)
    assert [p.text for p in result.parts] == ["hi"]

    for request in requests:
        body = json.loads(request.content)
        # Rejected by the current models, or by Haiku 4.5.
        assert not {"temperature", "top_p", "top_k", "thinking", "output_config"} & body.keys()
        assert (body.get("fallbacks") == "default") is fallback
        assert ("anthropic-beta" in request.headers) is fallback
    # A small answer limit must not be used up by thinking.
    assert body["max_tokens"] == 1200 + THINKING_ALLOWANCE


@pytest.mark.parametrize("details, reason", [({"category": "bio"}, r"\(bio\)"), (None, "request\\.")])
async def test_refusals_are_explained(details, reason):
    llm, _ = llm_returning(stop_reason="refusal", stop_details=details, content=[])
    with pytest.raises(LLMError, match=f"safety filter declined this {'request ' if details else ''}{reason}"):
        await llm.complete("s", "u")


async def test_existing_agents_move_to_the_new_model(client, project):
    db = main.app_state["db"]
    pid = project.rsplit("/", 1)[1]
    first, second, *_ = await db.list_agents(project_id=pid)
    await db.update_agent(first.id, model="claude-sonnet-4-6")
    await db.update_agent(second.id, model="custom")
    await db.initialize()
    assert (await db.get_agent(first.id)).model == DEFAULT_MODEL
    assert (await db.get_agent(second.id)).model == "custom"


async def test_search_prompt_gives_the_date(client, project, run_stage, llm):
    await run_stage(1)
    await client.post(f"{project}/stages/1/approve")
    await run_stage(2)
    assert "Today's date is" in llm.last_message("The Archivist")
    assert "Today's date is" not in llm.calls[0][1]
