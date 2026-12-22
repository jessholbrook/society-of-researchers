"use client";

import { useState } from "react";
import { Loader2, Pencil } from "lucide-react";
import { useAccess } from "@/lib/access";
import { api } from "@/lib/api";
import { PROJECT_RENAMED_EVENT, useProject } from "@/lib/project-context";
import type { Project } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

type Details = Pick<Project, "name" | "folder" | "context">;

/** The project's name and question. The owner can also edit and publish it here. */
export function ProjectHeader() {
  const { project, refresh } = useProject();
  const { canEdit } = useAccess();
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(changes: Partial<Details> & { public?: boolean }) {
    setSaving(true);
    setError(null);
    try {
      await api.updateProject(project.id, changes);
      await refresh();
      if (changes.name === undefined) return;
      setEditing(false);
      window.dispatchEvent(new Event(PROJECT_RENAMED_EVENT));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Couldn't save that.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-4">
      <header className="max-w-[62ch]">
        <div className="flex items-start gap-2">
          <h1 className="text-2xl font-semibold tracking-tight text-balance">{project.name}</h1>
          {canEdit && !editing && (
            <Button
              variant="ghost"
              size="icon"
              aria-label="Edit project details"
              onClick={() => setEditing(true)}
            >
              <Pencil />
            </Button>
          )}
        </div>
        <p className="mt-2 text-sm leading-relaxed whitespace-pre-wrap text-muted-foreground">
          {project.research_question}
        </p>
      </header>

      {editing && (
        <DetailsForm
          project={project}
          saving={saving}
          onSave={save}
          onCancel={() => setEditing(false)}
        />
      )}

      {canEdit && (
        <div className="flex items-start gap-3 rounded-lg bg-card p-4 ring-1 ring-foreground/10">
          <input
            id="public"
            type="checkbox"
            aria-describedby="public-help"
            className="mt-0.5 size-4 accent-primary"
            checked={project.public}
            disabled={saving}
            onChange={(e) => save({ public: e.target.checked })}
          />
          <div className="text-sm">
            <label htmlFor="public" className="flex items-center gap-2 font-medium">
              Public
              {saving && <Loader2 className="size-3.5 animate-spin" />}
            </label>
            <p id="public-help" className="mt-0.5 max-w-[62ch] text-muted-foreground">
              Anyone can read this project without the password: your context and notes, everything
              the agents wrote, and any passages they quoted from your documents. They can&apos;t
              run or change anything.
            </p>
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

function DetailsForm({
  project,
  saving,
  onSave,
  onCancel,
}: {
  project: Project;
  saving: boolean;
  onSave: (details: Details) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(project.name);
  const [folder, setFolder] = useState(project.folder);
  const [context, setContext] = useState(project.context);

  return (
    <form
      className="space-y-4 rounded-lg bg-card p-4 ring-1 ring-foreground/10"
      onSubmit={(e) => {
        e.preventDefault();
        onSave({ name: name.trim(), folder: folder.trim(), context: context.trim() });
      }}
    >
      <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
        <div className="space-y-2">
          <Label htmlFor="edit-name">Name</Label>
          <Input id="edit-name" autoFocus value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="edit-folder">
            Folder <span className="font-normal text-muted-foreground">(optional)</span>
          </Label>
          <Input id="edit-folder" value={folder} onChange={(e) => setFolder(e.target.value)} />
        </div>
      </div>
      <div className="space-y-2">
        <Label htmlFor="edit-context">Context</Label>
        <Textarea
          id="edit-context"
          aria-describedby="edit-context-help"
          className="min-h-48 leading-relaxed"
          value={context}
          onChange={(e) => setContext(e.target.value)}
        />
        <p id="edit-context-help" className="text-sm text-muted-foreground">
          Steps you&apos;ve already run, and outputs you&apos;ve already written, won&apos;t pick
          this up until you make them again.
        </p>
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={!name.trim() || saving}>
          Save
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
