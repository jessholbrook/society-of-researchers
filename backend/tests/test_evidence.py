"""Source tags must only ever point at something an agent was really shown."""

import io
import json
import zipfile

import httpx
import pytest

from sor.config import settings
from sor.engine.documents import DocumentError, extract_text
from sor.engine.llm_client import CUT_OFF_NOTE, Citation, Completion, LLMClient, LLMError, TextPart
from sor.engine.sources import link_report

A, B = "https://a.test/x_(y)", "https://b.test"


def web(text: str, url: str, quote: str = "quoted") -> TextPart:
    return TextPart(text, [Citation(title=f"Page {url}", quote=quote, url=url)])


async def approve(client, project, *stages):
    for n in stages:
        assert (await client.post(f"{project}/stages/{n}/approve")).status_code == 200


async def upload(client, project, name="notes.txt", raw=b"Users quit at step 3."):
    return await client.post(f"{project}/documents", files={"file": (name, raw)})


# --- Talking to the API ---


def llm_with(*responses):
    """A client that returns these responses in turn, and records requests."""
    requests, queue = [], list(responses)

    def respond(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=queue.pop(0) if len(queue) > 1 else queue[0])

    llm = LLMClient(api_key="test")
    llm._client = httpx.AsyncClient(
        base_url="https://example.test", transport=httpx.MockTransport(respond)
    )
    return llm, requests


def text(value, *citations):
    return {"type": "text", "text": value, "citations": list(citations)}


def search(id, query, content=()):
    return [
        {"type": "server_tool_use", "id": id, "name": "web_search", "input": {"query": query}},
        {"type": "web_search_tool_result", "tool_use_id": id, "content": content or []},
    ]


WEB_CITE = {
    "type": "web_search_result_location", "url": A, "title": "Page A",
    "encrypted_index": "x", "cited_text": "40% drop off",
}
DOC_CITE = {
    "type": "char_location", "cited_text": "Users quit", "document_index": 1,
    "document_title": "ignored", "start_char_index": 0, "end_char_index": 10,
}
DOCS = [
    {"id": "d0", "filename": "a.txt", "extracted_text": "A"},
    {"id": "d1", "filename": "b.txt", "extracted_text": "Users quit"},
]


async def test_research_request_and_paused_turn():
    first = [text("Let me search."), *search("1", "drop off")]
    second = [text("Drop off is "), text("40%", WEB_CITE), text(" and "), text("real", DOC_CITE)]
    llm, requests = llm_with(
        {"stop_reason": "pause_turn", "content": first},
        {"stop_reason": "end_turn", "content": second},
    )
    result = await llm.research("s", "u", documents=DOCS, max_searches=3)

    assert "".join(p.text for p in result.parts) == "Drop off is 40% and real"
    assert result.searches == ["drop off"]
    assert result.parts[1].citations[0].url == A
    assert result.parts[3].citations[0].document_id == "d1"

    content = requests[0]["messages"][0]["content"]
    assert [b["type"] for b in content] == ["document", "document", "text"]
    assert all(b["citations"] == {"enabled": True} for b in content[:2])
    assert requests[0]["tools"][0]["max_uses"] == 3
    # The paused turn goes back exactly as it came.
    assert requests[1]["messages"][1] == {"role": "assistant", "content": first}


async def test_no_search_tool_unless_allowed():
    llm, requests = llm_with({"stop_reason": "end_turn", "content": [text("hi")]})
    await llm.research("s", "u")
    assert "tools" not in requests[0]


async def test_writing_between_searches_is_kept_and_failures_are_shown():
    error = {"type": "web_search_tool_result_error", "error_code": "unavailable"}
    blocks = [text("## Part one\nBody"), *search("1", "q", error), text("## Part two")]
    llm, _ = llm_with({"stop_reason": "max_tokens", "content": blocks})
    result = await llm.research("s", "u", max_searches=1)
    assert "".join(p.text for p in result.parts) == "## Part one\nBody\n\n## Part two" + CUT_OFF_NOTE
    assert result.searches == ["q (failed: unavailable)"]


async def test_endless_pausing_and_empty_answers_are_errors():
    llm, _ = llm_with({"stop_reason": "pause_turn", "content": search("1", "q")})
    with pytest.raises(LLMError, match="too many steps"):
        await llm.research("s", "u", max_searches=1)
    llm, _ = llm_with({"stop_reason": "end_turn", "content": search("1", "q")})
    with pytest.raises(LLMError, match="no text"):
        await llm.research("s", "u", max_searches=1)


