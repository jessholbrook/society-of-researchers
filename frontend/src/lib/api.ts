import { authFetch } from "./auth";
import type { AgentConfig, Project, OutputKind, SavedOutput, StageResult, UploadedDocument } from "./types";

export async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await authFetch(path, {
    ...options,
    // The browser has to set the type itself for uploads, to include the boundary.
    headers: options?.body instanceof FormData ? {} : { "Content-Type": "application/json" },
  });
  if (!res.ok) throw new Error(errorMessage(res.status, await res.text()));
  return res.json();
}

/** The server's own explanation if it gave one, otherwise the raw response. */
function errorMessage(status: number, body: string): string {
  try {
    const { detail } = JSON.parse(body);
    if (typeof detail === "string") return detail;
  } catch {}
  return `API error ${status}: ${body}`;
}

function outputPath(projectId: string, kind: OutputKind): string {
  return `/api/projects/${projectId}/${kind === "report" ? "report" : `outputs/${kind}`}`;
}

export const api = {
  // Projects
  listProjects: () => apiFetch<Project[]>("/api/projects"),
  getProject: (id: string) => apiFetch<Project>(`/api/projects/${id}`),
  createProject: (data: { name: string; research_question: string; context?: string; folder?: string; steps: 4 | 6 }) =>
    apiFetch<Project>("/api/projects", { method: "POST", body: JSON.stringify(data) }),
  updateProject: (id: string, data: { name?: string; research_question?: string; context?: string; folder?: string; web_search?: boolean }) =>
    apiFetch<{ ok: boolean }>(`/api/projects/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteProject: (id: string) =>
    apiFetch<{ ok: boolean }>(`/api/projects/${id}`, { method: "DELETE" }),

  // Documents
  listDocuments: (projectId: string) =>
    apiFetch<UploadedDocument[]>(`/api/projects/${projectId}/documents`),
  uploadDocument: (projectId: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return apiFetch<UploadedDocument>(`/api/projects/${projectId}/documents`, {
      method: "POST",
      body,
    });
  },
  deleteDocument: (projectId: string, docId: string) =>
    apiFetch<{ ok: boolean }>(`/api/projects/${projectId}/documents/${docId}`, {
      method: "DELETE",
    }),

  // Stages
  getStageResult: (projectId: string, stageNum: number) =>
    apiFetch<StageResult | null>(`/api/projects/${projectId}/stages/${stageNum}`),
  approveStage: (projectId: string, stageNum: number) =>
    apiFetch<{ ok: boolean; next_stage?: number; complete?: boolean }>(`/api/projects/${projectId}/stages/${stageNum}/approve`, { method: "POST" }),
  getOutput: (projectId: string, kind: OutputKind) =>
    apiFetch<SavedOutput>(outputPath(projectId, kind)),
  generateOutput: (projectId: string, kind: OutputKind) =>
    apiFetch<SavedOutput>(outputPath(projectId, kind), {
      method: "POST",
      signal: AbortSignal.timeout(300_000), // 5 minute timeout
    }),
  saveOverride: (projectId: string, stageNum: number, content: string, notes?: string) =>
    apiFetch<{ ok: boolean }>(`/api/projects/${projectId}/stages/${stageNum}/override`, {
      method: "PUT",
      body: JSON.stringify({ content, notes: notes || "" }),
    }),

  // Agents
  listAgents: (params?: { stage?: number; project_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.stage !== undefined) qs.set("stage", String(params.stage));
    if (params?.project_id) qs.set("project_id", params.project_id);
    return apiFetch<AgentConfig[]>(`/api/agents?${qs}`);
  },
  getAgent: (id: string) => apiFetch<AgentConfig>(`/api/agents/${id}`),
  createAgent: (data: Partial<AgentConfig>) =>
    apiFetch<AgentConfig>("/api/agents", { method: "POST", body: JSON.stringify(data) }),
  updateAgent: (id: string, data: Partial<AgentConfig>) =>
    apiFetch<{ ok: boolean }>(`/api/agents/${id}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteAgent: (id: string) =>
    apiFetch<{ ok: boolean }>(`/api/agents/${id}`, { method: "DELETE" }),
  toggleAgent: (id: string) =>
    apiFetch<{ ok: boolean; enabled: boolean }>(`/api/agents/${id}/toggle`, { method: "POST" }),
};
