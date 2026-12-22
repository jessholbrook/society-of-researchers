"""Truncated output must fail loudly rather than be patched into something plausible."""

import json

import httpx
import pytest

from sor.engine.conflict_detector import detect_conflicts
from sor.engine.llm_client import LLMClient, LLMError
from sor.models import AgentOutput


def client_returning(text: str, stop_reason: str) -> LLMClient:
    def respond(_):
        body = {"content": [{"type": "text", "text": text}], "stop_reason": stop_reason}
        return httpx.Response(200, json=body)

    llm = LLMClient(api_key="test")
    llm._client = httpx.AsyncClient(
        base_url="https://example.test", transport=httpx.MockTransport(respond)
    )
    return llm


OUTPUTS = [
    AgentOutput(agent_id=n, agent_name=n, stage=1, project_id="p", content="x", status="complete")
    for n in ("A", "B")
]
CUT_OFF = '{"agreements": [{"topic": "a", "summary": "b"}], "disagreements": [{"topic": "c", "su'


async def test_truncated_json_is_rejected():
    with pytest.raises(LLMError, match="cut off"):
        await client_returning(CUT_OFF, "max_tokens").complete_json("s", "u")


async def test_messy_but_complete_json_is_still_repaired():
    data = await client_returning('Sure! {"a": 1,}', "end_turn").complete_json("s", "u")
    assert data == {"a": 1}


async def test_failed_analysis_is_an_error_not_a_finding():
    report = await detect_conflicts(OUTPUTS, client_returning(CUT_OFF, "max_tokens"), 1)
    assert "cut off" in report.error
    assert report.synthesis == ""
    assert report.unresolved_tensions == []


async def test_malformed_analysis_is_an_error():
    bad = json.dumps({"disagreements": [{"summary": "topic is missing"}]})
    report = await detect_conflicts(OUTPUTS, client_returning(bad, "end_turn"), 1)
    assert report.error


async def test_no_disagreement_is_an_accepted_answer():
    calls = []

    class Agreeable(LLMClient):
        async def complete(self, **kwargs):
            calls.append(kwargs)
            return json.dumps({"disagreements": [], "synthesis": "They broadly agree."})

    report = await detect_conflicts(OUTPUTS, Agreeable(api_key="test"), 1)
    assert report.disagreements == [] and not report.error
    assert report.synthesis == "They broadly agree."
    assert len(calls) == 1  # no second pass that goes looking for conflict
