import type { ConflictReport } from "@/lib/types";
import { CitedText } from "./Cited";
import { Disclosure, Section } from "./Section";

export function Disagreements({ report }: { report: ConflictReport }) {
  const { disagreements, unresolved_tensions: tensions = [] } = report;
  return (
    <Section title={`Where they disagree (${disagreements.length})`}>
      {disagreements.length === 0 && (
        <p className="text-sm text-muted-foreground">
          The analysis found no disagreements between the agents.
        </p>
      )}
      {disagreements.map((d, i) => (
        <article key={i} className="rounded-lg bg-card p-4 ring-1 ring-foreground/10">
          <h3 className="text-sm font-semibold">{d.topic}</h3>
          <p className="mt-1 max-w-[72ch] text-sm leading-relaxed text-muted-foreground">
            <CitedText>{d.summary}</CitedText>
          </p>
          <div className="mt-3 grid gap-x-6 gap-y-4 border-t pt-3 md:grid-cols-2">
            {d.positions.map((p, j) => (
              <div key={j} className="text-sm leading-relaxed">
                <p className="font-medium">{p.agent_name}</p>
                <p className="mt-0.5">
                  <CitedText>{p.position}</CitedText>
                </p>
                {p.evidence && (
                  <p className="mt-1 text-muted-foreground">
                    Basis: <CitedText>{p.evidence}</CitedText>
                  </p>
                )}
              </div>
            ))}
          </div>
        </article>
      ))}
      {tensions.length > 0 && <BulletBox title="Still unresolved" items={tensions} />}
    </Section>
  );
}

export function Flags({ report }: { report: ConflictReport }) {
  const unsourced = report.evidence_chain_breaks ?? [];
  const contradictions = report.within_agent_contradictions ?? [];
  const total = unsourced.length + contradictions.length;
  if (total === 0) return null;
  return (
    <Section title={`Check before you rely on this (${total})`}>
      {unsourced.length > 0 && (
        <BulletBox warn title="Claims without a source" items={unsourced} />
      )}
      {contradictions.length > 0 && (
        <BulletBox warn title="Agents contradicting themselves" items={contradictions} />
      )}
    </Section>
  );
}

export function Agreements({ report }: { report: ConflictReport }) {
  if (report.agreements.length === 0) return null;
  return (
    <Disclosure title={`Where they agree (${report.agreements.length})`}>
      <ul className="space-y-4">
        {report.agreements.map((a, i) => (
          <li key={i} className="max-w-[72ch] text-sm leading-relaxed">
            <p className="font-medium">{a.topic}</p>
            <p className="text-muted-foreground">
              <CitedText>{a.summary}</CitedText>
            </p>
            {(a.evidence ?? []).length > 0 && (
              <p className="mt-1 text-muted-foreground">
                Basis: <CitedText>{a.evidence.join("; ")}</CitedText>
              </p>
            )}
            {(a.supporting_agents ?? []).length > 0 && (
              <p className="mt-1 text-xs text-muted-foreground">
                {a.supporting_agents.join(", ")}
              </p>
            )}
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}

function BulletBox({
  title,
  items,
  warn = false,
}: {
  title: string;
  items: string[];
  warn?: boolean;
}) {
  return (
    <div
      className={
        warn
          ? "rounded-lg bg-amber-50 p-4 text-amber-950 ring-1 ring-amber-300"
          : "rounded-lg bg-card p-4 ring-1 ring-foreground/10"
      }
    >
      <h3 className="text-sm font-semibold">{title}</h3>
      <ul className="mt-2 max-w-[72ch] list-disc space-y-1.5 pl-5 text-sm leading-relaxed">
        {items.map((item, i) => (
          <li key={i}>
            <CitedText>{item}</CitedText>
          </li>
        ))}
      </ul>
    </div>
  );
}
