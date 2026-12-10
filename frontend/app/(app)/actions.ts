"use server";

import { refresh } from "next/cache";
import { redirect } from "next/navigation";

import { auth } from "@/lib/auth/server";
import { attempt, backend } from "@/lib/backend";
import { qrSvg } from "@/lib/qr";
import type { ActionState, BotInfo, Job, JobKind, Provider, SetupStart } from "@/lib/types";

// Every mutation goes through the backend API; nothing writes to the database here.

const text = (form: FormData, name: string) => String(form.get(name) ?? "").trim();
// One item per line. Not commas: offers contain prices like "₹2,500".
const lines = (form: FormData, name: string) =>
  text(form, name).split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 20);

const PROVIDERS: Provider[] = ["anthropic", "openai", "groq", "gemini"];

// ---------- profile ----------

export async function saveProfile(_: ActionState, form: FormData): Promise<ActionState> {
  const { error } = await attempt(() =>
    backend("/api/profile", {
      method: "PUT",
      body: {
        niche: text(form, "niche"),
        audience: text(form, "audience"),
        offers: lines(form, "offers"),
        competitors: lines(form, "competitors"),
        channels: lines(form, "channels"),
        region: text(form, "region"),
        language: text(form, "language") || "English",
        topics_include: lines(form, "topics_include"),
        topics_exclude: lines(form, "topics_exclude"),
        tone: text(form, "tone"),
        website: text(form, "website"),
      },
    }),
  );
  if (error) return { error };
  refresh();
  return { ok: true, message: "Profile saved." };
}

// ---------- API keys ----------

export async function saveKey(_: ActionState, form: FormData): Promise<ActionState> {
  const provider = text(form, "provider") as Provider;
  const key = text(form, "key");
  if (!PROVIDERS.includes(provider)) return { error: "Choose a provider." };
  if (key.length < 16) return { error: "Paste the full API key." };
  const { data, error } = await attempt(() =>
    backend<{ message: string }>(`/api/keys/${provider}`, { method: "PUT", body: { key } }),
  );
  if (error) return { error };
  refresh();
  return { ok: true, message: data?.message ?? "Key saved." };
}

export async function removeKey(provider: Provider) {
  if (!PROVIDERS.includes(provider)) return;
  await backend(`/api/keys/${provider}`, { method: "DELETE" });
  refresh();
}

// ---------- Telegram ----------

export async function connectBot(_: ActionState, form: FormData): Promise<ActionState> {
  const token = text(form, "token");
  if (!token) return { error: "Paste the token from @BotFather." };
  const { error } = await attempt(() => backend<BotInfo>("/api/bot", { method: "POST", body: { token } }));
  if (error) return { error };
  refresh();
  return { ok: true, message: "Bot connected. Now tap the link below to pair it with your Telegram." };
}

export async function startTelegramSetup(): Promise<SetupStart> {
  const { data, error } = await attempt(() =>
    backend<{ link: string; setup_bot: string }>("/api/bot/setup", { method: "POST" }),
  );
  if (error || !data) return { error: error ?? "Couldn't start the setup. Try again." };
  return { link: data.link, qr: await qrSvg(data.link) };
}

export async function getBot(): Promise<BotInfo> {
  const { data } = await attempt(() => backend<BotInfo>("/api/bot"));
  return data ?? null;
}

export async function newPairingLink() {
  await backend("/api/bot/pairing", { method: "POST" });
  refresh();
}

export async function disconnectBot() {
  await backend("/api/bot", { method: "DELETE" });
  refresh();
}

// ---------- account ----------

export async function saveLimit(_: ActionState, form: FormData): Promise<ActionState> {
  const value = Number(text(form, "daily_limit_usd"));
  if (!Number.isFinite(value) || value < 0 || value > 100)
    return { error: "Enter an amount between 0 and 100." };
  const { error } = await attempt(() =>
    backend("/api/limits", { method: "PUT", body: { daily_limit_usd: value } }),
  );
  if (error) return { error };
  refresh();
  return { ok: true, message: "Daily limit saved." };
}

export async function deleteAccount(_: ActionState, form: FormData): Promise<ActionState> {
  if (text(form, "confirm") !== "DELETE") return { error: 'Type DELETE to confirm.' };
  const { error } = await attempt(() => backend("/api/me", { method: "DELETE" }));
  if (error) return { error };
  await auth.signOut();
  redirect("/");
}

// ---------- weekly brief ----------

export async function saveSchedule(_: ActionState, form: FormData): Promise<ActionState> {
  const weekday = Number(text(form, "weekday"));
  const hour = Number(text(form, "hour"));
  const timezone = text(form, "timezone");
  if (!(weekday >= 0 && weekday <= 6 && hour >= 0 && hour <= 23 && timezone))
    return { error: "Pick a day, an hour and a time zone." };
  const enabled = form.get("enabled") === "on";
  const { error } = await attempt(() =>
    backend("/api/schedule", { method: "PUT", body: { enabled, weekday, hour, days: 7, timezone } }),
  );
  if (error) return { error };
  refresh();
  return { ok: true, message: enabled ? "Weekly brief is on." : "Weekly brief is off." };
}

// ---------- research ----------

export async function askResearch(
  _: (ActionState & { jobId?: number }) | null,
  form: FormData,
): Promise<ActionState & { jobId?: number }> {
  const kind = text(form, "kind") as JobKind;
  const body =
    kind === "brief" ? { kind, days: Number(text(form, "days")) || 7 }
    : kind === "competitor" ? { kind, target: text(form, "target") }
    : { kind: "question", text: text(form, "text") };
  const { data, error } = await attempt(() =>
    backend<{ job_id: number }>("/api/jobs", { method: "POST", body }),
  );
  if (error) return { error };
  return { ok: true, jobId: data!.job_id };
}

export async function getJob(jobId: number): Promise<Job | null> {
  if (!Number.isInteger(jobId) || jobId <= 0) return null;
  const { data } = await attempt(() => backend<Job>(`/api/jobs/${jobId}`));
  return data ?? null;
}

export async function setFeedback(findingId: number, feedback: "useful" | "wrong" | null) {
  await backend(`/api/findings/${findingId}/feedback`, { method: "PUT", body: { feedback } });
  refresh();
}
