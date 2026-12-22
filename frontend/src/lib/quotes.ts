const ABBREVIATION = /\b(vs|e\.g|i\.e|al|approx|no)\.$/i;

/** Web excerpts arrive with stray Markdown and stop where the search tool cut them. */
export function cleanQuote(raw: string): string {
  const pieces = raw
    .split(/\n+/)
    .map((piece) => piece.trim())
    // Table rows and headings aren't part of the sentence being quoted.
    .filter((piece) => piece && !piece.startsWith("|") && !/^#{1,6}\s/.test(piece));
  const text = (pieces.length > 0 ? pieces : [raw])
    .map(stripMarkdown)
    .filter(Boolean)
    .map((piece) => (endsCleanly(piece) ? piece : `${piece.replace(/[\s.…]+$/, dotOf(piece))}…`))
    .join(" ");
  return text || raw;
}

/** Tidied quotes, without any that only repeat part of another. */
export function cleanQuotes(quotes: string[]): string[] {
  const cleaned = [...new Set(quotes.map(cleanQuote))];
  const core = (q: string) => q.replace(/…$/, "").trim();
  return cleaned.filter(
    (q, i) => !cleaned.some((other, j) => i !== j && other !== q && other.includes(core(q)))
  );
}

function stripMarkdown(text: string): string {
  return text
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/\*\*/g, "")
    .replace(/\*(\S(?:[^*]*\S)?)\*/g, "$1")
    .replace(/(^|[\s?!.:])#{1,6}(?=\s|$)/g, "$1")
    .replace(/\s*\|\s*/g, " · ")
    .replace(/\s+/g, " ")
    .trim();
}

function endsCleanly(text: string): boolean {
  return /[.!?]["'”’)]*$/.test(text) && !/\.{2,}$/.test(text) && !ABBREVIATION.test(text);
}

/** Keep the full stop of an abbreviation such as "vs." before the ellipsis. */
function dotOf(text: string): string {
  return ABBREVIATION.test(text) ? ". " : "";
}
