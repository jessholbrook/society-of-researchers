"""Async Anthropic API client using httpx with retry logic."""

from __future__ import annotations

import asyncio
import json
import random
import re
from dataclasses import dataclass, field

import httpx
from json_repair import repair_json

from ..config import DEFAULT_MODEL

MAX_RETRIES = 5
INITIAL_BACKOFF = 2.0  # seconds
LONG_CALL_TIMEOUT = 600.0  # seconds, for calls that need a big output budget
MAX_RESUMES = 5  # how often to continue a turn the API paused mid-search
SEARCH_TOKEN_ALLOWANCE = 300  # output tokens per search, on top of the answer
THINKING_ALLOWANCE = 16000  # current models think first, and it counts as output
CUT_OFF_NOTE = "\n\n_[This answer was cut off at the length limit.]_"


@dataclass
class Citation:
    """The API's own record of a passage the model relied on."""

    title: str
    quote: str
    url: str | None = None
    document_id: str | None = None


@dataclass
class TextPart:
    text: str
    citations: list[Citation] = field(default_factory=list)


@dataclass
class Completion:
    parts: list[TextPart]
    searches: list[str] = field(default_factory=list)

    @property
    def has_text(self) -> bool:
        return any(p.text.strip() for p in self.parts)


class LLMClient:
    """Thin async wrapper around the Anthropic Messages API."""

    def __init__(self, api_key: str, default_model: str = DEFAULT_MODEL):
        self._api_key = api_key
        self._default_model = default_model
        self._client = httpx.AsyncClient(
            base_url="https://api.anthropic.com",
            headers={
                "x-api-key": self._api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=httpx.Timeout(120.0, connect=10.0),
        )

    async def complete(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 4096,
        model: str | None = None,
    ) -> str:
        """Send a single-turn completion request and return the text response.

        Args:
            system_prompt: The system-level instruction for the model.
            user_message: The user turn content.
            max_tokens: Maximum tokens in the response, thinking included.
            model: Override the default model for this call.

        Returns:
            The assistant's text response.

        Raises:
            LLMError: On any API or network error, or if the response hit
                max_tokens and so stops partway through.
        """
        payload = {
            "model": model or self._default_model,
            "max_tokens": max_tokens,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_message}],
        }

        data = await self._send(payload, LONG_CALL_TIMEOUT)
        if data.get("stop_reason") == "max_tokens":
            raise LLMError(f"The response was cut off at the {max_tokens}-token limit.")
        return self._extract_text(data)

    async def research(
        self,
        system_prompt: str,
        user_message: str,
        documents: list[dict] | None = None,
        max_searches: int = 0,
        max_tokens: int = 4096,
        model: str | None = None,
    ) -> Completion:
        """Answer using uploaded documents and, if allowed, web search.

        Unlike complete(), this keeps the API's citations, so the caller can
        tell which passages came from something the model was shown.

        Args:
            documents: Dicts with id, filename and extracted_text.
            max_searches: Most web searches to allow. 0 turns search off.
            max_tokens: Length limit for the answer. Room for thinking and
                searching is added on top.

        If no answer comes back, tries once more with twice the room to think:
        the usual cause is a model that thought until it hit the limit.
        """
        documents = documents or []
        content = [
            {
                "type": "document",
                "source": {"type": "text", "media_type": "text/plain", "data": d["extracted_text"]},
                "title": d["filename"],
                "citations": {"enabled": True},
            }
            for d in documents
        ]
        payload = {
            "model": model or self._default_model,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": [*content, {"type": "text", "text": user_message}]}
            ],
        }
        if max_searches:
            # The basic version: it works on every model, and cites directly.
            payload["tools"] = [
                {"type": "web_search_20250305", "name": "web_search", "max_uses": max_searches}
            ]

        for thinking in (THINKING_ALLOWANCE, 2 * THINKING_ALLOWANCE):
            payload["max_tokens"] = max_tokens + thinking + max_searches * SEARCH_TOKEN_ALLOWANCE
            completion = await self._research_once(payload, documents)
            if completion.has_text:
                return completion
        raise LLMError("The model returned no text, twice.")

    async def _research_once(self, payload: dict, documents: list[dict]) -> Completion:
        """One attempt, carried on for as long as the API pauses it to search."""
        messages = list(payload["messages"])
        payload = {**payload, "messages": messages}
        blocks: list[dict] = []
        for _ in range(MAX_RESUMES + 1):
            data = await self._send(payload, LONG_CALL_TIMEOUT)
            blocks += data.get("content", [])
            if data.get("stop_reason") != "pause_turn":
                break
            # Hand the paused turn back unchanged and the API carries on.
            messages.append({"role": "assistant", "content": data["content"]})
        else:
            raise LLMError("The web search took too many steps to finish.")

        completion = _read_blocks(blocks, documents)
        if completion.has_text and data.get("stop_reason") == "max_tokens":
            completion.parts.append(TextPart(CUT_OFF_NOTE))
        return completion

    async def _send(self, payload: dict, timeout: float) -> dict:
        """POST to the Messages API, retrying when a retry can help."""
        headers = {}
        if payload["model"].startswith("claude-sonnet-5-"):
            # If a safety filter declines, let the API try its fallback model.
            # Haiku has no fallback, and older models have no such filter.
            headers["anthropic-beta"] = "server-side-fallback-2026-07-01"
            payload = {**payload, "fallbacks": "default"}

        last_error: Exception | None = None
        for attempt in range(MAX_RETRIES):
            try:
                response = await self._client.post(
                    "/v1/messages",
                    json=payload,
                    headers=headers,
                    timeout=httpx.Timeout(timeout, connect=10.0),
                )
                response.raise_for_status()
                data = response.json()
                if data.get("stop_reason") == "refusal":
                    category = (data.get("stop_details") or {}).get("category")
                    raise LLMError(
                        "The model's safety filter declined this request"
                        f"{f' ({category})' if category else ''}. "
                        "Rewording the question or the agent's instructions may help."
                    )
                return data
            except httpx.HTTPStatusError as exc:
                last_error = exc
                status = exc.response.status_code
                # Retry on rate limit (429) and overloaded (529)
                if status in (429, 529) and attempt < MAX_RETRIES - 1:
                    # Honor the server's retry-after when present (Anthropic
                    # sets it on rate-limit responses); otherwise fall back to
                    # jittered exponential backoff.
                    retry_after_hdr = exc.response.headers.get("retry-after")
                    if retry_after_hdr:
                        try:
                            wait = float(retry_after_hdr) + random.uniform(0, 1.0)
                        except ValueError:
                            wait = INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, INITIAL_BACKOFF)
                    else:
                        wait = INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, INITIAL_BACKOFF)
                    await asyncio.sleep(wait)
                    continue
                body = exc.response.text
                raise LLMError(
                    f"Anthropic API returned {status}: {body}"
                ) from exc
            except httpx.RequestError as exc:
                last_error = exc
                if attempt < MAX_RETRIES - 1:
                    wait = INITIAL_BACKOFF * (2 ** attempt) + random.uniform(0, INITIAL_BACKOFF)
                    await asyncio.sleep(wait)
                    continue
                raise LLMError(f"Network error calling Anthropic API: {exc}") from exc

        raise LLMError(f"Max retries exceeded: {last_error}")

    async def complete_json(
        self,
        system_prompt: str,
        user_message: str,
        max_tokens: int = 4096,
        model: str | None = None,
    ) -> dict:
        """Send a completion request and parse the response as JSON.

        Handles responses wrapped in ```json ... ``` fences as well as
        bare JSON objects.

        Args:
            system_prompt: The system-level instruction for the model.
            user_message: The user turn content.
            max_tokens: Maximum tokens in the response.
            model: Override the default model for this call.

        Returns:
            Parsed JSON as a dict.

        Raises:
            LLMError: On API, network, or JSON parsing errors.
        """
        raw = await self.complete(
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=max_tokens,
            model=model,
        )

        text = raw.strip()

        # Strip ```json ... ``` fences if present
        fence_match = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
        if fence_match:
            text = fence_match.group(1).strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # Extract the outermost { ... } block in case the model added a
            # preamble or suffix around the JSON.
            start = text.find("{")
            end = text.rfind("}")
            candidate = text[start : end + 1] if start != -1 and end != -1 and end > start else text

            # Last resort: use json_repair to fix common LLM JSON mistakes
            # (trailing commas, missing commas, unescaped quotes, etc.).
            try:
                repaired = repair_json(candidate)
                return json.loads(repaired)
            except (json.JSONDecodeError, ValueError) as exc:
                raise LLMError(
                    f"Failed to parse JSON from LLM response even after repair: {exc}\n\nRaw response:\n{raw[:2000]}"
                ) from exc

    async def close(self) -> None:
        """Close the underlying httpx client."""
        await self._client.aclose()

    @staticmethod
    def _extract_text(data: dict) -> str:
        """Pull the assistant text out of an Anthropic Messages API response."""
        content_blocks = data.get("content", [])
        texts = [
            block.get("text", "")
            for block in content_blocks
            if block.get("type") == "text"
        ]
        if not texts:
            raise LLMError(
                f"No text content in API response. Full response: {json.dumps(data)[:500]}"
            )
        return "\n".join(texts)


