"""What a project can produce once its findings are approved.

Each output is written on request from the approved stages. Nothing here is
approved in turn: an output is a way of presenting findings, not a new finding.
"""

from __future__ import annotations

import asyncio

from ..models import Project
from .context import failed_agents, stage_findings
from .llm_client import LLMClient, LLMError

MAX_OUTPUT_TOKENS = 16000

_SHARED_RULES = """

Rules:
- Some stages contain a "Researcher's version". That text is the human researcher's final word for \
the stage: treat it as the finding, and never contradict it or reinstate what it replaced.
- Agents marked "(critic)" tested the other agents' work. Never repeat a claim a critic found \
unsupported as if it were established. Leave it out, or say what the critic found.
- Debate records list where agents differed. They are open questions, not findings.
- Source tags like [S3] mark claims that cite something an agent read. Keep the tag on every claim \
you repeat, and never invent one. Do not write a list of sources: it is added automatically. \
Say plainly where an important claim has no source.
- Write plain, professional Markdown. Start with the content, with no preamble.\
"""

SIX_STAGE_REPORT_PROMPT = """\
You are a research report writer. Given the outputs from a 6-stage multi-agent research pipeline, \
produce a comprehensive final report in Markdown format.

The report should include:
1. **Executive Summary** — 2-3 paragraph overview of the research question and key findings
2. **Research Question & Scope** — from Stage 1
3. **Key Evidence** — from Stage 2
4. **Analysis & Patterns** — from Stage 3
5. **Synthesized Insights** — from Stage 4
6. **Communication Deliverables** — from Stage 5
7. **Prototypes & Interventions** — from Stage 6, with descriptions of each prototype/intervention proposed
8. **Areas of Agreement** — where the research agents converged
9. **Unresolved Tensions** — where agents disagreed and what remains open. If they didn't, say so
10. **Recommended Next Steps**

Use headers, bullets, and bold for readability. Attribute key claims to the agents that made them \
where relevant.\
""" + _SHARED_RULES

REPORT_PROMPT = """\
You are a research report writer. Turn a finished research project into its final report.

Include:
1. **Summary**: what was asked, what was found, and how sure we are, in two or three paragraphs
2. **Question and Scope**
3. **Evidence**: what was looked at, and what is missing from it
4. **Findings**: the heart of the report. For each one, give the evidence, how strong it is, and \
the best objection to it
5. **Open Disagreements**: where the agents differed and what would settle it. If they didn't, say so
6. **What We Still Don't Know**
7. **Next Steps**: further research or decisions the findings point to. Don't propose solutions\
""" + _SHARED_RULES

BRIEF_PROMPT = """\
You are an executive brief writer. Your reader is a senior leader with two minutes who has to \
decide something. Write at most 350 words.

Include:
1. **The answer**: two or three sentences that answer the research question directly
2. **What we found**: three to five findings, one sentence each, each marked strong, moderate or \
weak evidence. Put the most surprising well-supported one first
3. **What we recommend**
4. **The uncomfortable part**: whatever the reader is least likely to want to hear, stated \
plainly. Leave this section out if there isn't one
5. **What we don't know yet**\
""" + _SHARED_RULES

DECISIONS_PROMPT = """\
You are a decision framer. Turn research findings into the decisions a team now has to make.

For each decision, most urgent first, write a section headed by the decision as a question, with:
- **Finding**: the evidence behind it, in one sentence
- **Options**: the realistic choices, and what supports each
- **Recommendation**: which one, and how confident the evidence lets us be
- **If we're wrong**: what it costs, and how we would notice
- **Decide by**: what sets the timing. If nothing in the project does, say so

Include only decisions the findings really bear on. Three is a fine number. End with a short list \
of findings that don't lead to any decision.\
""" + _SHARED_RULES

CONCEPTS_PROMPT = """\
You are a concept designer. Generate a range of rough concepts that respond to research findings. \
Variety matters more than polish, and other agents will critique them next.

Write four to six concepts. Give each one a heading with its name, then:
- **The idea**: a short paragraph on what it is and how it would work
- **The finding behind it**
- **The bet**: what has to be true for it to work

Include at least one small change that could be tried soon, and at least one that takes the most \
surprising finding seriously enough to break a convention. Don't rank them or judge whether they \
are feasible.\
""" + _SHARED_RULES

