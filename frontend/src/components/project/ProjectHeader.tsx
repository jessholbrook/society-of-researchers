"use client";

import { useState } from "react";
import { Loader2, Pencil } from "lucide-react";
import { useAccess } from "@/lib/access";
import { api } from "@/lib/api";
import { PROJECT_RENAMED_EVENT, useProject } from "@/lib/project-context";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

/** The project's name and question. The owner can also rename and publish it here. */
export function ProjectHeader() {
  const { project, refresh } = useProject();
  const { canEdit } = useAccess();
  const [name, setName] = useState<string | null>(null); // null when not renaming
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(changes: { name?: string; public?: boolean }) {
    setSaving(true);
    setError(null);
    try {
      await api.updateProject(project.id, changes);
      await refresh();
      setName(null);
      if (changes.name) window.dispatchEvent(new Event(PROJECT_RENAMED_EVENT));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Couldn't save that.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-4">
      <header className="max-w-[72ch]">
        {name === null ? (
          <div className="flex items-start gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-balance">{project.name}</h1>
            {canEdit && (
              <Button
                variant="ghost"
                size="icon"
                aria-label="Rename project"
                onClick={() => setName(project.name)}
              >
                <Pencil />
              </Button>
            )}
          </div>
        ) : (
          <form
            className="flex flex-wrap items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              save({ name: name.trim() });
            }}
          >
            <Input
              autoFocus
              aria-label="Project name"
              className="min-w-60 flex-1"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <Button type="submit" disabled={!name.trim() || saving}>
              Save
            </Button>
            <Button type="button" variant="ghost" onClick={() => setName(null)}>
              Cancel
            </Button>
          </form>
        )}
        <p className="mt-2 text-sm leading-relaxed whitespace-pre-wrap text-muted-foreground">
          {project.research_question}
        </p>
      </header>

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
            <p id="public-help" className="mt-0.5 max-w-[72ch] text-muted-foreground">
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
