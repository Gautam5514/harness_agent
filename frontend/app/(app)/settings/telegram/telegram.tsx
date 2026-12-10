"use client";

import { useActionState, useTransition } from "react";

import { connectBot, disconnectBot, newPairingLink } from "@/app/(app)/actions";
import { Badge, Button, Card, Field, Input, Notice, SubmitButton } from "@/components/ui";
import type { BotInfo } from "@/lib/types";

export function Telegram({ bot }: { bot: BotInfo }) {
  const [state, action] = useActionState(connectBot, null);
  const [pending, start] = useTransition();

  if (bot) {
    return (
      <Card
        title={`@${bot.username}`}
        action={<Badge tone={bot.paired ? "green" : "amber"}>{bot.paired ? "Connected" : "Waiting for you"}</Badge>}
      >
        {bot.paired ? (
          <p className="text-sm text-slate-600">
            Your bot answers only you. Open Telegram and ask it anything, or send <code>/help</code>.
          </p>
        ) : (
          <div className="space-y-3 text-sm text-slate-600">
            <p>Last step: open this link on your phone and tap <b>Start</b>. It pairs the bot with your Telegram account.</p>
            {bot.pairing_link && (
              <a href={bot.pairing_link} target="_blank" rel="noopener noreferrer"
                className="inline-flex rounded-lg bg-indigo-600 px-4 py-2 font-medium text-white hover:bg-indigo-500">
                Open Telegram and pair
              </a>
            )}
            <p className="text-xs text-slate-500">The link works for 24 hours.</p>
          </div>
        )}
        <div className="mt-6 flex gap-3 border-t border-slate-100 pt-4">
          <Button variant="secondary" disabled={pending} onClick={() => start(() => newPairingLink())}>
            {bot.paired ? "Pair a different account" : "New pairing link"}
          </Button>
          <Button variant="ghost" disabled={pending} onClick={() => start(() => disconnectBot())}>Disconnect bot</Button>
        </div>
      </Card>
    );
  }

  return (
    <Card title="Connect your bot" description="Your own bot, with your name and photo. Takes 2 minutes.">
      <ol className="mb-6 list-decimal space-y-1 pl-5 text-sm text-slate-600">
        <li>Open <a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer" className="text-indigo-600 hover:underline">@BotFather</a> in Telegram and send <code>/newbot</code>.</li>
        <li>Pick a name (e.g. “Riya&apos;s Assistant”) and a username ending in <code>bot</code>.</li>
        <li>Copy the token it gives you and paste it below.</li>
      </ol>
      <form action={action} className="space-y-4">
        <Field label="Bot token" htmlFor="token">
          <Input id="token" name="token" type="password" required autoComplete="off" placeholder="123456789:AA…" />
        </Field>
        <Notice state={state} />
        <SubmitButton pendingText="Connecting…">Connect bot</SubmitButton>
      </form>
    </Card>
  );
}
