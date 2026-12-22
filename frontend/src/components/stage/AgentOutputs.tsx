import { Check, Loader2, X } from "lucide-react";
import type { AgentOutput } from "@/lib/types";
import { CitedMarkdown } from "./Cited";
import { Disclosure } from "./Section";

const STATUS: Record<AgentOutput["status"], { label: string; icon?: React.ReactNode }> = {
  pending: { label: "Waiting" },
  running: { label: "Working", icon: <Loader2 className="size-3.5 animate-spin" /> },
  complete: { label: "Done", icon: <Check className="size-3.5 text-emerald-700" /> },
  error: { label: "Failed", icon: <X className="size-3.5 text-destructive" /> },
};

/** Live view of a run. Finished agents can be opened and read straight away. */
export function RunProgress({ outputs }: { outputs: AgentOutput[] }) {
  const finished = outputs.filter((o) => o.status !== "running").length;
  const comparing = outputs.length > 0 && finished === outputs.length;
  return (
    <section className="space-y-3">
      <p role="status" className="flex items-center gap-2 text-sm">
        <Loader2 className="size-4 animate-spin text-amber-700" />
        {outputs.length === 0
          ? "Starting…"
          : comparing
            ? "All agents are done. Comparing what they said…"
            : `${finished} of ${outputs.length} agents done.`}
        <span className="text-muted-foreground">You can leave; this keeps running.</span>
      </p>
      <OutputList outputs={outputs} showStatus />
    </section>
  );
}

export function OutputList({
  outputs,
  showStatus = false,
}: {
  outputs: AgentOutput[];
  showStatus?: boolean;
}) {
  return (
    <div className="space-y-2">
      {outputs.map((output) => {
        const { label, icon } = STATUS[output.status];
        const status = (showStatus || output.status === "error") && (
          <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
            {icon}
            {label}
          </span>
        );
        if (!output.content && !output.error) {
          return (
            <div
              key={output.agent_id}
              className="flex items-center gap-2 rounded-lg bg-card/60 py-3 pr-4 pl-10 text-sm ring-1 ring-foreground/10"
            >
              <span className="flex-1">{output.agent_name}</span>
              {status}
            </div>
          );
        }
        return (
          <Disclosure key={output.agent_id} title={output.agent_name} aside={status}>
            {output.error ? (
              <p className="text-sm break-words text-destructive">{output.error}</p>
            ) : (
              <>
                <CitedMarkdown>{output.content}</CitedMarkdown>
                {output.searches.length > 0 && (
                  <p className="mt-4 max-w-[72ch] border-t pt-3 text-xs break-words text-muted-foreground">
                    Searched for: {output.searches.join(" · ")}
                  </p>
                )}
              </>
            )}
          </Disclosure>
        );
      })}
    </div>
  );
}
