"""Source tags: how a claim points back to something an agent actually read.

Tags look like [S3]. They are written by this module from the citations the API
attaches to a response, never taken on trust from the model. A model may repeat
a tag it was shown in an earlier stage; a tag it made up is replaced.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from ..models import Project, Source, StageResult
from .llm_client import Completion

UNKNOWN = "[unknown source]"
MAX_QUOTE_CHARS = 500
EXCERPT_NOTE = (
    "(Short excerpts, not whole sources: web passages are clipped at about 150 characters. "
    "The agent that cited a source may have read more of it. If an excerpt doesn't show a claim, "
    "the claim can't be confirmed from here. That is not evidence that it is wrong.)"
)
_TAGS = re.compile(r"\[(S\d+(?:\s*[,;]\s*S\d+)*)\]")
# Models that search sometimes type citations like [33-38] or [19-8, 19-13] as
# plain text. They point at nothing. Links and confidence intervals are left alone.
_TYPED_CITATIONS = re.compile(r"(?<!CI )(?<!CI: )\[\d+-\d+(?:\s*[,;]\s*\d+-\d+)*\](?!\()")


def tags_in(text: str) -> set[str]:
    return {tag for group in _TAGS.findall(text) for tag in re.findall(r"S\d+", group)}


def looked_something_up(completion: Completion) -> bool:
    return bool(completion.searches) or any(p.citations for p in completion.parts)


def count_typed_citations(completion: Completion) -> int:
    """How many citations the model typed itself, which nothing can trace."""
    # Without a search or a citation, [12-16] is more likely to be a range.
    if not looked_something_up(completion):
        return 0
    return sum(len(_TYPED_CITATIONS.findall(p.text)) for p in completion.parts)


def replace_unknown_tags(text: str, known: Iterable[str]) -> str:
    """Keep tags in `known`, and make any other tag visibly bad."""
    known = set(known)

    def fix(match: re.Match) -> str:
        ids = re.findall(r"S\d+", match[1])
        return " ".join(dict.fromkeys(f"[{i}]" if i in known else UNKNOWN for i in ids))

    return _TAGS.sub(fix, text)


def clean_tags(value: Any, known: Iterable[str]) -> Any:
    """replace_unknown_tags over every string in a JSON-like value."""
    if isinstance(value, str):
        return replace_unknown_tags(value, known)
    if isinstance(value, list):
        return [clean_tags(v, known) for v in value]
    if isinstance(value, dict):
        return {k: clean_tags(v, known) for k, v in value.items()}
    return value


def collect_sources(results: Iterable[StageResult]) -> dict[str, Source]:
    """Every source behind these stages, by id, with quotes merged."""
    found: dict[str, Source] = {}
    for result in results:
        cited = [s for output in result.agent_outputs for s in output.sources]
        for source in [*cited, *result.kept_sources]:
            if source.id in found:
                _add_quotes(found[source.id], source.quotes)
            else:
                found[source.id] = source.model_copy(deep=True)
    return found


def format_sources(sources: Iterable[Source]) -> str:
    """A source list for a prompt.

    Every saved quote is shown. A critic that sees only some of them will report
    a claim as unsupported when the passage behind it is one we left out.
    """
    lines = [EXCERPT_NOTE]
    for s in sorted(sources, key=lambda s: int(s.id[1:])):
        lines.append(f"[{s.id}] {s.title} ({s.url or 'uploaded document'})")
        lines.extend(f'  - "{quote}"' for quote in s.quotes)
    return "\n".join(lines)


def link_report(text: str, sources: dict[str, Source]) -> str:
    """Turn a report's tags into links and append the list of sources it used."""
    text = replace_unknown_tags(text, sources)
    used = sorted(tags_in(text), key=lambda i: int(i[1:]))
    if not used:
        return text

    def link(match: re.Match) -> str:
        url = sources[match[1]].url
        return f"[\\[{match[1]}\\]]({_md_url(url)})" if url else match[0]

    lines = [_TAGS.sub(link, text), "", "## Sources", ""]
    for i in used:
        title = re.sub(r"([\[\]*_`<>])", r"\\\1", sources[i].title)
        url = sources[i].url
        lines.append(f"- **{i}** " + (f"[{title}]({_md_url(url)})" if url else f"{title} (uploaded document)"))
    return "\n".join(lines)


def _md_url(url: str) -> str:
    return url.replace("(", "%28").replace(")", "%29").replace(" ", "%20")


def _add_quotes(source: Source, quotes: Iterable[str]) -> None:
    for quote in quotes:
        quote = quote.strip()[:MAX_QUOTE_CHARS]
        if quote and quote not in source.quotes:
            source.quotes.append(quote)


class SourceRegistry:
    """Numbers the sources cited during one stage run."""

    def __init__(self, project: Project, stage_number: int):
        # Agents were shown the sources of earlier stages, so may repeat those tags.
        self._known = collect_sources(
            r for r in project.stage_results if r.stage_number < stage_number
        )
        # The only tags an agent has seen. Agents run side by side, so a tag that
        # matches another agent's new source is a guess, not a citation.
        self._shown = frozenset(self._known)
        self._last = project.last_source

    @property
    def ids(self) -> set[str]:
        return set(self._known)

    def show_all(self) -> None:
        """Critics read this stage's own outputs, so they may repeat its tags too."""
        self._shown = frozenset(self._known)

    def tag(self, completion: Completion) -> tuple[str, list[Source]]:
        """Write tags into an agent's text. Returns the text and what it cites."""
        used: dict[str, Source] = {}
        text = ""
        looked_up = looked_something_up(completion)
        for part in completion.parts:
            part_text = replace_unknown_tags(part.text, self._shown)
            if looked_up:
                part_text = _TYPED_CITATIONS.sub(UNKNOWN, part_text)
            for i in tags_in(part_text):
                used.setdefault(i, self._known[i].model_copy(deep=True))

            ids: list[str] = []
            for citation in part.citations:
                source = self._register(citation.title, citation.url, citation.document_id)
                _add_quotes(source, [citation.quote])
                mine = used.setdefault(source.id, source.model_copy(update={"quotes": []}))
                _add_quotes(mine, [citation.quote])
                if source.id not in ids:
                    ids.append(source.id)
            if ids:
                # Keep trailing space, line breaks and table borders after the tag.
                body, tail = re.fullmatch(r"(.*?)(\s*\|?\s*)", part_text, re.S).groups()
                part_text = f"{body} {' '.join(f'[{i}]' for i in ids)}{tail}"
            text += part_text
        return text.strip(), sorted(used.values(), key=lambda s: int(s.id[1:]))

    def _register(self, title: str, url: str | None, document_id: str | None) -> Source:
        for source in self._known.values():
            if (source.url, source.document_id) == (url, document_id):
                return source
        self._last += 1
        source = Source(id=f"S{self._last}", title=title, url=url, document_id=document_id)
        self._known[source.id] = source
        return source
