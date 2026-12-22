"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { OutputView } from "@/components/project/OutputView";
import { Button } from "@/components/ui/button";
import { useAccess } from "@/lib/access";
import { useProject } from "@/lib/project-context";
import { pipelineOf } from "@/lib/stages";
import type { OutputKind } from "@/lib/types";
import { cn } from "@/lib/utils";

const KINDS: { kind: OutputKind; tab: string; label: string; emptyText: string }[] = [
  {
    kind: "report",
    tab: "Report",
    label: "report",
    emptyText: "The full write-up: evidence, findings, how sure we are, and what is still open.",
  },
  {
    kind: "brief",
    tab: "Executive brief",
    label: "brief",
    emptyText: "One page for someone with two minutes, including what they may not want to hear.",
  },
  {
    kind: "decisions",
    tab: "Decisions",
    label: "decision list",
    emptyText: "The choices these findings force: options, a recommendation, and the cost of being wrong.",
  },
  {
    kind: "concepts",
    tab: "Concepts",
    label: "concepts",
    emptyText:
      "A handful of rough ideas. Two critics then read them: could it be built, and would people want it?",
  },
];

export default function OutputsPage() {
  const { project } = useProject();
  const { canEdit } = useAccess();
  const [kind, setKind] = useState<OutputKind>("report");
  const { stages, outputs } = pipelineOf(project);
  const isApproved = (num: number) =>
    project.stage_results.some((r) => r.stage_number === num && r.status === "approved");
  const missing = stages.filter((s) => !isApproved(s.num));
  const current = KINDS.find((k) => k.kind === kind)!;

  if (!outputs) {
    return (
      <div className="space-y-6 pb-12">
        <h1 className="text-2xl font-semibold tracking-tight">Research report</h1>
        <OutputView
          projectId={project.id}
          kind="report"
          label="report"
          emptyText={
            missing.length > 0
              ? `${stages.length - missing.length} of ${stages.length} stages are approved, so a report now would be partial.`
              : "No report yet."
          }
          autoStart={canEdit && project.state === "complete"}
        />
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-12">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">{outputs.name}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{outputs.description}</p>
      </header>

      {missing.length > 0 ? (
        <div className="space-y-4">
          <p className="text-sm">
            Outputs are written from approved findings. {missing[0].name} isn&apos;t
            approved yet.
          </p>
          <Button asChild size="lg">
            <Link href={`/projects/${project.id}/stages/${missing[0].num}`}>
              Go to {missing[0].name}
              <ArrowRight />
            </Link>
          </Button>
        </div>
      ) : (
        <>
          <div role="group" aria-label="Choose an output" className="flex flex-wrap gap-1.5">
            {KINDS.map((k) => (
              <button
                key={k.kind}
                type="button"
                aria-pressed={k.kind === kind}
                onClick={() => setKind(k.kind)}
                className={cn(
                  "rounded-lg px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-ring",
                  k.kind === kind
                    ? "bg-card font-semibold ring-1 ring-foreground/15"
                    : "text-muted-foreground hover:bg-card/60 hover:text-foreground"
                )}
              >
                {k.tab}
              </button>
            ))}
          </div>
          <OutputView
            key={current.kind}
            projectId={project.id}
            kind={current.kind}
            label={current.label}
            emptyText={current.emptyText}
          />
        </>
      )}
    </div>
  );
}
