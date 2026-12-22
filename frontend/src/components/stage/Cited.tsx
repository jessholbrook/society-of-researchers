"use client";

import { createContext, useContext, useMemo } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Popover } from "radix-ui";
import { X } from "lucide-react";
import { cleanQuotes } from "@/lib/quotes";
import type { Source } from "@/lib/types";
import { SourceTitle } from "./Sources";

const SourcesContext = createContext<Map<string, Source>>(new Map());

/** Lets every [S3] tag inside show what S3 says. */
export function SourcesProvider({
  sources,
  children,
}: {
  sources: Source[];
  children: React.ReactNode;
}) {
  const byId = useMemo(() => new Map(sources.map((s) => [s.id, s])), [sources]);
  return <SourcesContext.Provider value={byId}>{children}</SourcesContext.Provider>;
}

/** A tag that opens the quoted passages right where you're reading. */
function SourceTag({ id }: { id: string }) {
  const source = useContext(SourcesContext).get(id);
  if (!source) return `[${id}]`;
  return (
    <Popover.Root>
      <Popover.Trigger
        aria-label={`Show source ${id}`}
        className="mx-0.5 rounded bg-sky-100 px-1.5 py-0.5 align-baseline text-xs font-medium text-sky-900 outline-none hover:bg-sky-200 focus-visible:ring-2 focus-visible:ring-sky-700 data-[state=open]:bg-sky-200"
      >
        {id}
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          sideOffset={6}
          collisionPadding={16}
          aria-label={`Source ${id}`}
          className="z-50 max-h-[min(24rem,var(--radix-popover-content-available-height))] w-[min(26rem,calc(100vw-2rem))] overflow-y-auto rounded-lg bg-popover p-4 text-sm leading-relaxed text-popover-foreground shadow-lg ring-1 ring-foreground/15 outline-none"
        >
          <div className="flex items-start gap-2">
            <div className="min-w-0 flex-1">
              <SourceTitle source={source} />
            </div>
            <Popover.Close
              aria-label="Close"
              className="-mt-1 -mr-1 rounded p-1.5 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="size-4" />
            </Popover.Close>
          </div>
          <Quotes quotes={source.quotes} />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

export function Quotes({ quotes }: { quotes: string[] }) {
  return cleanQuotes(quotes).map((quote, i) => (
    <blockquote
      key={i}
      className="mt-2 max-w-[62ch] border-l-2 pl-3 break-words text-muted-foreground"
    >
      {quote}
    </blockquote>
  ));
}

/** Plain text in which tags like [S3] become buttons. */
export function CitedText({ children }: { children: string }) {
  return children
    .split(/\[(S\d+)\]/)
    .map((piece, i) => (i % 2 ? <SourceTag key={i} id={piece} /> : piece));
}

/**
 * Markdown in which tags like [S3] become buttons. Reports have already turned
 * theirs into links, written [\[S3\]](https://…), so those are changed back.
 */
export function CitedMarkdown({ children, className }: { children: string; className: string }) {
  const sources = useContext(SourcesContext);
  const text = children
    .replace(/\[\\\[(S\d+)\\\]\]\([^)\s]*\)/g, (link, id) => (sources.has(id) ? `[${id}]` : link))
    .replace(/(?<!\\)\[(S\d+)\](?!\()/g, "[$1](#source-$1)");
  return (
    <div className={className}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) =>
            href?.startsWith("#source-") ? (
              <SourceTag id={href.slice("#source-".length)} />
            ) : (
              <a href={href} target="_blank" rel="noreferrer">
                {children}
              </a>
            ),
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
