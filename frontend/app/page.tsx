import Link from "next/link";
import { Suspense } from "react";

import { getSession } from "@/lib/auth/server";

async function Actions() {
  const { data: session } = await getSession();
  if (session?.user) {
    return (
      <Link href="/dashboard" className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500">
        Open your dashboard
      </Link>
    );
  }
  return (
    <div className="flex gap-3">
      <Link href="/auth/sign-up" className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500">
        Get started
      </Link>
      <Link href="/auth/sign-in" className="rounded-lg px-5 py-2.5 text-sm font-medium text-slate-700 ring-1 ring-slate-300 hover:bg-white">
        Sign in
      </Link>
    </div>
  );
}

const STEPS = [
  ["Tell us about your business", "Niche, clients, offers and competitors. Takes 5 minutes."],
  ["Add your own AI key", "You pay your AI provider directly. A typical month costs $3–8."],
  ["Ask from Telegram", "“What's changing in my niche?” Get a sourced answer in minutes."],
];

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center px-6 py-16">
      <p className="text-sm font-semibold text-indigo-600">For fitness, education and business coaches</p>
      <h1 className="mt-3 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">
        Your research analyst, on your phone, who knows your business.
      </h1>
      <p className="mt-5 text-lg text-slate-600">
        Ask one question in Telegram. Harness searches the web, reads the sources and tells you what&apos;s
        working, what&apos;s fading and what to do next. Every claim comes with a link.
      </p>
      <div className="mt-8">
        <Suspense fallback={<div className="h-10" />}>
          <Actions />
        </Suspense>
      </div>
      <ol className="mt-14 grid gap-6 sm:grid-cols-3">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="rounded-xl border border-slate-200 bg-white p-5">
            <span className="text-sm font-semibold text-indigo-600">{i + 1}</span>
            <h2 className="mt-2 font-medium text-slate-900">{title}</h2>
            <p className="mt-1 text-sm text-slate-500">{text}</p>
          </li>
        ))}
      </ol>
      <footer className="mt-16 flex gap-5 text-sm text-slate-500">
        <Link href="/costs" className="hover:text-slate-800">How costs work</Link>
        <Link href="/terms" className="hover:text-slate-800">Terms</Link>
        <Link href="/privacy" className="hover:text-slate-800">Privacy</Link>
      </footer>
    </main>
  );
}
