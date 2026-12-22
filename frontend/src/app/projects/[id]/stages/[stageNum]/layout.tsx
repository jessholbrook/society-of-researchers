import type { Metadata } from "next";
import { fetchPublicProject } from "@/lib/public-project";
import { pipelineOf } from "@/lib/stages";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string; stageNum: string }>;
}): Promise<Metadata> {
  const { id, stageNum } = await params;
  const project = await fetchPublicProject(id);
  const stage = project && pipelineOf(project).stages.find((s) => s.num === Number(stageNum));
  return { title: stage?.name ?? `Step ${stageNum}` };
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
