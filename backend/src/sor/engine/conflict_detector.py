"""Conflict detection module.

Compares multiple agent outputs and produces a structured ConflictReport
identifying agreements, disagreements, unresolved tensions, and a synthesis.
"""

from __future__ import annotations

import logging

from pydantic import ValidationError

from ..models import AgentOutput, ConflictReport
from .llm_client import LLMClient, LLMError
from .sources import clean_tags, format_sources

logger = logging.getLogger(__name__)

# Room for a full report on the largest panel (8 agents).
MAX_REPORT_TOKENS = 16000

CONFLICT_DETECTION_PROMPT = """\
You are an expert research conflict analyst. A human researcher relies on you to see where a \
panel of research agents really agrees, where it really disagrees, and what doesn't hold up. \
Both mistakes are costly: hiding a real disagreement, and inventing one.

You perform FOUR types of analysis:
1. CROSS-AGENT: Where do different agents agree or disagree with each other?
2. WITHIN-AGENT: Does any single agent contradict itself (saying X in one section and not-X in another)?
3. EVIDENCE CHAINS: Are there claims presented as well-supported that actually lack traceable evidence?
4. STAGE CONSISTENCY: Do the outputs build logically on prior stage results, or do they silently drop or contradict earlier findings?

A DISAGREEMENT is two or more agents taking positions that can't both be right, or that would \
lead the researcher to decide or do something different. Look past the wording: agents can share \
a conclusion but rest it on incompatible assumptions, rank the same factors differently in a way \
that changes what to do first, or frame the problem so differently that they would study \
different things. Those count.

These are NOT disagreements: different wording, a difference in emphasis that changes nothing, \
or one agent covering a topic that others leave out. If an omission matters, say so in the synthesis.

Analyze the provided agent outputs and return a JSON object with this exact structure:

{
  "agreements": [
    {
      "topic": "Short topic label",
      "summary": "What the agents agree on",
      "supporting_agents": ["Agent Name 1", "Agent Name 2"],
      "evidence": ["Key evidence point 1", "Key evidence point 2"]
    }
  ],
  "disagreements": [
    {
      "topic": "Short topic label",
      "summary": "What the agents disagree about",
      "positions": [
        {
          "agent_name": "Agent Name 1",
          "position": "This agent's stance",
          "evidence": "Evidence supporting this position",
          "confidence": 0.8
        },
        {
          "agent_name": "Agent Name 2",
          "position": "This agent's contrasting stance",
          "evidence": "Evidence supporting this position",
          "confidence": 0.6
        }
      ]
    }
  ],
  "unresolved_tensions": [
    "Description of a tension that cannot be easily resolved with available evidence"
  ],
  "within_agent_contradictions": [
    "Agent Name: states [X] in section A but [not-X] in section B"
  ],
  "evidence_chain_breaks": [
    "Agent Name: claims [specific claim] but cites no traceable source for it"
  ],
  "synthesis": "What holds up: ...\\n\\nWhat's shaky: ...\\n\\nWhat to do next: ..."
}

Rules:
- Report every real disagreement and no others. There is no target number. If there are none, return an empty list and say in the synthesis that the agents broadly agree.
- State each position the way that agent would recognize it. Never sharpen a position to create a contrast.
- The agents share a model and much of the same input, so their agreement is weak evidence. Don't present it as confirmation.
- Agents marked CRITIC read the others' work and tested it. An objection that would change a conclusion is a disagreement between the critic and the agent it answers. Don't count a critic repeating a claim as support for it.
- When a critic shows that a claim is unsupported, the synthesis must not present that claim as a finding.
- Confidence scores should range from 0.0 to 1.0 based on the strength of evidence.
- Check every agent for internal contradictions, and report only real ones. An empty list is a valid answer here too.
- Source tags like [S3] were added by software, and mark text that cites a web page or document the agent read. The Sources list under each output shows the passages.
- In evidence_chain_breaks, flag factual claims (statistics, named studies, quotes, statements about what is known) that carry no tag, whose tag is [unknown source], or whose tag points to a passage that contradicts them or is about something else. \
The passages are short excerpts, so one that merely stops short of a claim doesn't make the claim false: \
if it matters, write that it "can't be confirmed from the excerpt". Skip opinions, proposals and anything already marked "From memory, unverified". List at most the 8 that matter most to the conclusions.
- Keep a finding's tags when you repeat it, in every field including the synthesis. Never invent a tag.
- Write the synthesis as three short paragraphs, separated by \\n\\n and starting with exactly these labels. \
"What holds up:" gives the strongest points across all agents. "What's shaky:" gives the key disagreements and any integrity problems. \
"What to do next:" gives a path forward. One to three plain sentences each, under 60 words. The lists above carry the detail, so don't repeat it.
- If within_agent_contradictions or evidence_chain_breaks are found, the synthesis MUST mention that they exist and name the ones that affect a conclusion.
- Only output valid JSON. No markdown fences, no commentary outside the JSON.
"""


