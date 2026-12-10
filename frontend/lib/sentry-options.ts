// Shared Sentry settings for the browser, Node and edge runtimes.
// Off when NEXT_PUBLIC_SENTRY_DSN is empty. Never sends coach content or secrets:
// no headers, cookies, bodies, query strings or user info, and anything shaped like
// an API key, bot token or JWT is masked in every event, span, log and breadcrumb.
import type { BrowserOptions } from "@sentry/nextjs";

const SECRET =
  /sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_-]{20,}|\d{5,15}:[A-Za-z0-9_-]{30,64}|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+/g;

export function mask<T>(value: T): T {
  if (typeof value === "string") return value.replace(SECRET, "[hidden]") as T;
  if (Array.isArray(value)) return value.map(mask) as T;
  if (value && typeof value === "object") {
    const out: Record<string, unknown> = {};
    for (const [k, v] of Object.entries(value)) out[k] = mask(v);
    return out as T;
  }
  return value;
}

export const production = process.env.NODE_ENV === "production";

export const common = {
  dsn: process.env.NEXT_PUBLIC_SENTRY_DSN,
  enabled: Boolean(process.env.NEXT_PUBLIC_SENTRY_DSN),
  environment: process.env.NEXT_PUBLIC_SENTRY_ENV || (production ? "production" : "development"),
  // every trace locally (to check the setup), 10% in production
  tracesSampleRate: production ? 0.1 : 1.0,
  dataCollection: {
    userInfo: false,
    cookies: false,
    httpHeaders: false,
    httpBodies: [],
    urlQueryParams: false,
    genAI: { inputs: false, outputs: false },
  },
  beforeSend: (event) => {
    delete event.request?.cookies;
    delete event.request?.headers;
    delete event.request?.data;
    return mask(event);
  },
  beforeSendTransaction: (event) => mask(event),
  beforeBreadcrumb: (crumb) => mask(crumb),
  beforeSendLog: (log) => mask(log),
} satisfies Partial<BrowserOptions>;
