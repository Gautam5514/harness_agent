"use client";

import Link from "next/link";
import { useActionState, useEffect, useState } from "react";

import { askResearch, getJob } from "@/app/(app)/actions";
import { Badge, Card, Field, Input, Notice, Select, SubmitButton, Textarea } from "@/components/ui";
import { money } from "@/lib/format";
import type { Job, JobKind } from "@/lib/types";

export function AskForm() {
  const [kind, setKind] = useState<JobKind>("question");
  const [state, action] = useActionState(askResearch, null);

  return (
    <div className="space-y-6">
      <Card>
        <form action={action} className="space-y-4">
          <Field label="What do you want?" htmlFor="kind">
            <Select id="kind" name="kind" value={kind} onChange={(e) => setKind(e.target.value as JobKind)}>
              <option value="question">Answer a question</option>
              <option value="brief">What changed in my niche</option>
              <option value="competitor">Research a competitor</option>
            </Select>
          </Field>
          {kind === "question" && (
            <Field label="Your question" htmlFor="text" hint="Be specific. Your business profile is added automatically.">
              <Textarea id="text" name="text" required minLength={5} maxLength={1000}
                placeholder="What are online fitness coaches in India charging for 12-week programs?" />
            </Field>
          )}
          {kind === "brief" && (
            <Field label="Look back" htmlFor="days">
              <Select id="days" name="days" defaultValue="7">
                <option value="7">Last 7 days</option>
                <option value="30">Last 30 days</option>
                <option value="90">Last 90 days</option>
              </Select>
            </Field>
          )}
          {kind === "competitor" && (
            <Field label="Competitor name or website" htmlFor="target">
              <Input id="target" name="target" required maxLength={300} placeholder="fittr.com" />
            </Field>
          )}
          <Notice state={state} />
          <SubmitButton pendingText="Sending…">Start research</SubmitButton>
        </form>
      </Card>
      {state?.jobId && <JobStatus key={state.jobId} jobId={state.jobId} />}
    </div>
  );
}

function JobStatus({ jobId }: { jobId: number }) {
  const [job, setJob] = useState<Job | null>(null);

  useEffect(() => {
    let stop = false;
    const tick = async () => {
      const next = await getJob(jobId);
      if (stop) return;
      setJob(next);
      if (!next || next.status === "queued" || next.status === "running") setTimeout(tick, 4000);
    };
    tick();
    return () => { stop = true; };
  }, [jobId]);

  const status = job?.status ?? "queued";
  return (
    <Card title="Research status">
      <div className="flex items-center gap-3 text-sm">
        {status === "queued" && <><Badge tone="amber">Waiting</Badge> In line, starting soon…</>}
        {status === "running" && <><Badge tone="indigo">Researching</Badge> Searching and reading sources. Usually 1–3 minutes.</>}
        {status === "done" && job?.report_id && (
          <>
            <Badge tone="green">Done</Badge>
            <span>Cost {money(job.cost_usd)}.</span>
            <Link href={`/reports/${job.report_id}`} className="font-medium text-indigo-600 hover:underline">Open the report →</Link>
          </>
        )}
        {status === "failed" && <><Badge tone="red">Failed</Badge> {job?.message || "Something went wrong."}</>}
      </div>
      {(status === "queued" || status === "running") && (
        <p className="mt-3 text-xs text-slate-500">You can leave this page. The report will appear under Reports, and on Telegram if connected.</p>
      )}
    </Card>
  );
}
