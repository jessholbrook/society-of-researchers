import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { sourceAnchor } from "@/lib/sources";

/** Opens the source list at this source, wherever it is folded away. */
function showSource(id: string) {
  const target = document.getElementById(sourceAnchor(id));
  const list = target?.closest("details");
  if (list) list.open = true;
  target?.scrollIntoView({ block: "center" });
  target?.focus({ preventScroll: true });
}

function SourceTag({ id }: { id: string }) {
  return (
    <button
      type="button"
      onClick={() => showSource(id)}
      aria-label={`Show source ${id}`}
      className="mx-0.5 rounded bg-sky-100 px-1.5 py-0.5 align-baseline text-xs font-medium text-sky-900 hover:bg-sky-200"
    >
      {id}
    </button>
  );
}

/** Plain text in which tags like [S3] become buttons. */
export function CitedText({ children }: { children: string }) {
  return children
    .split(/\[(S\d+)\]/)
    .map((piece, i) => (i % 2 ? <SourceTag key={i} id={piece} /> : piece));
}

/** An agent's markdown, in which tags like [S3] become buttons. */
export function CitedMarkdown({ children }: { children: string }) {
  return (
    <div className="agent-output">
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
        {children.replace(/\[(S\d+)\]/g, "[$1](#source-$1)")}
      </ReactMarkdown>
    </div>
  );
}
