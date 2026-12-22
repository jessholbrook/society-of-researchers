"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { ArrowRight, Check, Loader2, Play, RotateCcw } from "lucide-react";
import { useAccess } from "@/lib/access";
import { api } from "@/lib/api";
import { useProject } from "@/lib/project-context";
import { collectSources } from "@/lib/sources";
import { pipelineOf } from "@/lib/stages";
import { RESEARCHER } from "@/lib/site";
import { useStage } from "@/lib/useStage";
import { useSynthesisDraft } from "@/lib/useSynthesisDraft";
import { OutputList, RunProgress } from "@/components/stage/AgentOutputs";
import { Agreements, Disagreements, Flags } from "@/components/stage/Debate";
import { EvidenceInputs } from "@/components/stage/EvidenceInputs";
import { Disclosure } from "@/components/stage/Section";
import { SourcesProvider } from "@/components/stage/Cited";
import { SourceList, SourceSummary } from "@/components/stage/Sources";
import { ResearcherNote } from "@/components/stage/ResearcherNote";
import { Synthesis } from "@/components/stage/Synthesis";
import { Button } from "@/components/ui/button";

const EVIDENCE_STAGE = 2;

export default function StagePage() {
  const params = useParams();
  const router = useRouter();
  const projectId = params.id as string;
  const stageNum = Number(params.stageNum);

  const { project, refresh } = useProject();
  const { canEdit } = useAccess();
  const { result, setResult, loading, loaded, isRunning, error, setError, run } =
    useStage(projectId, stageNum, refresh);
  const { draft, setDraft, isDirty, override, notes } = useSynthesisDraft(
    projectId,
    stageNum,
    result
  );
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  // Documents still uploading would be missed by a run started now.
  const [inputsBusy, setInputsBusy] = useState(false);

  async function save(nextOverride: string, nextNotes: string) {
    setSaving(true);
    setError(null);
    try {
      await api.saveOverride(projectId, stageNum, nextOverride, nextNotes);
      setResult(
        (prev) =>
          prev && { ...prev, human_override: nextOverride || null, human_notes: nextNotes }
      );
      setDraft(null);
      await refresh();
      return true;
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to save");
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function approve() {
    setApproving(true);
    if (isDirty && !(await save(override, notes))) {
      setApproving(false);
      return;
    }
    try {
      const { next_stage } = await api.approveStage(projectId, stageNum);
      setDraft(null);
      await refresh();
      router.push(
        next_stage
          ? `/projects/${projectId}/stages/${next_stage}`
          : `/projects/${projectId}/report`
      );
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to approve");
      setApproving(false);
    }
  }

  const isApproved = result?.status === "approved";
  const report = result?.conflict_report;
  const outputs = result?.agent_outputs ?? [];
  const sources = collectSources(result ? [result] : []);
  const failed = outputs.filter((o) => o.status === "error").map((o) => o.agent_name);

  const critics = outputs.filter((o) => o.round === 2);
  const unchallenged = critics.length > 0 && critics.every((o) => o.status === "error");

  const { stages, outputs: finalStep } = pipelineOf(project);
  const stage = stages.find((s) => s.num === stageNum);
  const next = stages.find((s) => s.num === stageNum + 1);

  // Stages build on each other, so everything before this one must be approved.
  const blockedBy = stages.find(
    ({ num }) =>
      num < stageNum &&
      project.stage_results.find((r) => r.stage_number === num)?.status !== "approved"
  );

  // Later stages were built on this one, so only the newest can be redone once approved.
  const canRunAgain =
    result?.status === "complete" ||
    (isApproved && !project.stage_results.some((r) => r.stage_number > stageNum));

  function runAgain() {
    const question =
      "Run this approved step again? The agents' work here will be replaced. " +
      "Your own text and notes are kept. You'll need to approve it again, and outputs " +
      "are hidden until you do.";
    if (!isApproved || confirm(question)) run();
  }

  if (!stage) {
    return (
      <div className="space-y-4">
        <p className="text-sm">This project has no stage {params.stageNum}.</p>
        <Button asChild variant="outline">
          <Link href={`/projects/${projectId}`}>Back to the project</Link>
        </Button>
      </div>
    );
  }

  return (
    <SourcesProvider sources={sources}>
      <div className="space-y-8">
        <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
          <div className="min-w-0">
            <h1 className="flex flex-wrap items-center gap-x-3 text-2xl font-semibold tracking-tight">
              {stage.name}
              {isApproved && (
                <span className="inline-flex items-center gap-1 text-sm font-medium tracking-normal text-emerald-700">
                  <Check className="size-4" />
                  Approved by {canEdit ? "you" : RESEARCHER.name}
                </span>
              )}
            </h1>
            <p className="mt-1 text-sm text-muted-foreground">{stage.description}</p>
          </div>
          {canEdit && canRunAgain && !isRunning && (
            <Button variant="outline" onClick={runAgain} disabled={approving || saving || inputsBusy}>
              <RotateCcw />
              Run again
            </Button>
          )}
        </header>

        {error && (
          <p
            role="alert"
            className="rounded-lg bg-destructive/10 px-4 py-3 text-sm break-words text-destructive"
          >
            {error}
          </p>
        )}

        {loading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" />
            Loading…
          </p>
        ) : isRunning ? (
          <div className="space-y-2">
            <RunProgress outputs={outputs} />
            <SourceList sources={sources} />
          </div>
        ) : !loaded ? (
          // Don't offer to run a stage that may already have results.
          <Button variant="outline" onClick={() => window.location.reload()}>
            Try again
          </Button>
        ) : result?.status === "running" ? (
          <div className="space-y-4">
            <p className="text-sm">This stage is still running, but the live view dropped.</p>
            <Button variant="outline" onClick={() => window.location.reload()}>
              Reconnect
            </Button>
          </div>
        ) : !result && !canEdit ? (
          <p className="text-sm">This stage hasn&apos;t been run yet.</p>
        ) : !result ? (
          blockedBy ? (
            <div className="space-y-4">
              <p className="text-sm">
                This stage builds on {blockedBy.name}, which isn&apos;t approved yet.
              </p>
              <Button asChild size="lg">
                <Link href={`/projects/${projectId}/stages/${blockedBy.num}`}>
                  Go to {blockedBy.name}
                  <ArrowRight />
                </Link>
              </Button>
            </div>
          ) : (
            <div className="space-y-6">
              {stageNum === EVIDENCE_STAGE && (
                <div className="rounded-lg bg-card p-4 ring-1 ring-foreground/10">
                  <EvidenceInputs onBusyChange={setInputsBusy} />
                </div>
              )}
              <p className="max-w-[60ch] text-sm">
                A panel of agents will each take a different angle, then their answers are
                compared. This usually takes a few minutes, and you can leave while it runs.
              </p>
              <Button size="lg" onClick={run} disabled={inputsBusy}>
                <Play />
                Run stage
              </Button>
            </div>
          )
        ) : (
          <>
            {failed.length > 0 && (
              <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-950 ring-1 ring-amber-300">
                {failed.length} of {outputs.length} agents failed: {failed.join(", ")}. Their view is
                missing from everything below.
                {canEdit && " Run the stage again to include it."}
                {unchallenged && " No critic finished, so nothing here has been challenged yet."}
              </p>
            )}
            {report?.error && (
              <p
                role="alert"
                className="rounded-lg bg-destructive/10 px-4 py-3 text-sm break-words text-destructive"
              >
                The comparison of the agents&apos; answers failed: {report.error} Their
                outputs are saved below.{canEdit && " Run the stage again to retry."}
              </p>
            )}

            <ResearcherNote
              notes={result.human_notes}
              onWrite={draft ? undefined : () => setDraft({ text: null, notes: result.human_notes })}
            />

            {(sources.length > 0 || stageNum === EVIDENCE_STAGE) && (
              <SourceSummary sources={sources} />
            )}

            <Synthesis
              result={result}
              draft={draft}
              isDirty={isDirty}
              saving={saving}
              onDraftChange={setDraft}
              onSave={() => save(override, notes)}
              onRestore={() => save("", notes)}
            />

            {report && !report.error && (
              <>
                <Disagreements report={report} />
                <Flags report={report} />
              </>
            )}

            <div className="flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-6">
              {isApproved ? (
                <Button asChild size="lg">
                  <Link
                    href={
                      next
                        ? `/projects/${projectId}/stages/${next.num}`
                        : `/projects/${projectId}/report`
                    }
                  >
                    {next ? `Next: ${next.name}` : finalStep ? `Next: ${finalStep.name}` : "View report"}
                    <ArrowRight />
                  </Link>
                </Button>
              ) : !canEdit ? (
                <p className="text-sm text-muted-foreground">Not approved yet.</p>
              ) : (
                <>
                  <Button size="lg" onClick={approve} disabled={approving || saving}>
                    {approving ? <Loader2 className="animate-spin" /> : <Check />}
                    {isDirty ? "Save and approve" : "Approve"}
                  </Button>
                  <p className="text-sm text-muted-foreground">
                    Next: {next?.name ?? finalStep?.name ?? "the final report"}
                  </p>
                </>
              )}
            </div>

            <div className="space-y-2">
              <SourceList sources={sources} />
              {canEdit && stageNum === EVIDENCE_STAGE && !isApproved && (
                <Disclosure title="Documents and web search">
                  <EvidenceInputs onBusyChange={setInputsBusy} />
                  <p className="mt-4 text-sm text-muted-foreground">
                    Changes take effect the next time you run this stage.
                  </p>
                </Disclosure>
              )}
              {report && <Agreements report={report} />}
              <Disclosure title={`Full agent outputs (${outputs.length})`}>
                <OutputList outputs={outputs} />
              </Disclosure>
            </div>
          </>
        )}
      </div>
    </SourcesProvider>
  );
}
