"use client";

import { useRouter } from "next/navigation";
import { useActionState, useEffect, useState, useTransition } from "react";

import { connectBot, disconnectBot, getBot, newPairingLink, startTelegramSetup } from "@/app/(app)/actions";
import { Badge, Button, Card, Field, Input, Notice, SubmitButton, cn } from "@/components/ui";
import type { BotInfo } from "@/lib/types";

const COMMANDS = [
  ["/brief", "What changed in your niche this week"],
  ["/competitor name", "Research one competitor"],
  ["/status", "What's running and today's spend"],
  ["/help", "How to use your assistant"],
];
const EXAMPLES = [
  "What's working for coaches in my niche right now?",
  "Is the 75 Hard trend dying?",
  "What are coaches like me charging?",
];

export function Telegram({ bot, oneTap, pairingQr }:
  { bot: BotInfo; oneTap: boolean; pairingQr: string | null }) {
  if (bot?.paired) return <Connected bot={bot} />;
  if (bot) return <Pairing bot={bot} qr={pairingQr} />;
  return oneTap ? <OneTap /> : <PasteToken standalone />;
}

// ---------- not connected: one tap ----------

function OneTap() {
  const router = useRouter();
  const [phase, setPhase] = useState<"idle" | "starting" | "waiting" | "done">("idle");
  const [link, setLink] = useState<string>();
  const [qr, setQr] = useState<string>();
  const [error, setError] = useState<string>();

  async function create() {
    setError(undefined);
    setPhase("starting");
    // open the tab now: browsers block pop-ups opened after an await
    const tab = window.open("", "_blank");
    const result = await startTelegramSetup();
    if (!result.link) {
      tab?.close();
      setError(result.error);
      setPhase("idle");
      return;
    }
    if (tab) tab.location.href = result.link;
    setLink(result.link);
    setQr(result.qr);
    setPhase("waiting");
  }

  // while Telegram is open, check every 3 s whether the bot is ready (up to 15 min)
  useEffect(() => {
    if (phase !== "waiting") return;
    let stop = false;
    const started = Date.now();
    const tick = async () => {
      const next = await getBot();
      if (stop) return;
      if (next?.paired) {
        setPhase("done");
        setTimeout(() => router.refresh(), 1200);
      } else if (Date.now() - started < 15 * 60_000) {
        setTimeout(tick, 3000);
      }
    };
    const first = setTimeout(tick, 3000);
    return () => {
      stop = true;
      clearTimeout(first);
    };
  }, [phase, router]);

  if (phase === "done") {
    return (
      <Card className="text-center">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-emerald-100 text-2xl">✅</div>
        <h2 className="mt-4 text-lg font-semibold text-slate-900">Your assistant is ready!</h2>
        <p className="mt-1 text-sm text-slate-500">Loading it…</p>
      </Card>
    );
  }

  if (phase === "waiting" && link) {
    return (
      <Card>
        <div className="grid gap-8 md:grid-cols-[1fr_auto]">
          <div>
            <div className="flex items-center gap-3">
              <span className="relative flex h-3 w-3">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-sky-400 opacity-75" />
                <span className="relative inline-flex h-3 w-3 rounded-full bg-sky-500" />
              </span>
              <h2 className="text-base font-semibold text-slate-900">Finish in Telegram</h2>
            </div>
            <ol className="mt-5 space-y-4">
              <Step n={1} title="Tap Start" text="Telegram opened our setup bot. Tap Start at the bottom." />
              <Step n={2} title="Tap ✨ Create my assistant" text="Check the name and username, change them if you like, then tap Create." />
              <Step n={3} title="That's it" text="This page updates by itself when your assistant is ready." />
            </ol>
            <div className="mt-6 flex flex-wrap gap-3">
              <a href={link} target="_blank" rel="noopener noreferrer"
                className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-white hover:bg-sky-600">
                <TelegramIcon /> Open Telegram again
              </a>
              <Button variant="ghost" onClick={() => setPhase("idle")}>Cancel</Button>
            </div>
            <p className="mt-4 text-xs text-slate-500">The link works for 30 minutes.</p>
          </div>
          {qr && (
            <div className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="h-40 w-40" dangerouslySetInnerHTML={{ __html: qr }} />
              <p className="mt-3 max-w-40 text-center text-xs text-slate-500">On a computer? Scan with your phone&apos;s camera.</p>
            </div>
          )}
        </div>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <Card>
        <div className="flex items-start gap-4">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-sky-500 text-white shadow-sm">
            <TelegramIcon className="h-6 w-6" />
          </div>
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Your own Telegram assistant</h2>
            <p className="mt-1 text-sm text-slate-600">
              A private bot with your name. Ask about your field from your phone and get answers with sources.
              Setup takes about 20 seconds: no tokens, no copy-paste.
            </p>
          </div>
        </div>
        <div className="mt-6 grid gap-3 sm:grid-cols-3">
          {[["1", "Tap the button", "Telegram opens"], ["2", "Tap Create", "Telegram makes your bot"],
            ["3", "Start asking", "Only you can use it"]].map(([n, t, d]) => (
            <div key={n} className="rounded-xl bg-slate-50 p-4">
              <span className="text-xs font-semibold text-sky-600">STEP {n}</span>
              <p className="mt-1 text-sm font-medium text-slate-900">{t}</p>
              <p className="text-xs text-slate-500">{d}</p>
            </div>
          ))}
        </div>
        <div className="mt-6 flex flex-wrap items-center gap-4">
          <button onClick={create} disabled={phase === "starting"}
            className="inline-flex items-center gap-2 rounded-xl bg-sky-500 px-6 py-3 text-base font-semibold text-white shadow-sm transition hover:bg-sky-600 disabled:bg-sky-300">
            {phase === "starting" ? "Opening Telegram…" : <>✨ Create my assistant</>}
          </button>
          <span className="text-xs text-slate-500">Free. You can delete it any time.</span>
        </div>
        {error && <div className="mt-4"><Notice state={{ error }} /></div>}
      </Card>
      <details className="group rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <summary className="cursor-pointer list-none text-sm font-medium text-slate-700">
          <span className="mr-2 inline-block transition group-open:rotate-90">›</span>
          Already have a bot from @BotFather? Connect it with its token
        </summary>
        <div className="mt-4"><PasteToken /></div>
      </details>
    </div>
  );
}

function Step({ n, title, text }: { n: number; title: string; text: string }) {
  return (
    <li className="flex gap-3">
      <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-sky-100 text-xs font-semibold text-sky-700">{n}</span>
      <div>
        <p className="text-sm font-medium text-slate-900">{title}</p>
        <p className="text-sm text-slate-500">{text}</p>
      </div>
    </li>
  );
}

// ---------- not connected: paste a token ----------

function PasteToken({ standalone = false }: { standalone?: boolean }) {
  const [state, action] = useActionState(connectBot, null);
  const form = (
    <>
      <ol className="mb-5 space-y-2 text-sm text-slate-600">
        <li>1. Open <a href="https://t.me/BotFather" target="_blank" rel="noopener noreferrer" className="font-medium text-sky-600 hover:underline">@BotFather</a> and send <code className="rounded bg-slate-100 px-1">/newbot</code>.</li>
        <li>2. Pick a name (e.g. “Riya&apos;s Assistant”) and a username ending in <code className="rounded bg-slate-100 px-1">bot</code>.</li>
        <li>3. Copy the token it sends you and paste it here.</li>
      </ol>
      <form action={action} className="space-y-4">
        <Field label="Bot token" htmlFor="token" hint="Stored encrypted. Never shown again.">
          <Input id="token" name="token" type="password" required autoComplete="off" placeholder="123456789:AA…" />
        </Field>
        <Notice state={state} />
        <SubmitButton pendingText="Connecting…">Connect bot</SubmitButton>
      </form>
    </>
  );
  return standalone ? (
    <Card title="Connect your bot" description="Your own bot, with your name and photo. Takes 2 minutes.">{form}</Card>
  ) : form;
}

// ---------- pasted, waiting for pairing ----------

function Pairing({ bot, qr }: { bot: NonNullable<BotInfo>; qr: string | null }) {
  const [pending, start] = useTransition();
  return (
    <Card title={`@${bot.username}`} action={<Badge tone="amber">One step left</Badge>}>
      <div className="grid gap-8 md:grid-cols-[1fr_auto]">
        <div className="space-y-4 text-sm text-slate-600">
          <p>Open your bot and tap <b>Start</b>. That connects it to your Telegram account, so it answers only you.</p>
          {bot.pairing_link && (
            <a href={bot.pairing_link} target="_blank" rel="noopener noreferrer"
              className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 font-medium text-white hover:bg-sky-600">
              <TelegramIcon /> Open @{bot.username}
            </a>
          )}
          <p className="text-xs text-slate-500">The link works for 24 hours.</p>
        </div>
        {qr && (
          <div className="flex flex-col items-center rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="h-36 w-36" dangerouslySetInnerHTML={{ __html: qr }} />
            <p className="mt-3 max-w-36 text-center text-xs text-slate-500">Scan with your phone&apos;s camera.</p>
          </div>
        )}
      </div>
      <div className="mt-6 flex gap-3 border-t border-slate-100 pt-4">
        <Button variant="secondary" disabled={pending} onClick={() => start(() => newPairingLink())}>New link</Button>
        <Button variant="ghost" disabled={pending} onClick={() => start(() => disconnectBot())}>Use a different bot</Button>
      </div>
    </Card>
  );
}

// ---------- connected ----------

function Connected({ bot }: { bot: NonNullable<BotInfo> }) {
  const [pending, start] = useTransition();
  const [confirm, setConfirm] = useState(false);
  return (
    <div className="space-y-6">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <div className="flex h-14 w-14 items-center justify-center rounded-full bg-gradient-to-br from-sky-400 to-sky-600 text-xl font-semibold text-white">
              {bot.username.charAt(0).toUpperCase()}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-semibold text-slate-900">@{bot.username}</h2>
                <Badge tone="green">Connected</Badge>
              </div>
              <p className="text-sm text-slate-500">Private: answers only you.</p>
            </div>
          </div>
          <a href={`https://t.me/${bot.username}`} target="_blank" rel="noopener noreferrer"
            className="inline-flex items-center gap-2 rounded-lg bg-sky-500 px-4 py-2 text-sm font-medium text-white hover:bg-sky-600">
            <TelegramIcon /> Open in Telegram
          </a>
        </div>
      </Card>

      <div className="grid gap-6 md:grid-cols-2">
        <Card title="Try asking">
          <ul className="space-y-2">
            {EXAMPLES.map((e) => (
              <li key={e} className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-700">“{e}”</li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">Answers take 1–3 minutes and cost about $0.10–0.30 on your key.</p>
        </Card>
        <Card title="Commands">
          <dl className="space-y-2 text-sm">
            {COMMANDS.map(([c, d]) => (
              <div key={c} className="flex gap-3">
                <dt className="w-32 shrink-0 font-mono text-xs leading-5 text-sky-700">{c}</dt>
                <dd className="text-slate-600">{d}</dd>
              </div>
            ))}
          </dl>
        </Card>
      </div>

      <Card title="Manage">
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="secondary" disabled={pending} onClick={() => start(() => newPairingLink())}>
            Use a different Telegram account
          </Button>
          {confirm ? (
            <span className="flex items-center gap-2 text-sm">
              <span className="text-slate-600">Disconnect @{bot.username}?</span>
              <Button variant="danger" disabled={pending} onClick={() => start(() => disconnectBot())}>Yes, disconnect</Button>
              <Button variant="ghost" onClick={() => setConfirm(false)}>Cancel</Button>
            </span>
          ) : (
            <Button variant="ghost" disabled={pending} onClick={() => setConfirm(true)}>Disconnect</Button>
          )}
        </div>
        <p className={cn("mt-3 text-xs text-slate-500")}>
          Disconnecting stops the bot from answering. To delete the bot itself, send /deletebot to @BotFather.
        </p>
      </Card>
    </div>
  );
}

function TelegramIcon({ className = "h-4 w-4" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className={className}>
      <path d="M21.94 4.3a1.5 1.5 0 0 0-2.04-1.1L2.9 10.02a1.2 1.2 0 0 0 .07 2.25l4.3 1.43 1.62 5.1a1 1 0 0 0 1.66.4l2.4-2.33 4.36 3.2a1.5 1.5 0 0 0 2.36-.9l2.27-14.87ZM9.9 14.37l-.5 3.32-1.1-3.73 9.53-6.03-7.93 6.44Z" />
    </svg>
  );
}
