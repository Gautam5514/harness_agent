import "server-only";

import { redirect } from "next/navigation";

import { auth, requestTime } from "@/lib/auth/server";

/**
 * The only way the frontend talks to the backend (FastAPI).
 *
 * Runs on the Next.js server: it gets the signed-in coach's JWT from Neon Auth and
 * sends it as a Bearer token. The browser never sees the backend URL or the token,
 * so the backend needs no CORS and can stay private.
 */

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

export class BackendError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type TokenResult = { data: { token?: string } | null; error: unknown };

// auth.token() mints a short-lived (15 min) JWT for the signed-in user. The SDK's
// type declarations leave it as `unknown`, so it is typed here and checked at runtime.
async function token(): Promise<string> {
  await requestTime();
  const { data, error } = await (auth as unknown as { token: () => Promise<TokenResult> }).token();
  if (error || typeof data?.token !== "string") redirect("/auth/sign-in");
  return data.token;
}

export async function backend<T>(
  path: string,
  init: { method?: string; body?: unknown } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BACKEND_URL}${path}`, {
      method: init.method ?? "GET",
      headers: {
        Authorization: `Bearer ${await token()}`,
        ...(init.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new BackendError(503, "The server is not reachable. Please try again in a moment.");
  }
  if (response.status === 401) redirect("/auth/sign-in");
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    throw new BackendError(response.status, readable(data) ?? `Request failed (${response.status}).`);
  }
  return data as T;
}

/** FastAPI errors: {"detail": "..."} or {"detail": [{"msg": "...", "loc": [...]}]} */
function readable(data: unknown): string | undefined {
  const detail = (data as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    const first = detail[0] as { msg?: string; loc?: unknown[] };
    const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : "";
    return field ? `${String(field)}: ${first.msg}` : first.msg;
  }
  return undefined;
}

/** Run a backend call inside a server action and turn errors into form messages. */
export async function attempt<T>(fn: () => Promise<T>): Promise<{ data?: T; error?: string }> {
  try {
    return { data: await fn() };
  } catch (error) {
    if (error instanceof BackendError) return { error: error.message };
    throw error; // redirect() and real bugs propagate
  }
}
