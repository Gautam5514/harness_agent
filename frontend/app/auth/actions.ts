"use server";

import { redirect } from "next/navigation";

import { auth } from "@/lib/auth/server";
import type { ActionState } from "@/lib/types";

// Email + password for now. Google sign-in comes later (auth.signIn.social).

function text(form: FormData, name: string) {
  return String(form.get(name) ?? "").trim();
}

export async function signUp(_: ActionState, form: FormData): Promise<ActionState> {
  const name = text(form, "name");
  const email = text(form, "email");
  const password = String(form.get("password") ?? "");
  if (!name || !email) return { error: "Enter your name and email.", email };
  if (password.length < 8) return { error: "Use at least 8 characters for your password.", email };

  const { error } = await auth.signUp.email({ name, email, password });
  if (error) {
    if (error.code === "user_already_exists" || /exist/i.test(error.message ?? ""))
      return { error: "An account with this email already exists. Sign in instead.", email };
    return { error: error.message || "Couldn't create your account. Please try again.", email };
  }
  redirect("/dashboard");
}

export async function signIn(_: ActionState, form: FormData): Promise<ActionState> {
  const email = text(form, "email");
  const { error } = await auth.signIn.email({ email, password: String(form.get("password") ?? "") });
  if (error) {
    // keep the email in the form; only the password has to be typed again
    if (error.code === "invalid_credentials") return { error: "Wrong email or password.", email };
    return { error: error.message || "Couldn't sign you in. Please try again.", email };
  }
  redirect("/dashboard");
}

export async function signOut() {
  await auth.signOut();
  redirect("/auth/sign-in");
}
