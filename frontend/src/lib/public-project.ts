import { cache } from "react";
import { API_BASE } from "./auth";
import type { Project } from "./types";

const TIMEOUT_MS = 3000;

/**
 * The project as a stranger sees it, or null if it's private. Runs on the Next
 * server for page titles and link previews, and never waits long.
 */
export const fetchPublicProject = cache(async (id: string): Promise<Project | null> => {
  const base = API_BASE || "http://localhost:8000";
  try {
    const res = await fetch(`${base}/api/projects/${encodeURIComponent(id)}`, {
      cache: "no-store", // so unpublishing takes effect at once
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
    if (!res.ok) return null;
    const project: Project = await res.json();
    // With no password on the server, private projects are readable too.
    return project.public ? project : null;
  } catch {
    return null;
  }
});
