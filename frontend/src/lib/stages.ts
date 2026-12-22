import type { Project } from "./types";

export interface Stage {
  num: number;
  name: string;
  description: string;
}

interface Pipeline {
  /** Stages that agents run and you approve. */
  stages: Stage[];
  /** The last step of a four-step project: made on request, never approved. */
  outputs: Stage | null;
}

function numbered(...stages: [name: string, description: string][]): Stage[] {
  return stages.map(([name, description], i) => ({ num: i + 1, name, description }));
}

const SIX: Pipeline = {
  stages: numbered(
    ["Problem Framing", "Define the research question, scope, and stakeholder landscape."],
    ["Evidence Gathering", "Identify and gather evidence from multiple sources."],
    [
      "Analysis & Interpretation",
      "Analyze evidence through multiple lenses, surface patterns and conflicts.",
    ],
    ["Insight Synthesis", "Synthesize findings into actionable insights with confidence levels."],
    ["Communication", "Generate tailored deliverables for different audiences."],
    [
      "Prototype & Intervention",
      "Design interventions and prototypes grounded in research findings.",
    ]
  ),
  outputs: null,
};

const FOUR: Pipeline = {
  stages: numbered(
    ["Framing", "Is this the right question?"],
    ["Evidence", "What is known, and how good is it?"],
    ["Findings", "What does the evidence mean, and does that hold up to criticism?"]
  ),
  outputs: {
    num: 4,
    name: "Outputs",
    description: "Turn the findings you approved into a report, brief, decisions or concepts.",
  },
};

/** Projects made before the four-step version keep their six stages. */
export function pipelineOf(project: Pick<Project, "steps">): Pipeline {
  return project.steps === 4 ? FOUR : SIX;
}

export function stepName(project: Project): string {
  const { stages, outputs } = pipelineOf(project);
  const step = [...stages, ...(outputs ? [outputs] : [])].find(
    (s) => s.num === project.current_stage
  );
  return step?.name ?? "Unknown";
}
