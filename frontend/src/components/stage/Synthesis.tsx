"use client";

import { Loader2, Pencil } from "lucide-react";
import { useAccess } from "@/lib/access";
import type { StageResult } from "@/lib/types";
import type { Draft } from "@/lib/useSynthesisDraft";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { CitedText } from "./Cited";
import { Section } from "./Section";

interface SynthesisProps {
  result: StageResult;
  draft: Draft | null;
  isDirty: boolean;
  saving: boolean;
  onDraftChange: (draft: Draft | null) => void;
  onSave: () => void;
  onRestore: () => void;
}

export function Synthesis({
  result,
  draft,
  isDirty,
  saving,
  onDraftChange,
  onSave,
  onRestore,
}: SynthesisProps) {
  const { canEdit } = useAccess();
  const aiText = result.conflict_report?.synthesis ?? "";
  const { human_override: override, human_notes: notes } = result;

  // A draft can outlive signing out, since it is kept in the browser.
  if (draft && canEdit) {
    return (
      <Section title="Synthesis">
        <div className="space-y-4 rounded-lg bg-card p-4 ring-1 ring-foreground/10">
          <div className="space-y-2">
            <Label htmlFor="synthesis">Your version</Label>
            <Textarea
              id="synthesis"
              autoFocus
              aria-describedby="synthesis-help"
              value={draft.text ?? override ?? aiText}
              onChange={(e) => onDraftChange({ ...draft, text: e.target.value })}
              className="min-h-40 leading-relaxed"
            />
            <p id="synthesis-help" className="text-sm text-muted-foreground">
              If you change this, later stages and the report see only your text, not the
              agents&apos; full outputs. Include anything they&apos;ll need, and keep tags like
              [S3] to keep a claim&apos;s source.
            </p>
          </div>
          <div className="space-y-2">
            <Label htmlFor="notes">
              Note for later stages{" "}
              <span className="font-normal text-muted-foreground">(optional)</span>
            </Label>
            <Textarea
              id="notes"
              value={draft.notes}
              onChange={(e) => onDraftChange({ ...draft, notes: e.target.value })}
              placeholder="What did the agents miss? What should the next stage focus on?"
            />
          </div>
          {result.status === "approved" && (
            <p className="text-sm text-amber-800">
              This stage is already approved. Later stages you&apos;ve already run
              won&apos;t pick up this change.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={onSave} disabled={!isDirty || saving}>
              {saving && <Loader2 className="animate-spin" />}
              Save
            </Button>
            <Button variant="ghost" onClick={() => onDraftChange(null)} disabled={saving}>
              {isDirty ? "Discard changes" : "Cancel"}
            </Button>
          </div>
        </div>
      </Section>
    );
  }

  return (
    <Section
      title={!override ? "Synthesis" : canEdit ? "Your synthesis" : "Researcher’s synthesis"}
      action={
        canEdit && (
          <Button
            variant="outline"
            onClick={() => onDraftChange({ text: null, notes })}
          >
            <Pencil />
            Edit or add a note
          </Button>
        )
      }
    >
      <div className="space-y-4 rounded-lg bg-card p-4 ring-1 ring-foreground/10">
        {override || aiText ? (
          <p className="max-w-[72ch] whitespace-pre-wrap text-[15px] leading-relaxed">
            <CitedText>{override ?? aiText}</CitedText>
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            There&apos;s no AI synthesis for this run.{canEdit && " You can write your own."}
          </p>
        )}
        {notes && (
          <div className="border-t pt-3 text-sm">
            <p className="font-medium">{canEdit ? "Your" : "Researcher’s"} note for later stages</p>
            <p className="mt-1 max-w-[72ch] whitespace-pre-wrap text-muted-foreground">
              {notes}
            </p>
          </div>
        )}
        {override && aiText && (
          <details className="border-t pt-3 text-sm">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Compare with the AI version
            </summary>
            <p className="mt-2 max-w-[72ch] whitespace-pre-wrap leading-relaxed text-muted-foreground">
              <CitedText>{aiText}</CitedText>
            </p>
            {canEdit && (
              <Button
                variant="outline"
                size="sm"
                className="mt-3"
                onClick={onRestore}
                disabled={saving}
              >
                Go back to the AI version
              </Button>
            )}
          </details>
        )}
      </div>
    </Section>
  );
}
