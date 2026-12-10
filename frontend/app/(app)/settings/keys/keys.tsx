"use client";

import { useActionState, useTransition } from "react";

import { removeKey, saveKey } from "@/app/(app)/actions";
import { Badge, Button, Card, Field, Input, Notice, Select, SubmitButton } from "@/components/ui";
import type { KeyHint, Provider } from "@/lib/types";

const NAMES: Record<Provider, string> = {
  anthropic: "Anthropic (Claude), recommended",
  openai: "OpenAI",
  groq: "Groq",
  gemini: "Google Gemini",
};
const CONSOLE: Record<Provider, string> = {
  anthropic: "https://console.anthropic.com/settings/keys",
  openai: "https://platform.openai.com/api-keys",
  groq: "https://console.groq.com/keys",
  gemini: "https://aistudio.google.com/apikey",
};

export function Keys({ keys }: { keys: KeyHint[] }) {
  const [state, action] = useActionState(saveKey, null);
  const [pending, start] = useTransition();

  return (
    <div className="space-y-6">
      <Card title="Your keys" description="Stored encrypted. We only ever show the first and last characters.">
        {keys.length === 0 ? (
          <p className="text-sm text-slate-500">No keys yet. Add one below. Anthropic is required for web research.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {keys.map((k) => (
              <li key={k.provider} className="flex items-center justify-between py-3">
                <div>
                  <p className="text-sm font-medium">{NAMES[k.provider]}</p>
                  <p className="font-mono text-xs text-slate-500">{k.hint}</p>
                </div>
                <div className="flex items-center gap-3">
                  <Badge tone={k.status === "ok" ? "green" : k.status === "rejected" ? "red" : "amber"}>
                    {k.status === "ok" ? "Working" : k.status === "rejected" ? "Rejected" : "Not checked"}
                  </Badge>
                  <Button variant="ghost" disabled={pending} onClick={() => start(() => removeKey(k.provider))}>Remove</Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>
      <Card title="Add or replace a key" description="You pay your AI provider directly. Tip: set a monthly spend limit in their console too.">
        <form action={action} className="space-y-4">
          <Field label="Provider" htmlFor="provider">
            <Select id="provider" name="provider" defaultValue="anthropic">
              {(Object.keys(NAMES) as Provider[]).map((p) => <option key={p} value={p}>{NAMES[p]}</option>)}
            </Select>
          </Field>
          <Field label="API key" htmlFor="key" hint="We test it with a free request before saving.">
            <Input id="key" name="key" type="password" required minLength={16} autoComplete="off" placeholder="sk-ant-…" />
          </Field>
          <p className="text-xs text-slate-500">
            Get a key: {(Object.keys(CONSOLE) as Provider[]).map((p, i) => (
              <span key={p}>{i > 0 && " · "}<a href={CONSOLE[p]} target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">{p}</a></span>
            ))}
          </p>
          <Notice state={state} />
          <SubmitButton pendingText="Checking key…">Save key</SubmitButton>
        </form>
      </Card>
    </div>
  );
}
