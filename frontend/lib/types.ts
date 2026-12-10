// Shapes returned by the backend API (backend/harness/api.py).

export type Me = {
  id: string;
  email: string;
  name: string;
  plan: string;
  daily_limit_usd: number;
  spent_today_usd: number;
  setup: { profile: boolean; api_key: boolean; telegram: boolean };
};

export type Profile = {
  niche: string;
  audience: string;
  offers: string[];
  competitors: string[];
  channels: string[];
  region: string;
  language: string;
  topics_include: string[];
  topics_exclude: string[];
  tone: string;
  website: string;
};

export type Provider = "anthropic" | "openai" | "groq" | "gemini";

export type KeyHint = {
  provider: Provider;
  hint: string;
  status: "ok" | "unchecked" | "rejected";
  checked_at: string | null;
};

export type BotInfo = {
  username: string;
  status: string;
  paired: boolean;
  pairing_link: string | null;
  managed: boolean;
} | null;

export type SetupStart = { link?: string; qr?: string; error?: string };

export type JobKind = "question" | "brief" | "competitor";

export type Job = {
  id: number;
  kind: JobKind;
  status: "queued" | "running" | "done" | "failed";
  cost_usd: string | number;
  message: string;
  created_at: string;
  finished_at: string | null;
  report_id: number | null;
};

export type ReportSummary = {
  id: number;
  kind: JobKind;
  title: string;
  summary: string;
  actions: string[];
  cost_usd: string | number;
  file_key: string | null;
  created_at: string;
};

export type Finding = {
  id: number;
  kind: "trend" | "opportunity" | "threat" | "new" | "competitor" | "idea";
  title: string;
  detail: string;
  why_it_matters: string;
  source_url: string;
  source_date: string;
  confidence: "high" | "medium" | "low";
  feedback: "useful" | "wrong" | null;
};

export type Report = ReportSummary & { findings: Finding[]; download_url: string | null };

// What every server action returns to its form.
export type Schedule = {
  enabled: boolean;
  weekday: number; // 0 = Monday
  hour: number;
  days: number;
  timezone: string;
  last_run_on: string | null;
};

export type ActionState = { ok?: boolean; error?: string; message?: string; email?: string } | null;
