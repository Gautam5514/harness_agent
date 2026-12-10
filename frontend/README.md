# Harness frontend (Next.js dashboard)

The coach-facing web app. It holds **no business logic and no database access**:
every read and write goes to the backend API (`../backend`) through `lib/backend.ts`.

```
app/
  page.tsx                 landing page (public)
  auth/                    sign-in, sign-up pages + server actions (Neon Auth, email/password)
  api/auth/[...path]/      Neon Auth proxy route
  (app)/                   signed-in area: sidebar layout
    actions.ts             all server actions -> backend API
    dashboard/             setup checklist, spend, recent reports
    ask/                   start research, live job status
    reports/, reports/[id] report list and detail (findings, sources, feedback)
    settings/profile|keys|telegram|brief|account
  (legal)/terms, privacy, costs   public pages; company name and email from LEGAL_ENTITY_NAME, SUPPORT_EMAIL
components/                ui.tsx (buttons, cards, inputs), nav, auth form
lib/
  auth/server.ts           createNeonAuth instance (+ getSession helper)
  backend.ts               server-only fetch to the backend with the coach's JWT
  types.ts, format.ts
proxy.ts                   protects every page except / and /auth/*
e2e/flow.cjs               browser test of the whole coach journey
```

## How a request flows

1. Browser → Next.js server. The page or server action runs on the server.
2. The Next.js server calls `auth.token()` to get a 15-minute Neon Auth JWT for the coach.
3. It calls the backend with `Authorization: Bearer <jwt>`. The backend verifies the JWT and answers.

The browser never sees the backend URL or the token, so the backend needs no CORS.

## Run

```bash
cp .env.example .env.local     # fill NEON_AUTH_BASE_URL and a cookie secret
npm install
npm run dev                    # http://localhost:3000 (backend must run on BACKEND_URL)
npm run build && npm run start # production build
```

Next.js 16 with Cache Components: anything that reads the session or calls the
backend sits inside `<Suspense>`, and goes through `requestTime()` first
(`lib/auth/server.ts`).

Later: Google sign-in (`auth.signIn.social({ provider: "google" })`), once enabled in Neon Auth.

## Monitoring (Sentry)

Project `harness-frontend` in org `repairshop`. Setup lives in four files:
- `instrumentation-client.ts`: the browser
- `sentry.server.config.ts` and `sentry.edge.config.ts`: the Next server
- `lib/sentry-options.ts`: settings shared by all three

What it records:
- Errors from the browser, Server Components, Server Actions and the proxy.
- Traces: 100% locally, 10% in production.
- Session Replay, only for sessions that hit an error, with all text, inputs and images hidden.
- No headers, cookies, bodies, query strings or user info.

Set `NEXT_PUBLIC_SENTRY_DSN`. For readable production stack traces, also set `SENTRY_AUTH_TOKEN` at build time (Vercel env), and never commit it.
