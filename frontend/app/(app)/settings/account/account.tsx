"use client";

import { useActionState } from "react";

import { deleteAccount, saveLimit } from "@/app/(app)/actions";
import { Card, Field, Input, Notice, SubmitButton } from "@/components/ui";
import type { Me } from "@/lib/types";

export function Account({ me }: { me: Me }) {
  const [limitState, limitAction] = useActionState(saveLimit, null);
  const [deleteState, deleteAction] = useActionState(deleteAccount, null);
  return (
    <div className="space-y-6">
      <Card title="Account">
        <dl className="grid grid-cols-3 gap-2 text-sm">
          <dt className="text-slate-500">Email</dt><dd className="col-span-2">{me.email}</dd>
          <dt className="text-slate-500">Plan</dt><dd className="col-span-2 capitalize">{me.plan}</dd>
        </dl>
      </Card>
      <Card title="Daily spend limit" description="Research stops for the day once this much has been spent on your key.">
        <form action={limitAction} className="flex flex-wrap items-end gap-4">
          <Field label="US dollars per day" htmlFor="daily_limit_usd">
            <Input id="daily_limit_usd" name="daily_limit_usd" type="number" min={0} max={100} step="0.5"
              defaultValue={me.daily_limit_usd} className="w-32" />
          </Field>
          <SubmitButton>Save</SubmitButton>
          <Notice state={limitState} />
        </form>
      </Card>
      <Card title="Delete account" description="Removes your profile, keys, bot, reports and files. This can't be undone.">
        <form action={deleteAction} className="flex flex-wrap items-end gap-4">
          <Field label="Type DELETE to confirm" htmlFor="confirm">
            <Input id="confirm" name="confirm" autoComplete="off" className="w-40" />
          </Field>
          <SubmitButton variant="danger" pendingText="Deleting…">Delete everything</SubmitButton>
          <Notice state={deleteState} />
        </form>
      </Card>
    </div>
  );
}
