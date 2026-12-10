import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Badge, Card, Skeleton } from "@/components/ui";
import { BackendError, backend } from "@/lib/backend";
import { KIND_LABEL, money, when } from "@/lib/format";
import type { Finding, Report } from "@/lib/types";

import { Feedback } from "./feedback";

const SECTIONS: [Finding["kind"], string][] = [
  ["opportunity", "What's working"],
  ["trend", "Trends"],
  ["threat", "What's fading or risky"],
  ["new", "New things coming"],
  ["competitor", "Competitor moves"],
  ["idea", "Ideas"],
];

function safeUrl(url: string) {
  return /^https?:\/\//i.test(url) ? url : null;
}

async function ReportView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  let report: Report;
  try {
    report = await backend<Report>(`/api/reports/${id}`);
  } catch (error) {
    if (error instanceof BackendError && error.status === 404) notFound();
    throw error;
  }

  return (
    <article className="space-y-6">
      <header>
        <Link href="/reports" className="text-sm text-slate-500 hover:text-slate-900">← Reports</Link>
        <h1 className="mt-3 text-2xl font-semibold tracking-tight">{report.title}</h1>
        <p className="mt-2 flex items-center gap-2 text-xs text-slate-500">
          <Badge>{KIND_LABEL[report.kind]}</Badge> {when(report.created_at)} · {money(report.cost_usd)}
          {report.download_url && (
            <a href={report.download_url} className="ml-2 text-indigo-600 hover:underline">Download .md</a>
          )}
        </p>
      </header>

      {report.summary && <Card><p className="leading-relaxed text-slate-700">{report.summary}</p></Card>}

      {report.actions.length > 0 && (
        <Card title="What this means for you">
          <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-700">
            {report.actions.map((a, i) => <li key={i}>{a}</li>)}
          </ol>
        </Card>
      )}

      {SECTIONS.map(([kind, heading]) => {
        const group = report.findings.filter((f) => f.kind === kind);
        if (group.length === 0) return null;
        return (
          <Card key={kind} title={heading}>
            <ul className="space-y-5">
              {group.map((f) => {
                const url = safeUrl(f.source_url);
                return (
                  <li key={f.id} className="border-l-2 border-slate-200 pl-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="font-medium text-slate-900">{f.title}</h3>
                      {f.confidence === "low" && <Badge tone="amber">Unconfirmed</Badge>}
                    </div>
                    <p className="mt-1 text-sm text-slate-700">{f.detail}</p>
                    {f.why_it_matters && <p className="mt-1 text-sm text-slate-500"><span className="font-medium">Why it matters:</span> {f.why_it_matters}</p>}
                    <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs text-slate-400">
                        {url ? <a href={url} target="_blank" rel="noopener noreferrer nofollow" className="text-indigo-600 hover:underline">Source</a> : "No link"}
                        {f.source_date && ` · ${f.source_date}`}
                      </p>
                      <Feedback id={f.id} value={f.feedback} />
                    </div>
                  </li>
                );
              })}
            </ul>
          </Card>
        );
      })}

      {report.findings.length === 0 && (
        <Card><p className="text-sm text-slate-500">Nothing new with a reliable source this time.</p></Card>
      )}
    </article>
  );
}

export default function ReportPage({ params }: PageProps<"/reports/[id]">) {
  return (
    <Suspense fallback={<Skeleton lines={8} />}>
      <ReportView params={params} />
    </Suspense>
  );
}
