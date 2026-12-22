import { REPO_URL, RESEARCHER, SITE_NAME } from "@/lib/site";

const STEPS: [name: string, what: string][] = [
  ["Framing", "Four agents question the question itself."],
  ["Evidence", "Five gather what is known and weigh how good it is."],
  ["Findings", "Four interpret it. Four critics then try to break the interpretation."],
  ["Outputs", "What survives becomes a report, a brief, decisions and concepts."],
];

/** What this site is and who made it, for someone who arrived from a link. */
export function VisitorIntro() {
  return (
    <div className="mb-10">
      <h1 className="text-3xl font-semibold tracking-tight text-balance">{SITE_NAME}</h1>
      <p className="mt-3 max-w-[56ch] text-lg leading-relaxed text-pretty">
        Most AI research tools collapse several model runs into one confident answer. This one
        keeps the disagreement visible, and leaves the judgment to a human researcher.
      </p>
      <p className="mt-3 text-sm text-muted-foreground">
        Made by <span className="font-medium text-foreground">{RESEARCHER.name}</span> ·{" "}
        <a className="font-medium text-primary underline underline-offset-4" href={RESEARCHER.url}>
          {RESEARCHER.linkLabel}
        </a>{" "}
        ·{" "}
        <a className="font-medium text-primary underline underline-offset-4" href={REPO_URL}>
          How it&apos;s built
        </a>
      </p>

      <h2 className="mt-10 text-base font-semibold">How it works</h2>
      <ol className="mt-3 grid gap-x-6 gap-y-4 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map(([name, what], i) => (
          <li key={name} className="border-t-2 border-foreground/15 pt-3 text-sm leading-relaxed">
            <p className="font-semibold">
              {i + 1}. {name}
            </p>
            <p className="mt-0.5 text-muted-foreground">{what}</p>
          </li>
        ))}
      </ol>
      <p className="mt-4 text-sm text-muted-foreground">
        A person reads and approves each of the first three before the next one starts.
      </p>
    </div>
  );
}
