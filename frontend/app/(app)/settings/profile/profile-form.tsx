"use client";

import { useActionState } from "react";

import { saveProfile } from "@/app/(app)/actions";
import { Card, Field, Input, Notice, SubmitButton, Textarea } from "@/components/ui";
import type { Profile } from "@/lib/types";

const list = (v?: string[]) => (v ?? []).join("\n");

export function ProfileForm({ profile }: { profile: Profile | null }) {
  const [state, action] = useActionState(saveProfile, null);
  const p = profile;
  return (
    <form action={action} className="space-y-6">
      <Card title="Your business" description="The assistant reads this before every piece of research.">
        <div className="space-y-4">
          <Field label="Niche *" htmlFor="niche" hint="Who you help and how, in one line.">
            <Input id="niche" name="niche" required minLength={3} maxLength={300} defaultValue={p?.niche}
              placeholder="Online fat-loss coaching for working women in India" />
          </Field>
          <Field label="Your clients" htmlFor="audience" hint="Who they are and what they pay.">
            <Textarea id="audience" name="audience" maxLength={500} defaultValue={p?.audience}
              placeholder="Women aged 25–40 in metro cities with desk jobs; pay ₹3,000–₹15,000" />
          </Field>
          <Field label="Your offers" htmlFor="offers" hint="One per line, with price.">
            <Textarea id="offers" name="offers" defaultValue={list(p?.offers)}
              placeholder={"12-week program with weekly calls, ₹12,000\nMonthly WhatsApp check-ins, ₹2,500"} />
          </Field>
          <Field label="Website" htmlFor="website">
            <Input id="website" name="website" type="url" maxLength={300} defaultValue={p?.website} placeholder="https://" />
          </Field>
        </div>
      </Card>
      <Card title="Your market">
        <div className="space-y-4">
          <Field label="Competitors" htmlFor="competitors" hint="Names or websites, one per line.">
            <Textarea id="competitors" name="competitors" defaultValue={list(p?.competitors)} placeholder={"Fittr\nfitwithriya.com"} />
          </Field>
          <Field label="Where you get clients" htmlFor="channels" hint="One per line.">
            <Textarea id="channels" name="channels" defaultValue={list(p?.channels)} placeholder={"Instagram reels\nReferrals"} />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Region" htmlFor="region">
              <Input id="region" name="region" maxLength={120} defaultValue={p?.region} placeholder="India" />
            </Field>
            <Field label="Answer language" htmlFor="language">
              <Input id="language" name="language" maxLength={60} defaultValue={p?.language ?? "English"} />
            </Field>
          </div>
        </div>
      </Card>
      <Card title="Focus">
        <div className="space-y-4">
          <Field label="Topics you care about" htmlFor="topics_include" hint="One per line.">
            <Textarea id="topics_include" name="topics_include" defaultValue={list(p?.topics_include)}
              placeholder={"Instagram algorithm\nPricing of online programs"} />
          </Field>
          <Field label="Topics to ignore" htmlFor="topics_exclude" hint="One per line.">
            <Textarea id="topics_exclude" name="topics_exclude" defaultValue={list(p?.topics_exclude)} />
          </Field>
          <Field label="Tone of answers" htmlFor="tone">
            <Input id="tone" name="tone" maxLength={200} defaultValue={p?.tone} placeholder="Simple, practical, no jargon" />
          </Field>
        </div>
      </Card>
      <div className="flex items-center gap-4">
        <SubmitButton>Save profile</SubmitButton>
        <Notice state={state} />
      </div>
    </form>
  );
}
