import { CitedText } from "./Cited";

// The labels the analysis is asked to start its three paragraphs with.
const LABEL = /^(What holds up|What['’]s shaky|What to do next):\s*/;
const LONG = 400;

/** The AI's synthesis in paragraphs. Older ones came as a single dense block. */
export function synthesisParagraphs(text: string): string[] {
  const paragraphs = text.split(/\n{2,}/).filter((p) => p.trim());
  if (paragraphs.length !== 1 || text.length < LONG) return paragraphs;
  // Don't break after "vs." or "et al.", which don't end a sentence.
  return text.split(/(?<=[.!?])(?<!\b(?:vs|al|e\.g|i\.e)\.)\s+(?=[A-Z])/);
}

export function SynthesisText({ paragraphs }: { paragraphs: string[] }) {
  return (
    <div className="max-w-[62ch] space-y-3 text-[15px] leading-relaxed whitespace-pre-wrap">
      {paragraphs.map((paragraph, i) => {
        const label = paragraph.match(LABEL);
        return (
          <p key={i}>
            {label && <strong className="block font-semibold">{label[1]}</strong>}
            <CitedText>{label ? paragraph.slice(label[0].length) : paragraph}</CitedText>
          </p>
        );
      })}
    </div>
  );
}
