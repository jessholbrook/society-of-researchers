"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { useAccess } from "@/lib/access";
import { api } from "@/lib/api";
import { collectSources } from "@/lib/sources";
import { pipelineOf } from "@/lib/stages";
import type { Project, SavedOutput } from "@/lib/types";
import { CitedMarkdown, CitedText, SourcesProvider } from "@/components/stage/Cited";
import { ResearcherNote } from "@/components/stage/ResearcherNote";
import { Button } from "@/components/ui/button";

/** The brief opens with a section that answers the question in a few sentences. */
function answerFrom(brief: string | null | undefined): string | null {
  const section = brief?.match(/^#{1,4}[^\n]*\bthe answer\b[^\n]*\n+([\s\S]*?)(?=^#{1,4}\s|$(?![\s\S]))/im);
  return section?.[1].trim() || null;
}

/** Where a finished project came out, before how it got there. */
export function Conclusion({ project }: { project: Project }) {
  const { canEdit } = useAccess();
  const { outputs } = pipelineOf(project);
  const hasBrief = outputs !== null;
  const [brief, setBrief] = useState<SavedOutput | null>(null);
  const [loading, setLoading] = useState(hasBrief);

  useEffect(() => {
    if (!hasBrief) return;
    api
      .getOutput(project.id, "brief")
      .then(setBrief)
      .catch(() => {}) // the links below still work
      .finally(() => setLoading(false));
  }, [project.id, hasBrief]);

  const answer = answerFrom(brief?.report);
  const lastNote = project.stage_results.findLast((r) => r.human_notes)?.human_notes ?? "";
  const report = `/projects/${project.id}/report`;

  return (
    <SourcesProvider sources={collectSources(project.stage_results)}>
      <section aria-busy={loading} className="rounded-xl bg-card p-5 ring-1 ring-foreground/10 lg:p-6">
        <h2 className="text-sm font-semibold text-muted-foreground">
          {answer || loading ? "The agents’ answer" : "Finished"}
        </h2>
        {answer ? (
          <CitedMarkdown className="answer mt-2">{answer}</CitedMarkdown>
        ) : loading ? (
          <div className="mt-2 h-28" />
        ) : (
          <p className="mt-2 text-sm">
            {canEdit && hasBrief
              ? "Write the executive brief and its answer will appear here."
              : "Every step has been approved."}
          </p>
        )}
        {answer && brief?.stale && (
          <p className="mt-2 text-sm text-amber-900">
            Something in this project has changed since this was written, so it may be out of date.
          </p>
        )}
        <div className="mt-5 flex flex-wrap gap-2">
          {hasBrief && (
            <Button asChild size="lg">
              <Link href={`${report}?show=brief`}>
                {brief?.report || !canEdit ? "Read the one-page brief" : "Go to the brief"}
                <ArrowRight />
              </Link>
            </Button>
          )}
          <Button asChild size="lg" variant={hasBrief ? "outline" : "default"}>
            <Link href={report}>{hasBrief ? "Full report" : "View report"}</Link>
          </Button>
        </div>
      </section>
      <ResearcherNote notes={lastNote} />
    </SourcesProvider>
  );
}

/** One real argument from the latest step, as a way in to the rest. */
export function TopDisagreement({ project }: { project: Project }) {
  const stage = project.stage_results.findLast((r) => r.conflict_report?.disagreements.length);
  const disagreements = stage?.conflict_report?.disagreements ?? [];
  if (!stage || disagreements.length === 0) return null;
  const { topic, positions } = disagreements[0];
  return (
    <SourcesProvider sources={collectSources([stage])}>
      <section className="rounded-xl bg-card p-5 ring-1 ring-foreground/10 lg:p-6">
        <h2 className="text-sm font-semibold text-muted-foreground">Where the agents disagreed</h2>
        <p className="mt-2 text-base font-semibold">{topic}</p>
        <div className="mt-3 grid gap-x-8 gap-y-4 md:grid-cols-2">
          {positions.slice(0, 2).map((p, i) => (
            <div key={i} className="text-sm leading-relaxed">
              <p className="font-medium">{p.agent_name}</p>
              <p className="mt-0.5 text-muted-foreground">
                <CitedText>{p.position}</CitedText>
              </p>
            </div>
          ))}
        </div>
        <Link
          href={`/projects/${project.id}/stages/${stage.stage_number}`}
          className="mt-4 inline-flex items-center gap-1.5 py-1 text-sm font-medium text-primary underline-offset-4 hover:underline"
        >
          {disagreements.length > 1 ? `See all ${disagreements.length} disagreements` : "See the full argument"}
          <ArrowRight className="size-4" />
        </Link>
      </section>
    </SourcesProvider>
  );
}
