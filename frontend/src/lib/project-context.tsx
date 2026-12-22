"use client";

import { createContext, useContext } from "react";
import type { Project } from "./types";

/** Sent after the name or folder may have changed, so the sidebar can catch up. */
export const PROJECT_RENAMED_EVENT = "sor:project-renamed";

interface ProjectContextValue {
  project: Project;
  /** Refetch after changing a stage, so the stepper and overview stay current. */
  refresh: () => Promise<void>;
}

export const ProjectContext = createContext<ProjectContextValue | null>(null);

export function useProject(): ProjectContextValue {
  const value = useContext(ProjectContext);
  if (!value) throw new Error("useProject must be used inside a project page");
  return value;
}
