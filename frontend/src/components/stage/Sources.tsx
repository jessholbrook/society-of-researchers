import { FileText, Globe } from "lucide-react";
import { sourceAnchor } from "@/lib/sources";
import type { Source } from "@/lib/types";
import { Disclosure } from "./Section";

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

/** One line on what this stage rests on. */
export function SourceSummary({ sources }: { sources: Source[] }) {
  if (sources.length === 0) {
    return (
      <p className="rounded-lg bg-amber-50 px-4 py-3 text-sm text-amber-950 ring-1 ring-amber-300">
        <strong className="font-semibold">No sources.</strong> Everything below comes from the
        model&apos;s memory, so treat it as leads to check, not as evidence. Add documents or
        turn on web search, then run the stage again.
      </p>
    );
  }
  const web = sources.filter((s) => s.url).length;
  const documents = sources.length - web;
  const parts = [
    web > 0 && count(web, "web page"),
    documents > 0 && count(documents, "uploaded document"),
  ].filter(Boolean);
  return (
    <p className="max-w-[72ch] text-sm text-muted-foreground">
      The agents cited {parts.join(" and ")}. Tags like{" "}
      <span className="rounded bg-sky-100 px-1.5 py-0.5 text-xs font-medium text-sky-900">
        {sources[0].id}
      </span>{" "}
      show the passage behind a claim. A claim with no tag has no source.
    </p>
  );
}

export function SourceList({ sources }: { sources: Source[] }) {
  if (sources.length === 0) return null;
  return (
    <Disclosure title={`Sources (${sources.length})`}>
      <ul className="space-y-5">
        {sources.map((s) => (
          <li
            key={s.id}
            id={sourceAnchor(s.id)}
            tabIndex={-1}
            className="scroll-mt-4 rounded text-sm leading-relaxed outline-none focus:bg-sky-50 focus:ring-8 focus:ring-sky-50"
          >
            <p className="flex items-start gap-2 font-medium">
              <span className="shrink-0 text-muted-foreground">{s.id}</span>
              {s.url ? (
                <Globe aria-label="Web page" className="mt-1 size-3.5 shrink-0" />
              ) : (
                <FileText aria-label="Uploaded document" className="mt-1 size-3.5 shrink-0" />
              )}
              {s.url ? (
                <a
                  href={s.url}
                  target="_blank"
                  rel="noreferrer"
                  className="min-w-0 break-words underline underline-offset-2"
                >
                  {s.title}
                </a>
              ) : (
                <span className="min-w-0 break-words">{s.title}</span>
              )}
            </p>
            {s.quotes.map((quote, i) => (
              <blockquote
                key={i}
                className="mt-1.5 max-w-[72ch] border-l-2 pl-3 break-words text-muted-foreground"
              >
                {quote}
              </blockquote>
            ))}
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}
