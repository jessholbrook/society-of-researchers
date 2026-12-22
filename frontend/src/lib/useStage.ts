"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api";
import { runStageSSE } from "./sse";
import type { AgentOutput, StageResult } from "./types";

/** Loads a stage, runs it, and keeps it up to date while a run is in progress. */
export function useStage(
  projectId: string,
  stageNum: number,
  onStageChanged: () => Promise<void>
) {
  const [result, setResult] = useState<StageResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [loaded, setLoaded] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const stopFollowing = useRef<(() => void) | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await api.getStageResult(projectId, stageNum);
      setResult(data);
      setLoaded(true);
      setError(null);
      return data;
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load stage");
    } finally {
      setLoading(false);
    }
  }, [projectId, stageNum]);

  const follow = useCallback(
    (attach: boolean) => {
      stopFollowing.current?.();
      setIsRunning(true);
      setError(null);

      const updateAgent = (agentId: string, changes: Partial<AgentOutput>) =>
        setResult(
          (prev) =>
            prev && {
              ...prev,
              agent_outputs: prev.agent_outputs.map((o) =>
                o.agent_id === agentId ? { ...o, ...changes } : o
              ),
            }
        );

      stopFollowing.current = runStageSSE(
        projectId,
        stageNum,
        {
          // Also fires when we rejoin a run and its events replay from the start.
          onStageStart: () => {
            setResult((prev) => ({
              id: "",
              project_id: projectId,
              stage_number: stageNum,
              approved_at: null,
              created_at: new Date().toISOString(),
              human_override: prev?.human_override ?? null,
              human_notes: prev?.human_notes ?? "",
              kept_sources: prev?.kept_sources ?? [],
              status: "running",
              agent_outputs: [],
              conflict_report: null,
            }));
            onStageChanged();
          },
          // Critics are announced twice: while they wait, and when they begin.
          onAgentStart: ({ agent_id, agent_name, round = 1, waiting = false }) =>
            setResult(
              (prev) =>
                prev && {
                  ...prev,
                  agent_outputs: [
                    ...prev.agent_outputs.filter((o) => o.agent_id !== agent_id),
                    {
                      id: agent_id,
                      agent_id,
                      agent_name,
                      stage: stageNum,
                      project_id: projectId,
                      content: "",
                      claims: [],
                      sources: [],
                      searches: [],
                      round,
                      status: waiting ? "pending" : "running",
                      error: null,
                      created_at: new Date().toISOString(),
                    },
                  ],
                }
            ),
          onAgentComplete: ({ agent_id, content, sources, searches }) =>
            updateAgent(agent_id, { content, sources, searches, status: "complete" }),
          onAgentError: ({ agent_id, error }) =>
            updateAgent(agent_id, { error, status: "error" }),
          onStageComplete: async () => {
            await Promise.all([load(), onStageChanged()]);
            setIsRunning(false);
          },
          onError: async (err) => {
            await Promise.all([load(), onStageChanged()]); // back to the last saved result
            setIsRunning(false);
            setError(err.message);
          },
        },
        { attach }
      );
    },
    [projectId, stageNum, load, onStageChanged]
  );

  // Load the stage, and pick up a run that is already in progress.
  useEffect(() => {
    let cancelled = false;
    load().then((data) => {
      if (!cancelled && data?.status === "running") follow(true);
    });
    return () => {
      cancelled = true;
      stopFollowing.current?.();
    };
  }, [load, follow]);

  const run = useCallback(() => follow(false), [follow]);

  return { result, setResult, loading, loaded, isRunning, error, setError, run };
}
