import type { Metadata } from "next";
import { ProjectShell } from "@/components/project/ProjectShell";
import { fetchPublicProject } from "@/lib/public-project";
import { SITE_NAME } from "@/lib/site";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const project = await fetchPublicProject((await params).id);
  // A private project's name must not reach link previews.
  if (!project) return { title: { default: "Project", template: `%s · ${SITE_NAME}` } };
  return {
    title: { default: project.name, template: `%s · ${project.name}` },
    description: project.research_question,
  };
}

export default function ProjectLayout({ children }: { children: React.ReactNode }) {
  return <ProjectShell>{children}</ProjectShell>;
}