async def test_an_agent_that_only_thought_gets_one_more_try_with_more_room():
    thought = {"stop_reason": "max_tokens", "content": [{"type": "thinking", "thinking": ""}]}
    llm, requests = llm_with(thought, {"stop_reason": "end_turn", "content": [text("done")]})
    result = await llm.research("s", "u")
    assert [p.text for p in result.parts] == ["done"]
    assert requests[1]["max_tokens"] > requests[0]["max_tokens"]
    assert requests[1]["messages"] == requests[0]["messages"]

    llm, requests = llm_with(thought)
    with pytest.raises(LLMError, match="no text"):
        await llm.research("s", "u")
    assert len(requests) == 2


# --- Tags through a run ---


async def test_sources_are_tagged_numbered_and_saved(client, project, run_stage, llm):
    llm.parts = [
        TextPart("Invented [S9]. "), web("Real\n", A), web("| cell |\n", B), web("Again", A, "other"),
    ]
    llm.searches = ["q"]
    llm.synthesis = "Real [S1], made up [S77]."
    events = await run_stage()
    outputs = (await client.get(f"{project}/stages/1")).json()["agent_outputs"]
    for o in outputs:
        assert o["content"] == (
            "Invented [unknown source]. Real [S1]\n| cell [S2] |\nAgain [S1]"
        )
        assert [(s["id"], s["url"]) for s in o["sources"]] == [("S1", A), ("S2", B)]
        assert o["sources"][0]["quotes"] == ["quoted", "other"]
        assert o["searches"] == ["q"]
    live = [d for name, d in events if name == "agent_complete"]
    assert live[0]["sources"] == outputs[0]["sources"]
    report = (await client.get(f"{project}/stages/1")).json()["conflict_report"]
    assert report["synthesis"] == "Real [S1], made up [unknown source]."


async def test_later_stage_carries_tags_and_never_reuses_a_number(client, project, run_stage, llm):
    llm.parts = [web("Fact", A)]
    await run_stage(1)
    await approve(client, project, 1)
    llm.parts = [TextPart("Built on [S1]. "), web("New", B)]
    await run_stage(2)
    assert '[S1] Page' in llm.last_message("The Archivist")  # shown the source list
    out = (await client.get(f"{project}/stages/2")).json()["agent_outputs"][0]
    assert out["content"] == "Built on [S1]. New [S2]"
    assert [(s["id"], s["url"]) for s in out["sources"]] == [("S1", A), ("S2", B)]


async def test_guessing_another_agents_tag_does_not_count(client, project, run_stage, llm):
    # Every agent cites A as S1, so by the second agent S1 exists in this run.
    llm.parts = [TextPart("Guess [S1]. "), web("Real", A)]
    await run_stage()
    outputs = (await client.get(f"{project}/stages/1")).json()["agent_outputs"]
    assert len(outputs) > 1
    assert {o["content"] for o in outputs} == {"Guess [unknown source]. Real [S1]"}


async def test_typed_citations_are_exposed_but_ranges_are_not(client, project, run_stage, llm):
    said = "Pilots missed it. [33-38] And [2-7, 3-3]. See [1-2](https://x.test). 95% CI [12-16]."
    await run_stage(1)
    await approve(client, project, 1)
    llm.parts = [TextPart(said)]
    llm.searches = ["q"]
    await run_stage(2)
    outputs = (await client.get(f"{project}/stages/2")).json()["agent_outputs"]
    assert outputs[0]["content"] == (
        "Pilots missed it. [unknown source] And [unknown source]. "
        "See [1-2](https://x.test). 95% CI [12-16]."
    )
    llm.searches = []  # it looked nothing up, so [12-16] is a range
    llm.parts = [TextPart("Recruit [12-16] people.")]
    await run_stage(1)
    outputs = (await client.get(f"{project}/stages/1")).json()["agent_outputs"]
    assert outputs[0]["content"] == "Recruit [12-16] people."


@pytest.mark.parametrize("retry", ["cites", "types again", "fails"])
async def test_an_agent_that_types_citations_is_asked_again(client, project, run_stage, llm, monkeypatch, retry):
    notes = []

    async def research(system_prompt, user_message, **_):
        again = "typed its citations by hand" in user_message
        notes.append(again)
        if again and retry == "fails":
            raise LLMError("down")
        if again and retry == "cites":
            return Completion([web("Sourced.", A)], ["q"])
        return Completion([TextPart("Typed. [33-38]")], ["q"])

    await run_stage(1)
    await approve(client, project, 1)
    monkeypatch.setattr(llm, "research", research)
    await run_stage(2)
    outputs = (await client.get(f"{project}/stages/2")).json()["agent_outputs"]
    want = "Sourced. [S1]" if retry == "cites" else "Typed. [unknown source]"
    assert {o["content"] for o in outputs} == {want}
    assert all(o["status"] == "complete" for o in outputs)
    assert notes.count(True) == notes.count(False) == len(outputs)  # once each, never more


