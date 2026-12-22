import type { Source, StageResult } from "./types";

/** Every source this stage cites, once each, with quotes merged. */
export function collectSources(result: StageResult | null): Source[] {
  if (!result) return [];
  const cited = result.agent_outputs.flatMap((o) => o.sources);
  const byId = new Map<string, Source>();
  for (const source of [...cited, ...result.kept_sources]) {
    const quotes = [...(byId.get(source.id)?.quotes ?? []), ...source.quotes];
    byId.set(source.id, { ...source, quotes: [...new Set(quotes)] });
  }
  return [...byId.values()].sort((a, b) => Number(a.id.slice(1)) - Number(b.id.slice(1)));
}

export const sourceAnchor = (id: string) => `source-${id}`;
