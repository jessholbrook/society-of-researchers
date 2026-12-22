"use client";

import { Pencil } from "lucide-react";
import { useAccess } from "@/lib/access";
import { RESEARCHER } from "@/lib/site";
import { Button } from "@/components/ui/button";
import { CitedText } from "./Cited";

/** What the human made of this step. The owner is asked for one if it's missing. */
export function ResearcherNote({
  notes,
  onWrite,
}: {
  notes: string;
  /** Left out while the note is already being edited. */
  onWrite?: () => void;
}) {
  const { canEdit } = useAccess();
  if (notes) {
    return (
      <section className="rounded-lg bg-card p-5 ring-2 ring-primary/60">
        <h2 className="text-sm font-semibold text-primary">{RESEARCHER.name}&apos;s take</h2>
        <p className="mt-2 max-w-[62ch] text-base leading-relaxed whitespace-pre-wrap">
          <CitedText>{notes}</CitedText>
        </p>
      </section>
    );
  }
  if (!canEdit || !onWrite) return null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-foreground/30 p-4">
      <p className="max-w-[60ch] text-sm">
        What do you make of this? Your take goes here, above the agents&apos; work.
      </p>
      <Button variant="outline" onClick={onWrite}>
        <Pencil />
        Add your take
      </Button>
    </div>
  );
}
