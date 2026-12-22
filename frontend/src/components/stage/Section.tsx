import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

export function Section({
  title,
  action,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="space-y-3">
      <div className="flex min-h-8 items-center justify-between gap-3">
        <h2 className="text-base font-semibold">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Reference material: there when you want it, closed until you do. */
export function Disclosure({
  title,
  aside,
  warn = false,
  children,
}: {
  title: React.ReactNode;
  aside?: React.ReactNode;
  warn?: boolean;
  children: React.ReactNode;
}) {
  return (
    <details
      className={cn(
        "group rounded-lg ring-1",
        warn ? "bg-amber-50 text-amber-950 ring-amber-300" : "bg-card ring-foreground/10"
      )}
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-lg px-4 py-3 text-sm font-medium outline-none hover:bg-accent/40 focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-90" />
        <span className="min-w-0 flex-1">{title}</span>
        {aside}
      </summary>
      <div className="border-t px-4 py-4">{children}</div>
    </details>
  );
}
