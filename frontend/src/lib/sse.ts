import { api } from "./api";
import { authFetch } from "./auth";
import type { Source, ConflictReport } from "./types";

interface AgentEvent {
  agent_id: string;
  agent_name: string;
}

export type AgentStartEvent = AgentEvent & { round?: 1 | 2; waiting?: boolean };

export type AgentCompleteEvent = AgentEvent & {
  content: string;
  sources: Source[];
  searches: string[];
};

export interface SSECallbacks {
  onStageStart?: () => void;
  onAgentStart?: (data: AgentStartEvent) => void;
  onAgentComplete?: (data: AgentCompleteEvent) => void;
  onAgentError?: (data: AgentEvent & { error: string }) => void;
  onConflictComplete?: (data: ConflictReport) => void;
  /** The run finished and its result is saved. */
  onStageComplete?: () => void;
  /** The run failed, or could not be started. Nothing new was saved. */
  onError?: (error: Error) => void;
}

const RECONNECT_DELAY_MS = 3000;
const MAX_FAILED_RECONNECTS = 20;

/**
 * Runs a stage, or joins it if it is already running, and reports progress.
 *
 * The run belongs to the server. If the connection drops we rejoin, and the
 * server replays the run's events from the start. If the run ended while we
 * were away, the saved result tells us how it went.
 *
 * With `attach` we only ever join an existing run, never start one.
 *
 * Uses fetch + ReadableStream rather than EventSource, which hides HTTP
 * status codes and can't send an Authorization header.
 */
export function runStageSSE(
  projectId: string,
  stageNum: number,
  callbacks: SSECallbacks,
  { attach = false }: { attach?: boolean } = {}
): () => void {
  const controller = new AbortController();
  const { signal } = controller;
  const path = `/api/projects/${projectId}/stages/${stageNum}/run`;
  let resultId: string | null = null;

  /** Returns true once the run has reached its end. */
  function dispatch(event: string, data: unknown): boolean {
    switch (event) {
      case "stage_start":
        resultId = (data as { stage_result_id: string }).stage_result_id;
        callbacks.onStageStart?.();
        return false;
      case "agent_start":
        callbacks.onAgentStart?.(data as AgentStartEvent);
        return false;
      case "agent_complete":
        callbacks.onAgentComplete?.(data as AgentCompleteEvent);
        return false;
      case "agent_error":
        callbacks.onAgentError?.(data as AgentEvent & { error: string });
        return false;
      case "conflict_complete":
        callbacks.onConflictComplete?.(data as ConflictReport);
        return false;
      case "stage_complete": {
        const { error } = data as { error?: string };
        if (error) callbacks.onError?.(new Error(error));
        else callbacks.onStageComplete?.();
        return true;
      }
      default:
        return false;
    }
  }

  /** Reads events until the run ends (true) or the stream does (false). */
  async function consume(body: ReadableStream<Uint8Array>): Promise<boolean> {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) return false;
      // The server separates lines with \r\n, and a chunk can end mid-pair.
      buffer = (buffer + decoder.decode(value, { stream: true })).replace(/\r\n/g, "\n");
      let end: number;
      while ((end = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, end);
        buffer = buffer.slice(end + 2);
        let event = "";
        let data = "";
        for (const line of frame.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) data = line.slice(5).trim();
        }
        if (event && data && dispatch(event, JSON.parse(data))) return true;
      }
    }
  }

  /** The run is over but we missed the ending. Work out how it went. */
  async function settle() {
    const saved = await api.getStageResult(projectId, stageNum);
    if (signal.aborted) return;
    if (!resultId || saved?.id === resultId) callbacks.onStageComplete?.();
    else {
      callbacks.onError?.(
        new Error("The run ended before it could save a result. Run the stage again.")
      );
    }
  }

  (async () => {
    let joining = attach;
    let failures = 0;
    while (!signal.aborted) {
      try {
        const res = await authFetch(joining ? `${path}?attach=true` : path, { signal });
        if (joining && res.status === 409) return await settle();
        if (res.ok && res.body) {
          joining = true;
          failures = 0;
          if (await consume(res.body)) return;
        } else if (!joining || res.status < 500) {
          const body = await res.json().catch(() => null);
          callbacks.onError?.(
            new Error(body?.detail ?? `Request failed with status ${res.status}`)
          );
          return;
        }
      } catch (err) {
        if (signal.aborted) return;
        if (!joining) {
          const message = err instanceof Error ? err.message : String(err);
          callbacks.onError?.(new Error(`Unable to reach the server: ${message}`));
          return;
        }
      }
      if (++failures > MAX_FAILED_RECONNECTS) {
        callbacks.onError?.(
          new Error("Lost contact with the server. The run may still finish; reload to check.")
        );
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, RECONNECT_DELAY_MS));
    }
  })();

  return () => controller.abort();
}
