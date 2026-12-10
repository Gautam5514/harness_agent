import Link from "next/link";
import { Suspense } from "react";

import { Badge, Card, PageHeader, Skeleton } from "@/components/ui";
import { backend } from "@/lib/backend";
import { KIND_LABEL, money, when } from "@/lib/format";
import type { Me, ReportSummary } from "@/lib/types";

export const metadata = { title: "Dashboard · Harness" };

const SETUP = [
  { key: "profile", label: "Fill in your business profile", href: "/settings/profile" },
  { key: "api_key", label: "Add your AI API key", href: "/settings/keys" },
  { key: "telegram", label: "Connect your Telegram bot", href: "/settings/telegram" },
] as const;

async function Overview() {
  const [me, reports] = await Promise.all([
    backend<Me>("/api/me"),
    backend<ReportSummary[]>("/api/reports"),
  ]);
  const done = SETUP.filter((s) => me.setup[s.key]).length;
  const used = me.daily_limit_usd > 0 ? Math.min(100, (me.spent_today_usd / me.daily_limit_usd) * 100) : 100;

  return (
    <div className="space-y-6">
      {done < SETUP.length && (
        <Card title={`Finish setup (${done}/${SETUP.length})`} description="Three steps and your assistant is ready.">
          <ul className="space-y-2">
            {SETUP.map((s) => (
              <li key={s.key} className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
                <span className="flex items-center gap-3 text-sm">
                  <span className={me.setup[s.key] ? "text-emerald-600" : "text-slate-300"}>●</span>
                  {s.label}
                </span>
                {me.setup[s.key] ? (
                  <Badge tone="green">Done</Badge>
                ) : (
                  <Link href={s.href} className="text-sm font-medium text-indigo-600 hover:underline">Set up →</Link>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="grid gap-6 sm:grid-cols-2">
        <Card title="Spend today" description="On your own API key.">
          <p className="text-2xl font-semibold">
            {money(me.spent_today_usd)} <span className="text-sm font-normal text-slate-500">of {money(me.daily_limit_usd)}</span>
          </p>
          <div className="mt-3 h-2 rounded-full bg-slate-100">
            <div className="h-2 rounded-full bg-indigo-500" style={{ width: `${used}%` }} />
          </div>
          <Link href="/settings/account" className="mt-3 inline-block text-xs text-slate-500 hover:text-slate-900">Change limit</Link>
        </Card>
        <Card title="Ask something" description="Or message your bot on Telegram.">
          <Link href="/ask" className="inline-flex rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500">
            New research
          </Link>
        </Card>
      </div>

      <Card title="Recent reports" action={reports.length > 0 && <Link href="/reports" className="text-sm text-indigo-600 hover:underline">All reports</Link>}>
        {reports.length === 0 ? (
          <p className="text-sm text-slate-500">No reports yet. Your first one will show up here.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {reports.slice(0, 5).map((r) => (
              <li key={r.id}>
                <Link href={`/reports/${r.id}`} className="flex items-center justify-between gap-4 py-3 hover:text-indigo-700">
                  <span className="truncate text-sm font-medium">{r.title}</span>
                  <span className="flex shrink-0 items-center gap-2 text-xs text-slate-500">
                    <Badge>{KIND_LABEL[r.kind]}</Badge>{when(r.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

export default function DashboardPage() {
  return (
    <>
      <PageHeader title="Dashboard" />
      <Suspense fallback={<Skeleton lines={5} />}>
        <Overview />
      </Suspense>
    </>
  );
}
