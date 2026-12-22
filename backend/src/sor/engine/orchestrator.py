"""Stage orchestrator.

Runs all agents for a given stage in parallel, detects conflicts between
their outputs, and yields SSE events throughout the process.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncGenerator

from ..models import (
    AgentConfig,
    AgentOutput,
    ConflictReport,
    Project,
    SSEEvent,
    SSEEventType,
    StageResult,
    StageStatus,
)
from ..config import settings
from ..store.database import Database
from .conflict_detector import detect_conflicts
from .context import stage_findings
from .llm_client import LLMClient, LLMError

logger = logging.getLogger(__name__)


class StageOrchestrator:
    """Orchestrates a single research stage: runs agents, detects conflicts,
    persists results, and streams SSE events."""

    def __init__(self, llm_client: LLMClient, db: Database):
        self._llm = llm_client
        self._db = db

    async def run_stage(
        self,
        project: Project,
        stage_number: int,
        agents: list[AgentConfig],
    ) -> AsyncGenerator[SSEEvent, None]:
        """Run all enabled agents for a stage and stream progress events.

        Args:
            project: The project this stage belongs to.
            stage_number: Which stage to run (1-6).
            agents: Agent configurations for this stage.

        Yields:
            SSEEvent instances tracking progress through the stage.
        """
        enabled_agents = [a for a in agents if a.enabled]
        # Known up front so a client that loses its connection can tell whether
        # the saved result came from this run or an earlier one.
        result_id = StageResult(project_id=project.id, stage_number=stage_number).id

        # --- STAGE_START ---
        yield SSEEvent(
            type=SSEEventType.STAGE_START,
            data={
                "project_id": project.id,
                "stage_number": stage_number,
                "agent_count": len(enabled_agents),
                "stage_result_id": result_id,
            },
        )

        if not enabled_agents:
            yield SSEEvent(
                type=SSEEventType.STAGE_COMPLETE,
                data={
                    "project_id": project.id,
                    "stage_number": stage_number,
                    "status": "complete",
                    "message": "No enabled agents for this stage.",
                },
            )
            return

        # Build context from prior approved stages
        prior_context = self._build_prior_context(project, stage_number)

        # Fetch uploaded documents text
        documents_text = await self._db.get_documents_text(project.id)

        # Build the user message combining research question + context + prior stages + documents
        user_message = self._build_user_message(project, prior_context, documents_text)

        # --- Yield AGENT_START for each agent ---
        for agent in enabled_agents:
            yield SSEEvent(
                type=SSEEventType.AGENT_START,
                agent_id=agent.id,
                agent_name=agent.name,
                data={"stage": stage_number},
            )

        # --- Run agents with a hard concurrency cap ---
        # Anthropic's tiered rate limit on "concurrent connections" is the
        # real ceiling. A static stagger isn't enough because each agent
        # call lasts 30-60s, so without a cap N agents pile up regardless
        # of how staggered their starts were. Use a semaphore so we never
        # exceed agent_max_concurrency in-flight requests at once.
        sem = asyncio.Semaphore(settings.agent_max_concurrency)

        async def _bounded_run(agent: AgentConfig) -> AgentOutput:
            async with sem:
                return await self._run_single_agent(agent, user_message, project.id)

        # --- Yield AGENT_COMPLETE / AGENT_ERROR as each one finishes ---
        tasks = [asyncio.create_task(_bounded_run(agent)) for agent in enabled_agents]
        agent_outputs: list[AgentOutput] = []
        for finished in asyncio.as_completed(tasks):
            output = await finished
            agent_outputs.append(output)
            if output.status == "error":
                yield SSEEvent(
                    type=SSEEventType.AGENT_ERROR,
                    agent_id=output.agent_id,
                    agent_name=output.agent_name,
                    data={
                        "stage": stage_number,
                        "error": output.error or "Unknown error",
                    },
                )
            else:
                yield SSEEvent(
                    type=SSEEventType.AGENT_COMPLETE,
                    agent_id=output.agent_id,
                    agent_name=output.agent_name,
                    data={
                        "stage": stage_number,
                        "content": output.content,
                    },
                )

        successful_outputs = [o for o in agent_outputs if o.status == "complete"]
        if not successful_outputs:
            # Save nothing: a failed re-run must not replace a good result.
            yield SSEEvent(
                type=SSEEventType.STAGE_COMPLETE,
                data={
                    "project_id": project.id,
                    "stage_number": stage_number,
                    "status": "error",
                    "error": f"Every agent failed. First error: {agent_outputs[0].error}",
                },
            )
            return

        # --- CONFLICT_START ---
        yield SSEEvent(
            type=SSEEventType.CONFLICT_START,
            data={
                "project_id": project.id,
                "stage_number": stage_number,
                "agent_count": len(agent_outputs),
            },
        )

        # --- Run conflict detection ---
        conflict_report = await detect_conflicts(
            agent_outputs=successful_outputs,
            llm_client=self._llm,
            stage=stage_number,
        )

        # --- CONFLICT_COMPLETE ---
        yield SSEEvent(
            type=SSEEventType.CONFLICT_COMPLETE,
            data={
                "project_id": project.id,
                "stage_number": stage_number,
                **conflict_report.model_dump(),
            },
        )

        # --- Persist the stage result ---
        stage_result = StageResult(
            id=result_id,
            project_id=project.id,
            stage_number=stage_number,
            status=StageStatus.COMPLETE,
            agent_outputs=agent_outputs,
            conflict_report=conflict_report,
        )
        await self._db.save_stage_result(stage_result)

        # --- STAGE_COMPLETE ---
        yield SSEEvent(
            type=SSEEventType.STAGE_COMPLETE,
            data={
                "project_id": project.id,
                "stage_number": stage_number,
                "status": "complete",
                "stage_result_id": stage_result.id,
                "agent_outputs": len(agent_outputs),
                "agreements": len(conflict_report.agreements),
                "disagreements": len(conflict_report.disagreements),
            },
        )

    async def _run_single_agent(
        self,
        agent: AgentConfig,
        user_message: str,
        project_id: str,
    ) -> AgentOutput:
        """Run a single agent and return its output.

        Args:
            agent: The agent configuration to run.
            user_message: The assembled user message with question and context.
            project_id: The project this run belongs to.

        Returns:
            AgentOutput with status "complete" on success or "error" on failure.
        """
        try:
            content = await self._llm.complete(
                system_prompt=agent.system_prompt,
                user_message=user_message,
                temperature=agent.temperature,
                model=settings.agent_model or agent.model,
                max_tokens=settings.agent_max_tokens,
            )
            return AgentOutput(
                agent_id=agent.id,
                agent_name=agent.name,
                stage=agent.stage,
                project_id=project_id,
                content=content,
                status="complete",
            )
        except LLMError as exc:
            logger.error("Agent %s failed: %s", agent.name, exc)
            return AgentOutput(
                agent_id=agent.id,
                agent_name=agent.name,
                stage=agent.stage,
                project_id=project_id,
                content="",
                status="error",
                error=str(exc),
            )
        except Exception as exc:
            logger.exception("Unexpected error running agent %s", agent.name)
            return AgentOutput(
                agent_id=agent.id,
                agent_name=agent.name,
                stage=agent.stage,
                project_id=project_id,
                content="",
                status="error",
                error=f"Unexpected error: {exc}",
            )

    def _build_prior_context(self, project: Project, current_stage: int) -> str:
        """Build context from previously approved stage results.

        See stage_findings for how a researcher's override is applied.

        Args:
            project: The project containing stage results.
            current_stage: The stage about to run (prior stages are < this).

        Returns:
            Formatted string of prior stage context, or empty string if none.
        """
        parts: list[str] = []

        approved_results = sorted(
            [
                sr
                for sr in project.stage_results
                if sr.status == StageStatus.APPROVED and sr.stage_number < current_stage
            ],
            key=lambda sr: sr.stage_number,
        )

        for sr in approved_results:
            parts.append(f"## Stage {sr.stage_number} (Approved)")

            parts.append(stage_findings(sr))
            parts.append("")  # blank line separator

        return "\n".join(parts)

    @staticmethod
    def _build_user_message(project: Project, prior_context: str, documents_text: str = "") -> str:
        """Assemble the full user message sent to each agent.

        Combines the research question, structured context components, and
        the accumulated context from prior approved stages.

        The structured context ensures every agent receives consistent framing
        about what is being researched, why, and for whom — preventing generic
        or context-free analysis.
        """
        sections: list[str] = []

        sections.append("# Research Question")
        sections.append(project.research_question)

        if project.context:
            sections.append("\n# Structured Context")
            sections.append(
                "Use the following context to ground ALL of your analysis. "
                "Every claim, theme, and recommendation you produce must be "
                "specific to this context — not generic advice that could apply "
                "to any organization.\n"
            )
            sections.append(project.context)
            sections.append(
                "\n**Grounding Rule:** Before finalizing any insight, check: "
                "'Would this insight change if the company, product, or audience were different?' "
                "If the answer is no, make it more specific to the context above."
            )

        if prior_context:
            sections.append("\n# Prior Stage Results")
            sections.append(prior_context)

        if documents_text:
            sections.append("\n# Uploaded Documents")
            sections.append(
                "The researcher has uploaded the following documents as evidence. "
                "Reference and cite these materials in your analysis where relevant.\n"
            )
            sections.append(documents_text)

        sections.append(
            "\n# Your Task"
            "\nProvide your analysis based on your assigned role and perspective. "
            "Be thorough, cite evidence where possible, and clearly state your "
            "confidence level in key claims."
            "\n\n**Quality Gates:**"
            "\n- Every claim must be traceable to specific evidence. Mark unsourced claims."
            "\n- Every insight must be specific to this project's context. Flag generic observations."
            "\n- Every recommendation must state what decision it enables. Omit decision-inert findings."
        )

        return "\n".join(sections)
