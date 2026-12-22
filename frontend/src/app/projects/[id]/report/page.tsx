"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { useParams } from "next/navigation";
import {
  CircleAlert,
  FileText,
  Loader2,
  RefreshCw,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Project, SavedReport } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export default function ReportPage() {
  const params = useParams();
  const projectId = params.id as string;

  const [project, setProject] = useState<Project | null>(null);
  const [report, setReport] = useState<SavedReport | null>(null);
  const [loading, setLoading] = useState(true);
  const startedRef = useRef(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generateReport = useCallback(async () => {
    setGenerating(true);
    setError(null);
    try {
      setReport(await api.generateReport(projectId));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate report");
    } finally {
      setGenerating(false);
    }
  }, [projectId]);

  // Show the saved report. Only write one unprompted the first time a finished
  // project is opened; after that it takes a click.
  useEffect(() => {
    if (startedRef.current) return;
    startedRef.current = true;
    (async () => {
      try {
        const [projectData, saved] = await Promise.all([
          api.getProject(projectId),
          api.getReport(projectId),
        ]);
        setProject(projectData);
        setLoading(false);
        if (saved.report) setReport(saved);
        else if (projectData.state === "complete") await generateReport();
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "Failed to load report");
        setLoading(false);
      }
    })();
  }, [projectId, generateReport]);

  const totalAgents =
    project?.stage_results.reduce(
      (sum, sr) => sum + (sr.agent_outputs?.length ?? 0),
      0
    ) ?? 0;
  const approvedStages =
    project?.stage_results.filter((sr) => sr.status === "approved").length ?? 0;
  const totalAgreements =
    project?.stage_results.reduce((sum, sr) => {
      const cr = sr.conflict_report;
      return cr ? sum + (cr.agreements?.length ?? 0) : sum;
    }, 0) ?? 0;
  const totalDisagreements =
    project?.stage_results.reduce((sum, sr) => {
      const cr = sr.conflict_report;
      return cr ? sum + (cr.disagreements?.length ?? 0) : sum;
    }, 0) ?? 0;

  return (
    <div className="space-y-6 pb-12">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight">Research report</h1>
        {report?.report && (
          <Button variant="outline" onClick={generateReport} disabled={generating}>
            {generating ? <Loader2 className="animate-spin" /> : <RefreshCw />}
            {generating ? "Regenerating…" : "Regenerate"}
          </Button>
        )}
      </header>

      {error && (
        <Card className="border-destructive/40 bg-destructive/10">
          <CardContent className="flex items-start gap-3 py-4">
            <CircleAlert className="size-5 text-destructive flex-shrink-0 mt-0.5" />
            <div>
              <p className="text-sm font-medium text-destructive">
                Something went wrong with this report
              </p>
              <p className="text-sm text-destructive/80 mt-0.5">{error}</p>
            </div>
          </CardContent>
        </Card>
      )}

      {!loading && !generating && !report && project && (
        <Card>
          <CardContent className="text-center py-16 space-y-4">
            <p className="text-sm text-muted-foreground">
              {approvedStages < 6
                ? `No report yet. ${approvedStages} of 6 stages are approved, so a report now would be partial.`
                : "No report yet."}
            </p>
            <Button onClick={generateReport} size="lg" disabled={totalAgents === 0}>
              <FileText />
              Generate Report
            </Button>
          </CardContent>
        </Card>
      )}

      {report?.stale && !generating && (
        <Card className="border-amber-200 bg-amber-50">
          <CardContent className="py-3 text-sm text-amber-900">
            Stages have changed since this report was written. Regenerate it to include
            the changes.
          </CardContent>
        </Card>
      )}

      {generating && !report && (
        <Card>
          <CardContent className="text-center py-16">
            <div className="relative size-16 mx-auto mb-6">
              <div className="absolute inset-0 rounded-full border-4 border-muted" />
              <div className="absolute inset-0 rounded-full border-4 border-primary border-t-transparent animate-spin" />
              <div className="absolute inset-3 rounded-full bg-background flex items-center justify-center">
                <FileText className="size-5 text-primary" />
              </div>
            </div>
            <p className="text-base font-semibold mb-1">
              Generating Research Report
            </p>
            <p className="text-sm text-muted-foreground max-w-sm mx-auto">
              Synthesizing findings from {totalAgents} agent outputs…
            </p>
            <div className="flex justify-center gap-1 mt-6">
              {[0, 1, 2].map((i) => (
                <div
                  key={i}
                  className="size-2 rounded-full bg-primary animate-bounce"
                  style={{ animationDelay: `${i * 150}ms` }}
                />
              ))}
            </div>
          </CardContent>
        </Card>
      )}

      {report?.report && (
        <Card className="overflow-hidden p-0">
          <div className="px-6 lg:px-10 pt-8 pb-6 border-b">
            <div className="flex items-center gap-3 text-xs text-muted-foreground">
              <span className="font-medium">Society of Researchers</span>
              <span className="size-1 rounded-full bg-muted-foreground/40" />
              <span>Multi-Agent Research Report</span>
              <span className="size-1 rounded-full bg-muted-foreground/40" />
              <span>
                {new Date(report.generated_at ?? "").toLocaleDateString("en-US", {
                  year: "numeric",
                  month: "long",
                  day: "numeric",
                })}
              </span>
            </div>
          </div>

          <div className="px-6 lg:px-10 py-10">
            <div className="report-content">
              <ReactMarkdown remarkPlugins={[remarkGfm]}>{report.report}</ReactMarkdown>
            </div>
          </div>

          <div className="px-6 lg:px-10 py-5 border-t bg-muted/30">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>
                Generated from {approvedStages} stages, {totalAgents} agent outputs,{" "}
                {totalAgreements} agreements, {totalDisagreements} tensions
              </span>
            </div>
          </div>
        </Card>
      )}

      <style jsx global>{`
        .report-content {
          max-width: 72ch;
        }

        .report-content h1 {
          font-size: 1.6rem;
          font-weight: 700;
          color: var(--foreground);
          margin-top: 3rem;
          margin-bottom: 1.25rem;
          padding-bottom: 0.75rem;
          border-bottom: 1px solid var(--border);
          line-height: 1.25;
          letter-spacing: -0.01em;
        }
        .report-content h1:first-child {
          margin-top: 0;
        }

        .report-content h2 {
          font-size: 1.25rem;
          font-weight: 600;
          color: var(--foreground);
          margin-top: 2.5rem;
          margin-bottom: 1rem;
          padding-bottom: 0.5rem;
          border-bottom: 1px solid color-mix(in oklab, var(--border) 60%, transparent);
          line-height: 1.3;
          letter-spacing: -0.005em;
        }

        .report-content h3 {
          font-size: 1.05rem;
          font-weight: 600;
          color: var(--foreground);
          margin-top: 2rem;
          margin-bottom: 0.6rem;
          line-height: 1.4;
        }

        .report-content p {
          font-size: 0.925rem;
          color: var(--muted-foreground);
          line-height: 1.8;
          margin-bottom: 1.15rem;
        }

        .report-content strong {
          color: var(--foreground);
          font-weight: 600;
        }

        .report-content em {
          color: color-mix(in oklab, var(--muted-foreground) 80%, transparent);
          font-style: italic;
        }

        .report-content ul,
        .report-content ol {
          margin-top: 0.5rem;
          margin-bottom: 1.5rem;
          padding-left: 1.25rem;
        }

        .report-content ul {
          list-style: none;
          padding-left: 0;
        }

        .report-content ul > li {
          position: relative;
          padding-left: 1.25rem;
        }

        .report-content ul > li::before {
          content: "";
          position: absolute;
          left: 0;
          top: 0.65em;
          width: 6px;
          height: 6px;
          border-radius: 50%;
          background: var(--primary);
        }

        .report-content ol {
          list-style: decimal;
          padding-left: 1.5rem;
        }

        .report-content ol > li {
          padding-left: 0.35rem;
        }

        .report-content ol > li::marker {
          color: var(--primary);
          font-weight: 600;
          font-size: 0.9rem;
        }

        .report-content li {
          font-size: 0.925rem;
          color: var(--muted-foreground);
          line-height: 1.75;
          margin-bottom: 0.5rem;
        }

        .report-content li strong {
          color: var(--foreground);
        }

        .report-content hr {
          border: none;
          height: 1px;
          background: linear-gradient(to right, transparent, var(--border), transparent);
          margin: 2.5rem 0;
        }

        .report-content a {
          color: var(--primary);
          text-decoration: none;
          font-weight: 500;
          border-bottom: 1px solid color-mix(in oklab, var(--primary) 40%, transparent);
          transition: border-color 0.15s;
        }
        .report-content a:hover {
          border-bottom-color: var(--primary);
        }

        .report-content blockquote {
          border-left: 3px solid var(--primary);
          background: var(--muted);
          padding: 0.75rem 1.25rem;
          margin: 1.25rem 0;
          border-radius: 0 0.5rem 0.5rem 0;
        }
        .report-content blockquote p {
          color: var(--muted-foreground);
          font-style: italic;
          margin-bottom: 0;
        }

        .report-content table {
          display: block;
          overflow-x: auto;
          border-collapse: collapse;
          margin: 1.25rem 0;
          font-size: 0.875rem;
        }
        .report-content th,
        .report-content td {
          border: 1px solid var(--border);
          padding: 0.5rem 0.75rem;
          text-align: left;
        }

        .report-content code {
          background: var(--muted);
          padding: 0.15em 0.4em;
          border-radius: 4px;
          font-size: 0.85em;
          color: var(--foreground);
          font-family: ui-monospace, SFMono-Regular, "SF Mono", Menlo, monospace;
        }
      `}</style>
    </div>
  );
}
