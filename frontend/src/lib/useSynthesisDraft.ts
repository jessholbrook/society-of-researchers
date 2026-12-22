"use client";

import { useCallback, useEffect, useState } from "react";
import type { StageResult } from "./types";

export interface Draft {
  /** null until the text itself is edited, so adding a note never freezes the AI's wording. */
  text: string | null;
  notes: string;
}

/**
 * The researcher's in-progress edit of a stage's synthesis. Kept in
 * sessionStorage so that clicking through to another stage doesn't lose it.
 */
export function useSynthesisDraft(
  projectId: string,
  stageNum: number,
  result: StageResult | null
) {
  const key = `sor-draft:${projectId}:${stageNum}`;
  const [draft, setDraftState] = useState<Draft | null>(() => {
    if (typeof window === "undefined") return null;
    const stored = sessionStorage.getItem(key);
    return stored ? (JSON.parse(stored) as Draft) : null;
  });

  const setDraft = useCallback(
    (next: Draft | null) => {
      if (next) sessionStorage.setItem(key, JSON.stringify(next));
      else sessionStorage.removeItem(key);
      setDraftState(next);
    },
    [key]
  );

  const aiText = result?.conflict_report?.synthesis ?? "";
  const savedOverride = result?.human_override ?? "";
  const savedNotes = result?.human_notes ?? "";

  // Leaving the AI's text as it was isn't an override; it may just carry a note.
  const text = draft?.text?.trim() ?? null;
  const override = text === null ? savedOverride : text === aiText.trim() ? "" : text;
  const notes = draft ? draft.notes.trim() : savedNotes;
  const isDirty = override !== savedOverride || notes !== savedNotes;

  // Warn before closing the tab, which does clear sessionStorage.
  useEffect(() => {
    if (!isDirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [isDirty]);

  return { draft, setDraft, isDirty, override, notes };
}
