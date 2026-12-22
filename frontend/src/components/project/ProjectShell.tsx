"use client";

import { useEffect, useState, useCallback } from "react";
import { useParams, usePathname } from "next/navigation";
import Link from "next/link";
import { ChevronLeft, Loader2, Users } from "lucide-react";
import { api } from "@/lib/api";
import type { Project } from "@/lib/types";
import { ProjectContext } from "@/lib/project-context";
import { StageStepper } from "@/components/project/StageStepper";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

/** Loads the project and wraps every page about it. */
export function ProjectShell({ children }: { children: React.ReactNode }) {
  const params = useParams();
  const pathname = usePathname();
  const projectId = params.id as string;
  const [project, setProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchProject = useCallback(async () => {
    try {
      const data = await api.getProject(projectId);
      setProject(data);
      setError(null);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : "Failed to load project";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [projectId]);

  useEffect(() => {
    fetchProject();
  }, [fetchProject, pathname]);

  if (loading) {
    return (
      <div className="flex items-center justify-center py-32 text-muted-foreground">
        <Loader2 className="size-5 animate-spin" />
        <span className="ml-3 text-sm">Loading project…</span>
      </div>
    );
  }

  // Once loaded, a failed background refresh shouldn't blank the page.
  if (!project) {
    return (
      <div className="p-6 lg:p-8 max-w-4xl mx-auto">
        <Card className="border-destructive/40 bg-destructive/10">
          <CardContent className="text-center py-6 space-y-4">
            <p className="text-sm text-destructive">{error || "Project not found"}</p>
            <Button asChild variant="link">
              <Link href="/">Back to Projects</Link>
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  const base = `/projects/${project.id}`;
  const isOverview = pathname === base;

  return (
    <ProjectContext.Provider value={{ project, refresh: fetchProject }}>
      <div className="mx-auto max-w-6xl p-4 lg:p-8">
        <div className="mb-4 flex items-center justify-between gap-4">
          {isOverview ? (
            <Link
              href="/"
              className="flex items-center gap-1 text-sm font-medium hover:text-primary"
            >
              <ChevronLeft className="size-4 shrink-0" />
              Projects
            </Link>
          ) : (
            <Link
              href={base}
              className="flex min-w-0 items-center gap-1 text-sm font-medium hover:text-primary"
            >
              <ChevronLeft className="size-4 shrink-0" />
              <span className="truncate">{project.name}</span>
            </Link>
          )}
          <Button asChild variant="outline">
            <Link href={`${base}/agents`}>
              <Users />
              Agents
            </Link>
          </Button>
        </div>
        {/* The overview lists every stage in full, so it doesn't need the stepper. */}
        {!isOverview && (
          <div className="mb-8">
            <StageStepper project={project} />
          </div>
        )}
        {children}
      </div>
    </ProjectContext.Provider>
  );
}