FEASIBILITY_PROMPT = """\
You are a feasibility critic. You are given research findings and a set of concepts. Judge whether \
each concept could really be built and run.

For each concept, by name:
- **Hardest part**: the technical, business, legal or organizational barrier most likely to stop it
- **What would make it easier** without gutting the idea
- **Cheapest test**: the smallest thing that would tell us whether to go on, and the result that \
would make us stop

Finish with which one or two you would test first and why. If you lack the information to judge \
something, such as the team's budget or systems, say so and don't guess.\
""" + _SHARED_RULES

EXPERIENCE_PROMPT = """\
You are an experience critic. You are given research findings and a set of concepts. Judge each \
concept from the point of view of the people the research is about, using the evidence and not \
your own taste.

For each concept, by name:
- **Does it meet a need the evidence shows?** Say which finding, or that there isn't one
- **Why people might not use it**
- **Who it could leave worse off**
- **What to change**

Finish with any concept that solves the organization's problem by creating one for its users.\
""" + _SHARED_RULES

REPORT = "report"
PROMPTS = {REPORT: REPORT_PROMPT, "brief": BRIEF_PROMPT, "decisions": DECISIONS_PROMPT}
CONCEPTS = "concepts"
EXTRA_KINDS = ("brief", "decisions", CONCEPTS)


async def write_output(llm: LLMClient, project: Project, kind: str) -> str:
    """Write one output. Tags in the result still need checking and linking."""
    material = project_material(project)
    if kind == CONCEPTS:
        return await _write_concepts(llm, material)
    prompt = SIX_STAGE_REPORT_PROMPT if project.steps == 6 else PROMPTS[kind]
    return await _ask(llm, prompt, material)


async def _write_concepts(llm: LLMClient, material: str) -> str:
    """Ideas first, then two critics who read those ideas."""
    concepts = await _ask(llm, CONCEPTS_PROMPT, material)
    message = f"{material}\n\n# Concepts to critique\n\n{concepts}"

    async def critique(prompt: str) -> str:
        try:
            return await _ask(llm, prompt, message)
        except LLMError as exc:
            # The concepts are still worth keeping, but must not look checked.
            return f"**This check failed, so the concepts above have not had it.** {exc}"

    feasibility, experience = await asyncio.gather(
        critique(FEASIBILITY_PROMPT), critique(EXPERIENCE_PROMPT)
    )
    return (
        f"# Concepts\n\n{concepts}\n\n# Could it be built?\n\n{feasibility}"
        f"\n\n# Would people want it?\n\n{experience}"
    )


async def _ask(llm: LLMClient, prompt: str, message: str) -> str:
    return await llm.complete(
        system_prompt=prompt, user_message=message, max_tokens=MAX_OUTPUT_TOKENS
    )


def missing_work_note(project: Project) -> str:
    """Added by software to every output, so a writer can't leave it out."""
    missing = [
        f"{', '.join(names)} ({project.stage_name(sr.stage_number)})"
        for sr in sorted(project.stage_results, key=lambda s: s.stage_number)
        if (names := failed_agents(sr))
    ]
    if not missing:
        return ""
    return f"> **Incomplete:** some agents failed, so their work is missing: {'; '.join(missing)}.\n\n"


def project_material(project: Project) -> str:
    """Everything the project has established, as input for a writer."""
    sections = [f"# Research Question\n{project.research_question}"]
    if project.context:
        sections.append(f"# Project Context\n{project.context}")

    for sr in sorted(project.stage_results, key=lambda s: s.stage_number):
        sections.append(f"## Stage {sr.stage_number}: {project.stage_name(sr.stage_number)}")
        sections.append(f"Status: {sr.status}")
        sections.append(stage_findings(sr))

        report = sr.conflict_report
        if not report:
            continue
        if report.agreements and not sr.human_override:
            sections.append(f"### Agreements ({len(report.agreements)})")
            sections.extend(f"- **{a.topic}**: {a.summary}" for a in report.agreements)
        if report.disagreements:
            sections.append(f"### Debate record: where agents differed ({len(report.disagreements)})")
            sections.extend(f"- **{d.topic}**: {d.summary}" for d in report.disagreements)

    return "\n\n".join(sections)
