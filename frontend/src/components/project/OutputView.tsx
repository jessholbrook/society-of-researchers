"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { FileText, Loader2, RefreshCw } from "lucide-react";
import { useAccess } from "@/lib/access";
import { api } from "@/lib/api";
import type { OutputKind, SavedOutput } from "@/lib/types";
import { Button } from "@/components/ui/button";

const POLL_MS = 4000;

/** One output: read it, make it, or make it again. Give it a `key` per kind. */
export function OutputView({
  projectId,
  kind,
  label,
  emptyText,
  autoStart = false,
}: {
  projectId: string;
  kind: OutputKind;
  label: string;
  emptyText: string;
  /** Write it straight away if it has never been written. */
  autoStart?: boolean;
}) {
  const { canEdit } = useAccess();
  const [saved, setSaved] = useState<SavedOutput | null>(null);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mounted = useRef(true);
  const started = useRef(false);

  /** Someone, maybe this page before a reload, already asked for it. Wait. */
  const waitForServer = useCallback(
    async (previous: string | null) => {
      setWriting(true);
      while (mounted.current) {
        await new Promise((resolve) => setTimeout(resolve, POLL_MS));
        const latest = await api.getOutput(projectId, kind).catch(() => null);
        if (!mounted.current) return;
        if (!latest || latest.generating) continue;
        setSaved(latest);
        setWriting(false);
        if (latest.generated_at === previous) setError("It couldn't be written. Try again.");
        return;
      }
    },
    [projectId, kind]
  );

  const write = useCallback(
    async (previous: string | null) => {
      setWriting(true);
      setError(null);
      try {
        const latest = await api.generateOutput(projectId, kind);
        if (mounted.current) setSaved(latest);
      } catch (err: unknown) {
        // These take minutes, so the connection may drop while the server carries on.
        const now = await api.getOutput(projectId, kind).catch(() => null);
        if (!mounted.current) return;
        if (now?.generating) return await waitForServer(previous);
        if (now && now.generated_at !== previous) setSaved(now);
        else setError(err instanceof Error ? err.message : "It couldn't be written.");
      }
      if (mounted.current) setWriting(false);
    },
    [projectId, kind, waitForServer]
  );

  useEffect(() => {
    mounted.current = true;
    if (!started.current) {
      started.current = true;
      api
        .getOutput(projectId, kind)
        .then((found) => {
          if (!mounted.current) return;
          setSaved(found);
          if (found.generating) waitForServer(found.generated_at);
          else if (!found.report && autoStart) write(null);
        })
        .catch((err: unknown) =>
          setError(err instanceof Error ? err.message : `Failed to load the ${label}`)
        );
    }
    return () => {
      mounted.current = false;
    };
  }, [projectId, kind, label, autoStart, write, waitForServer]);

  return (
    <div className="space-y-4">
      {error && (
        <p
          role="alert"
          className="rounded-lg bg-destructive/10 px-4 py-3 text-sm break-words text-destructive"
        >
          {error}
        </p>
      )}

      {!saved && !error && !writing && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Loader2 className="size-4 animate-spin" />
          Loading…
        </p>
      )}

      {writing && (
        <p role="status" className="flex items-center gap-2 text-sm">
          <Loader2 className="size-4 animate-spin text-amber-700" />
          Writing the {label}. This can take a few minutes.
          <span className="text-muted-foreground">You can leave; it will be saved.</span>
        </p>
      )}

      {saved && !saved.report && !writing && !canEdit && (
        <p className="text-sm">The {label} hasn&apos;t been written yet.</p>
      )}

      {saved && !saved.report && !writing && canEdit && (
        <div className="space-y-4">
          <p className="max-w-[60ch] text-sm">{emptyText}</p>
          <Button size="lg" onClick={() => write(null)}>
            <FileText />
            Write the {label}
          </Button>
        </div>
      )}

      {saved?.report && (
        <>
          {!writing && (
            <div className="flex flex-wrap items-center justify-between gap-3">
              <p className="text-sm text-muted-foreground">
                Written{" "}
                {new Date(saved.generated_at ?? "").toLocaleDateString("en-US", {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
                {saved.stale && (
                  <span className="text-amber-900">
                    . Stages have changed since, so it may be out of date.
                  </span>
                )}
              </p>
              {canEdit && (
                <Button variant="outline" onClick={() => write(saved.generated_at)}>
                  <RefreshCw />
                  Write again
                </Button>
              )}
            </div>
          )}
          <article className="report-content rounded-lg bg-card px-6 py-8 ring-1 ring-foreground/10 lg:px-10">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{saved.report}</ReactMarkdown>
          </article>
        </>
      )}
    </div>
  );
}