async def test_a_source_number_never_changes_meaning(client, project, run_stage, llm):
    llm.parts = [web("One", A)]
    await run_stage()
    await client.put(f"{project}/stages/1/override", json={"content": "Mine [S1]"})
    llm.parts = [TextPart("nothing cited")]
    await run_stage()  # S1's agents are gone, but the researcher still cites it
    llm.parts = [web("Two", B)]
    await run_stage()
    stage = (await client.get(f"{project}/stages/1")).json()
    assert [(s["id"], s["url"]) for s in stage["kept_sources"]] == [("S1", A)]
    assert stage["agent_outputs"][0]["content"] == "Two [S2]"
    await approve(client, project, 1)
    await run_stage(2)
    assert A in llm.last_message("The Archivist")


async def test_only_stage_two_searches_and_the_switch_works(client, project, run_stage, llm):
    await run_stage(1)
    assert {n for _, _, n in llm.research_calls} == {0}
    await approve(client, project, 1)
    llm.research_calls.clear()
    await run_stage(2)
    assert {n for _, _, n in llm.research_calls} == {settings.web_search_max_uses}
    assert "You can search the web" in llm.last_message("The Archivist")

    await client.put(project, json={"web_search": False})
    assert (await client.get(project)).json()["web_search"] is False
    llm.research_calls.clear()
    await run_stage(2)
    assert {n for _, _, n in llm.research_calls} == {0}
    assert "you have no evidence to report" in llm.last_message("The Archivist")


async def test_override_forwards_only_the_sources_it_keeps(client, project, run_stage, llm):
    llm.parts = [web("One", A), web("Two", B)]
    await run_stage(1)
    await client.put(f"{project}/stages/1/override", json={"content": "Mine [S2]"})
    await approve(client, project, 1)
    await run_stage(2)
    message = llm.last_message("The Archivist")
    assert B in message and A not in message


async def test_report_links_real_sources_and_exposes_invented_ones(client, project, run_stage, llm):
    llm.parts = [web("One", A), web("Two", B)]
    await run_stage(1)
    llm.report = "Claim [S1]. Fake [S50]."
    report = (await client.post(f"{project}/report")).json()["report"]
    assert report.startswith("Claim [\\[S1\\]](https://a.test/x_%28y%29). Fake [unknown source].")
    assert "## Sources" in report and "**S1**" in report and "**S2**" not in report


def test_report_without_tags_is_untouched():
    assert link_report("plain", {}) == "plain"


# --- Documents ---


async def test_documents_reach_every_agent(client, project, run_stage, llm):
    assert (await upload(client, project)).status_code == 200
    await run_stage(1)
    assert all(
        [d["extracted_text"] for d in docs] == ["Users quit at step 3."]
        for _, docs, _ in llm.research_calls
    )


async def test_upload_limits(client, project, monkeypatch):
    monkeypatch.setattr("sor.routes.documents.MAX_PROJECT_CHARS", 30)
    assert (await upload(client, project)).status_code == 200
    res = await upload(client, project)
    assert res.status_code == 413 and "room for 9 more" in res.json()["detail"]
    monkeypatch.setattr("sor.routes.documents.MAX_UPLOAD_BYTES", 3)
    assert (await upload(client, project)).status_code == 413


async def test_document_deletion_is_scoped_and_project_deletion_is_complete(client, project):
    doc = (await upload(client, project)).json()["id"]
    await client.delete(f"/api/projects/other/documents/{doc}")
    assert len((await client.get(f"{project}/documents")).json()) == 1
    await client.delete(project)
    assert (await client.get(f"{project}/documents")).json() == []
    pid = project.rsplit("/", 1)[1]
    assert (await client.get(f"/api/agents?project_id={pid}")).json() == []


def docx(body: str) -> bytes:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body>{body}</w:body></w:document>')
    return buffer.getvalue()


def test_file_types():
    assert extract_text("a.docx", docx(
        "<w:p><w:r><w:t>P1: it</w:t></w:r><w:r><w:t> broke</w:t></w:r></w:p><w:p><w:r><w:t>Q</w:t></w:r></w:p>"
    )) == "P1: it broke\nQ"
    assert extract_text("a.txt", "caf\u00e9".encode("cp1252")) == "caf\u00e9"
    for name, raw in [("a.xlsx", b"PK\x03\x04\x00"), ("a.docx", b"junk"), ("a.txt", b"  "), ("a.pdf", b"%PDF junk")]:
        with pytest.raises(DocumentError):
            extract_text(name, raw)