def _read_blocks(blocks: list[dict], documents: list[dict]) -> Completion:
    """Pick the answer, its citations and the searches out of a response."""
    parts: list[TextPart] = []
    searches: dict[str, str] = {}
    section: list[TextPart] = []  # text since the last search

    for block in blocks:
        kind = block.get("type")
        if kind == "text":
            citations = [_read_citation(c, documents) for c in block.get("citations") or []]
            section.append(TextPart(block.get("text", ""), citations))
        elif kind == "server_tool_use":
            searches[block["id"]] = block.get("input", {}).get("query", "")
            # Drop "Let me search for..." but keep real writing between searches.
            if any(p.citations for p in section) or re.search(
                r"^#", "".join(p.text for p in section), re.M
            ):
                parts += [*section, TextPart("\n\n")]
            section = []
        elif kind == "web_search_tool_result" and isinstance(block.get("content"), dict):
            # A failed search comes back as an error object inside a 200 response.
            query = searches.get(block["tool_use_id"], "")
            code = block["content"].get("error_code", "error")
            searches[block["tool_use_id"]] = f"{query} (failed: {code})"

    return Completion(parts + section, [q for q in searches.values() if q])


def _read_citation(raw: dict, documents: list[dict]) -> Citation:
    quote = raw.get("cited_text") or ""
    if raw.get("type") == "web_search_result_location":
        url = raw["url"]
        return Citation(title=raw.get("title") or url, quote=quote, url=url)
    document = documents[raw["document_index"]]
    return Citation(title=document["filename"], quote=quote, document_id=document["id"])


class LLMError(Exception):
    """Raised when the LLM client encounters an error."""
