import type { Source, StageResult } from "./types";

/** Every source these stages cite, once each, with quotes merged. */
export function collectSources(results: StageResult[]): Source[] {
  const byId = new Map<string, Source>();
  for (const result of results) {
    const cited = result.agent_outputs.flatMap((o) => o.sources);
    for (const source of [...cited, ...result.kept_sources]) {
      const quotes = [...(byId.get(source.id)?.quotes ?? []), ...source.quotes];
      byId.set(source.id, { ...source, quotes: [...new Set(quotes)] });
    }
  }
  return [...byId.values()].sort((a, b) => Number(a.id.slice(1)) - Number(b.id.slice(1)));
}
