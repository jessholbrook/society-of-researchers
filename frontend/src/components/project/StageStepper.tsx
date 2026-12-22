"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Check, Loader2 } from "lucide-react";
import type { Project, StageStatus } from "@/lib/types";
import { STAGE_NAMES } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_TEXT: Record<StageStatus, string> = {
  pending: "not run",
  running: "running",
  complete: "ready to review",
  approved: "approved",
  skipped: "skipped",
};

export function StageStepper({ project }: { project: Project }) {
  const pathname = usePathname();

  return (
    <nav aria-label="Stages">
      <ol className="grid grid-cols-6 gap-1.5">
        {Object.entries(STAGE_NAMES).map(([num, name]) => {
          const href = `/projects/${project.id}/stages/${num}`;
          const status =
            project.stage_results.find((r) => r.stage_number === Number(num))?.status ??
            "pending";
          const isOpen = pathname === href;
          return (
            <li key={num} className="min-w-0">
              <Link
                href={href}
                aria-current={isOpen ? "page" : undefined}
                title={`${name}: ${STATUS_TEXT[status]}`}
                className={cn(
                  "flex h-full items-center justify-center gap-2 rounded-lg px-2 py-2 text-xs transition-colors lg:justify-start",
                  isOpen
                    ? "bg-card font-semibold text-foreground ring-1 ring-foreground/15"
                    : "text-muted-foreground hover:bg-card/60 hover:text-foreground"
                )}
              >
                <span
                  aria-hidden
                  className={cn(
                    "flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
                    status === "approved" && "bg-emerald-600 text-white",
                    status === "complete" && "bg-blue-100 text-blue-800 ring-1 ring-blue-300",
                    status === "running" && "bg-amber-100 text-amber-800",
                    (status === "pending" || status === "skipped") &&
                      "bg-muted text-muted-foreground"
                  )}
                >
                  {status === "approved" ? (
                    <Check className="size-3" />
                  ) : status === "running" ? (
                    <Loader2 className="size-3 animate-spin" />
                  ) : (
                    num
                  )}
                </span>
                <span className="sr-only lg:not-sr-only lg:min-w-0 lg:leading-tight">{name}</span>
                <span className="sr-only">, {STATUS_TEXT[status]}</span>
              </Link>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
