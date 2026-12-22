"""What a finished stage contributes to later stages and to the final report.

One rule lives here: if the researcher wrote their own version of a stage,
that text replaces the AI's outputs and synthesis. Nothing downstream should
see the version they overrode presented as a finding.
"""

from __future__ import annotations

from ..models import StageResult
from .sources import collect_sources, format_sources, tags_in


def failed_agents(sr: StageResult) -> list[str]:
    """Agents whose view is missing. Moot once the researcher has written their own."""
    if sr.human_override:
        return []
    return [o.agent_name for o in sr.agent_outputs if o.status == "error"]


def stage_findings(sr: StageResult) -> str:
    parts: list[str] = []

    if sr.human_override:
        parts.append("### Researcher's version (authoritative)")
        parts.append(sr.human_override)
    else:
        for output in sr.agent_outputs:
            if output.status == "complete" and output.content:
                parts.append(f"### {output.agent_name}" + (" (critic)" if output.round == 2 else ""))
                parts.append(output.content)
        if failed := failed_agents(sr):
            parts.append(
                f"### Missing\nThese agents failed, so their work was never done: {', '.join(failed)}."
            )
        if sr.conflict_report and sr.conflict_report.synthesis:
            parts.append(f"### Synthesis\n{sr.conflict_report.synthesis}")

    if sr.human_notes:
        parts.append(f"### Researcher's notes\n{sr.human_notes}")

    # List what the tags point to. An override may keep only some of them.
    used = tags_in("\n".join(parts))
    sources = [s for i, s in collect_sources([sr]).items() if i in used]
    if sources:
        parts.append(f"### Sources\n{format_sources(sources)}")

    return "\n\n".join(parts)
