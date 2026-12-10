"use client";

import { useActionState } from "react";

import { saveSchedule } from "@/app/(app)/actions";
import { Card, Field, Notice, Select, SubmitButton } from "@/components/ui";
import type { Schedule } from "@/lib/types";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const HOURS = Array.from({ length: 24 }, (_, h) =>
  [h, `${h % 12 === 0 ? 12 : h % 12}:00 ${h < 12 ? "AM" : "PM"}`] as const);
const ZONES = ["Asia/Kolkata", "Asia/Dubai", "Asia/Singapore", "Europe/London", "Europe/Berlin",
  "America/New_York", "America/Chicago", "America/Los_Angeles", "Australia/Sydney", "UTC"];

export function BriefForm({ schedule }: { schedule: Schedule }) {
  const [state, action] = useActionState(saveSchedule, null);
  const zones = ZONES.includes(schedule.timezone) ? ZONES : [schedule.timezone, ...ZONES];
  return (
    <Card
      title="Schedule"
      description="Uses your own AI key and counts toward your daily limit. A brief usually costs $0.15–0.30. Only findings you haven't seen before are included."
    >
      <form action={action} className="space-y-5">
        <label className="flex items-center gap-3 text-sm font-medium text-slate-800">
          <input type="checkbox" name="enabled" defaultChecked={schedule.enabled}
            className="h-4 w-4 rounded border-slate-300 text-indigo-600" />
          Send me a brief every week
        </label>
        <div className="flex flex-wrap gap-4">
          <Field label="Day" htmlFor="weekday">
            <Select id="weekday" name="weekday" defaultValue={schedule.weekday} className="w-40">
              {DAYS.map((d, i) => <option key={d} value={i}>{d}</option>)}
            </Select>
          </Field>
          <Field label="Time" htmlFor="hour">
            <Select id="hour" name="hour" defaultValue={schedule.hour} className="w-32">
              {HOURS.map(([h, label]) => <option key={h} value={h}>{label}</option>)}
            </Select>
          </Field>
          <Field label="Time zone" htmlFor="timezone">
            <Select id="timezone" name="timezone" defaultValue={schedule.timezone} className="w-52">
              {zones.map((z) => <option key={z} value={z}>{z.replace("_", " ")}</option>)}
            </Select>
          </Field>
        </div>
        {schedule.last_run_on && (
          <p className="text-sm text-slate-500">Last brief: {schedule.last_run_on}</p>
        )}
        <div className="flex items-center gap-4">
          <SubmitButton>Save</SubmitButton>
          <Notice state={state} />
        </div>
      </form>
    </Card>
  );
}
