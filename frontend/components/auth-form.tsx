"use client";

import Link from "next/link";
import { useActionState } from "react";

import { Field, Input, Notice, SubmitButton } from "@/components/ui";
import type { ActionState } from "@/lib/types";

type Mode = "sign-in" | "sign-up";

export function AuthForm({ mode, action }: {
  mode: Mode;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [state, formAction] = useActionState(action, null);
  const signUp = mode === "sign-up";

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4">
      <div className="w-full max-w-sm">
        <Link href="/" className="mb-8 block text-center text-lg font-semibold text-slate-900">
          Harness
        </Link>
        <div className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm">
          <h1 className="text-xl font-semibold text-slate-900">
            {signUp ? "Create your account" : "Welcome back"}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            {signUp ? "Your research assistant, set up in 10 minutes." : "Sign in to your dashboard."}
          </p>
          <form action={formAction} className="mt-6 flex flex-col gap-4">
            {signUp && (
              <Field label="Name" htmlFor="name">
                <Input id="name" name="name" autoComplete="name" required placeholder="Riya Sharma" />
              </Field>
            )}
            <Field label="Email" htmlFor="email">
              <Input id="email" name="email" type="email" autoComplete="email" required placeholder="you@example.com"
                key={state?.email} defaultValue={state?.email} />
            </Field>
            <Field label="Password" htmlFor="password" hint={signUp ? "At least 8 characters." : undefined}>
              <Input id="password" name="password" type="password" required minLength={signUp ? 8 : undefined}
                autoComplete={signUp ? "new-password" : "current-password"} />
            </Field>
            <Notice state={state} />
            <SubmitButton pendingText={signUp ? "Creating account…" : "Signing in…"} className="w-full">
              {signUp ? "Create account" : "Sign in"}
            </SubmitButton>
          </form>
          {signUp && (
            <p className="mt-4 text-center text-xs text-slate-500">
              By creating an account you agree to the{" "}
              <Link href="/terms" className="underline">Terms</Link> and{" "}
              <Link href="/privacy" className="underline">Privacy policy</Link>.
            </p>
          )}
        </div>
        <p className="mt-6 text-center text-sm text-slate-500">
          {signUp ? "Already have an account? " : "New here? "}
          <Link href={signUp ? "/auth/sign-in" : "/auth/sign-up"} className="font-medium text-indigo-600 hover:underline">
            {signUp ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </div>
    </div>
  );
}
