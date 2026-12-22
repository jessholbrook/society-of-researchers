import asyncio
import json

import httpx
import pytest

from sor import main
from sor.config import settings
from sor.engine.llm_client import LLMClient, LLMError

DEBATE = {
    "agreements": [{"topic": "Agreed", "summary": "AI-AGREEMENT"}],
    "disagreements": [{"topic": "Scope", "summary": "AI-DISAGREEMENT"}],
    "within_agent_contradictions": ["contradiction"],
    "evidence_chain_breaks": ["unsourced"],
    "synthesis": "AI-SYNTHESIS",
}


class FakeLLM:
    """Stands in for LLMClient.complete and records every call."""

    def __init__(self):
        self.calls: list[tuple[str, str]] = []
        self.gate = asyncio.Event()  # agents wait here when `hold` is set
        self.hold = False
        self.fail_agents = False
        self.delays: dict[str, float] = {}

    async def complete(self, system_prompt, user_message, **_):
        self.calls.append((system_prompt, user_message))
        if "conflict analyst" in system_prompt:
            return json.dumps(DEBATE)
        if "report writer" in system_prompt:
            await asyncio.sleep(0.02)
            return f"REPORT {self.count('report writer')}"
        if self.hold:
            await self.gate.wait()
        for name, delay in self.delays.items():
            if name in system_prompt:
                await asyncio.sleep(delay)
        if self.fail_agents:
            raise LLMError("no credit")
        return "AGENT-OUTPUT"

    def count(self, text: str) -> int:
        return sum(text in system for system, _ in self.calls)

    def last_message(self, text: str) -> str:
        return [user for system, user in self.calls if text in system][-1]


@pytest.fixture
def llm(monkeypatch):
    fake = FakeLLM()
    monkeypatch.setattr(LLMClient, "complete", lambda self, *a, **k: fake.complete(*a, **k))
    return fake


@pytest.fixture
async def client(tmp_path, monkeypatch, llm):
    monkeypatch.setattr(settings, "database_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "app_password", "")
    async with main.lifespan(main.app):
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            yield c


@pytest.fixture
async def project(client):
    res = await client.post("/api/projects", json={"name": "P", "research_question": "Q"})
    return f"/api/projects/{res.json()['id']}"


@pytest.fixture
def run_stage(client, project):
    async def run(stage: int = 1, query: str = ""):
        res = await client.get(f"{project}/stages/{stage}/run{query}")
        assert res.status_code == 200, res.text
        events = []
        for frame in res.text.replace("\r\n", "\n").split("\n\n"):
            fields = dict(line.split(": ", 1) for line in frame.split("\n") if ": " in line)
            if fields.get("event"):
                events.append((fields["event"], json.loads(fields["data"])))
        return events

    return run