async def detect_conflicts(
    agent_outputs: list[AgentOutput],
    llm_client: LLMClient,
    stage: int,
    known_tags: set[str] = frozenset(),
) -> ConflictReport:
    """Compare agent outputs and produce a structured conflict report.

    Args:
        agent_outputs: The completed outputs from all agents in this stage.
        llm_client: The LLM client to use for analysis.
        stage: The stage number these outputs belong to.
        known_tags: Ids of real sources. Any other source tag is replaced.

    Returns:
        A ConflictReport summarizing agreements, disagreements, and synthesis.
    """
    if not agent_outputs:
        return ConflictReport(stage=stage, synthesis="No agent outputs to analyze.")

    if len(agent_outputs) == 1:
        return ConflictReport(
            stage=stage,
            synthesis=(
                f"Only one agent ({agent_outputs[0].agent_name}) provided output. "
                "No cross-agent comparison is possible."
            ),
        )

    user_message = _build_comparison_message(agent_outputs, stage)

    try:
        data = await llm_client.complete_json(
            system_prompt=CONFLICT_DETECTION_PROMPT,
            user_message=user_message,
            max_tokens=MAX_REPORT_TOKENS,
        )
    except LLMError as exc:
        # If JSON parsing fails, log the details so the issue is debuggable,
        # then return a minimal report rather than crashing.
        logger.error("Conflict detection failed for stage %s: %s", stage, exc)
        return _failed_report(stage, str(exc))

    data = clean_tags(data, known_tags)
    try:
        return ConflictReport(
            stage=stage,
            agreements=data.get("agreements", []),
            disagreements=data.get("disagreements", []),
            unresolved_tensions=data.get("unresolved_tensions", []),
            within_agent_contradictions=data.get("within_agent_contradictions", []),
            evidence_chain_breaks=data.get("evidence_chain_breaks", []),
            synthesis=data.get("synthesis", ""),
        )
    except ValidationError as exc:
        logger.error("Conflict report for stage %s was malformed: %s", stage, exc)
        return _failed_report(stage, "The analysis came back in an unexpected format.")


def _failed_report(stage: int, reason: str) -> ConflictReport:
    return ConflictReport(stage=stage, error=reason.split("\n")[0])


def _build_comparison_message(agent_outputs: list[AgentOutput], stage: int) -> str:
    """Build the user message by concatenating all agent outputs with headers."""
    parts: list[str] = [
        f"## Stage {stage} Agent Outputs\n",
        f"Compare the following {len(agent_outputs)} agent outputs and identify "
        "agreements, disagreements, unresolved tensions, and provide a synthesis.\n",
    ]

    for i, output in enumerate(agent_outputs, 1):
        parts.append(f"### Agent {i}: {output.agent_name}" + (" (CRITIC)" if output.round == 2 else ""))
        parts.append(f"**Agent ID:** {output.agent_id}")
        parts.append(f"**Status:** {output.status}")
        if output.content:
            parts.append(f"\n{output.content}\n")
            if output.sources:
                parts.append(f"**Sources**\n{format_sources(output.sources)}\n")
        else:
            parts.append("\n(No content produced)\n")
        parts.append("---\n")

    return "\n".join(parts)
