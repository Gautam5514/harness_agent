import Link from "next/link";
import { Suspense } from "react";

import { Badge, Card, PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import { KIND_LABEL, money, when } from "@/lib/format";
import type { ReportSummary } from "@/lib/types";

export const metadata = { title: "Reports · Harness" };

async function ReportList() {
  const reports = await backend<ReportSummary[]>("/api/reports");
  if (reports.length === 0) {
    return (
      <Card>
        <p className="text-sm text-slate-500">
          No reports yet. <Link href="/ask" className="text-indigo-600 hover:underline">Ask your first question</Link>.
        </p>
      </Card>
    );
  }
  return (
    <ul className="space-y-3">
      {reports.map((r) => (
        <li key={r.id}>
          <Link href={`/reports/${r.id}`} className="block rounded-xl border border-slate-200 bg-white p-5 shadow-sm hover:border-indigo-300">
            <div className="flex items-center justify-between gap-4">
              <h2 className="truncate font-medium text-slate-900">{r.title}</h2>
              <Badge>{KIND_LABEL[r.kind]}</Badge>
            </div>
            {r.summary && <p className="mt-2 line-clamp-2 text-sm text-slate-600">{r.summary}</p>}
            <p className="mt-3 text-xs text-slate-400">{when(r.created_at)} · {money(r.cost_usd)}</p>
          </Link>
        </li>
      ))}
    </ul>
  );
}

export default function ReportsPage() {
  return (
    <>
      <PageHeader title="Reports" description="Everything your assistant has researched for you." />
      <Suspense fallback={<Skeleton lines={6} />}>
        <ReportList />
      </Suspense>
    </>
  );
}
