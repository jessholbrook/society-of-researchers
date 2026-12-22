"use client";

import { useEffect, useRef, useState } from "react";
import { FileText, Loader2, Upload, X } from "lucide-react";
import { api } from "@/lib/api";
import { useProject } from "@/lib/project-context";
import type { UploadedDocument } from "@/lib/types";
import { Button } from "@/components/ui/button";

const message = (err: unknown) => (err instanceof Error ? err.message : "Something went wrong");

/** What the agents may draw on: the researcher's documents, and the web. */
export function EvidenceInputs({
  onBusyChange,
}: {
  onBusyChange: (busy: boolean) => void;
}) {
  const { project, refresh } = useProject();
  const [documents, setDocuments] = useState<UploadedDocument[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<string[]>([]);
  const input = useRef<HTMLInputElement>(null);

  useEffect(() => {
    api
      .listDocuments(project.id)
      .then(setDocuments)
      .catch((err) => setErrors([message(err)]));
  }, [project.id]);

  async function change(work: () => Promise<string[] | void>) {
    setBusy(true);
    onBusyChange(true);
    setErrors([]);
    try {
      setErrors((await work()) ?? []);
    } catch (err) {
      setErrors([message(err)]);
    } finally {
      setBusy(false);
      onBusyChange(false);
    }
  }

  const upload = (files: File[]) =>
    change(async () => {
      const failed: string[] = [];
      // One at a time, so the server can hold them all to the project's limit.
      for (const file of files) {
        try {
          await api.uploadDocument(project.id, file);
        } catch (err) {
          failed.push(`${file.name}: ${message(err)}`);
        }
      }
      setDocuments(await api.listDocuments(project.id));
      return failed;
    });

  const remove = (doc: UploadedDocument) =>
    change(async () => {
      await api.deleteDocument(project.id, doc.id);
      setDocuments(await api.listDocuments(project.id));
    });

  const setWebSearch = (web_search: boolean) =>
    change(async () => {
      await api.updateProject(project.id, { web_search });
      await refresh();
    });

  return (
    <div className="space-y-5">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold">Your documents</h3>
            <p className="text-sm text-muted-foreground">
              Transcripts, survey exports, past reports. PDF, Word, text or CSV.
            </p>
          </div>
          <input
            ref={input}
            type="file"
            multiple
            hidden
            accept=".pdf,.docx,.txt,.md,.csv,.tsv"
            aria-label="Add documents"
            onChange={(e) => {
              const files = [...(e.target.files ?? [])];
              e.target.value = ""; // so the same file can be picked again
              if (files.length) upload(files);
            }}
          />
          <Button variant="outline" onClick={() => input.current?.click()} disabled={busy}>
            {busy ? <Loader2 className="animate-spin" /> : <Upload />}
            Add documents
          </Button>
        </div>
        {documents && documents.length > 0 && (
          <ul className="divide-y rounded-lg ring-1 ring-foreground/10">
            {documents.map((doc) => (
              <li key={doc.id} className="flex items-center gap-2 py-1.5 pr-1.5 pl-3 text-sm">
                <FileText className="size-4 shrink-0 text-muted-foreground" />
                <span className="min-w-0 flex-1 truncate">{doc.filename}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {/* About six characters to a word, spaces included. */}
                  about {Math.max(1, Math.round(doc.text_length / 6)).toLocaleString()} words
                </span>
                <Button
                  variant="ghost"
                  size="icon-sm"
                  aria-label={`Remove ${doc.filename}`}
                  onClick={() => remove(doc)}
                  disabled={busy}
                >
                  <X />
                </Button>
              </li>
            ))}
          </ul>
        )}
        {errors.length > 0 && (
          <ul role="alert" className="space-y-1 text-sm break-words text-destructive">
            {errors.map((error) => (
              <li key={error}>{error}</li>
            ))}
          </ul>
        )}
      </div>

      <label className="flex cursor-pointer items-start gap-3 border-t pt-4 text-sm">
        <input
          type="checkbox"
          className="mt-0.5 size-4 accent-primary"
          checked={project.web_search}
          onChange={(e) => setWebSearch(e.target.checked)}
          disabled={busy}
        />
        <span>
          <span className="font-semibold">Search the web</span>
          <span className="block max-w-[64ch] text-muted-foreground">
            Agents write their own search queries, based on your question, context and
            documents. Turn this off for confidential work.
          </span>
        </span>
      </label>
    </div>
  );
}
