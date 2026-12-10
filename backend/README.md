# Harness for coaches: backend

The research engine for the SaaS version, separate from the personal agent in
`../personal/`. See [../docs/SAAS_PLAN.md](../docs/SAAS_PLAN.md) for the full plan.

Nothing here reads `.env`, `config.toml` or global state. Every job is given one
coach's profile, keys and limits, so many coaches can share one server safely.

## Layout

```
harness/
  engine/       research engine, no storage, no globals
    context.py    Keys (never printed), Settings, Usage (spend cap), Context
    llm.py        Claude calls with the coach's key; fallback to other providers
    providers.py  OpenAI, Groq, Gemini (keys from Context, not env)
    search.py     research(): web search + fetch -> items matching a schema
    schema.py     schema helpers, clean_items() repairs model output
  profile.py    CoachProfile: what the agent knows about the coach
  tasks/        question, brief, competitor -> Report
    findings.py   the finding shape, dedupe ("only what's new"), markdown
  storage/      Storage interface + MemoryStorage (Postgres comes in Phase 1)
  runner.py     run_job(): limits, one job per coach, storage, clear errors
  __main__.py   local CLI for trial runs
examples/fitness_coach.toml
tests/test_engine.py
```

## Phase 1: database and file storage (Neon)

The app runs on Neon project `dry-river-65771206` (aws-us-east-2):

- **Postgres 18:**
  - coaches, profiles, encrypted API keys, bots, jobs, reports, findings and schedules
  - schema in `harness/db/migrations/`
  - the jobs table is also the work queue (`FOR UPDATE SKIP LOCKED`), so there's no Redis
  - a unique index allows only one running job per coach
- **Object Storage:**
  - private bucket `assets`, declared in `neon.ts`
  - report copies are stored at `coaches/<coach_id>/reports/<id>.md` and shared through presigned links

Files and env:

| File | What | In git? |
|---|---|---|
| `neon.ts` | Neon services (bucket, branch policy) | yes |
| `.neon` | which project and branch this folder uses | no |
| `.env.local` | `DATABASE_URL`, `AWS_*`, pulled by `neon deploy` / `neon checkout` | no |
| `secrets.env` | `HARNESS_MASTER_KEYS` encrypts coach API keys. **Back it up**: if you lose it, stored keys can't be decrypted. | no |

Setup:

```bash
cd backend
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
neon checkout dev --create        # work on a dev branch, never production
.venv/bin/python -m harness.db migrate
.venv/bin/python -m harness.worker   # runs queued jobs
```

Tests on the dev branch (real Postgres and bucket, fake AI, no cost):

```bash
HARNESS_TEST_DB=1 PYTHONPATH=tests .venv/bin/python -m unittest tests.test_postgres -v
```

These tests cover:

- keys are stored encrypted and bound to their coach (a copied ciphertext won't decrypt)
- master-key rotation
- one running job per coach, enforced by the database
- parallel workers never claim the same job
- stuck jobs are requeued, then marked failed
- full run: report, findings, bucket file and spend are all saved
- coach isolation
- deleting a coach removes their rows and files
- file paths can't escape the coach's folder

## Phase 1: API and Telegram

```bash
.venv/bin/uvicorn harness.api:app --port 8000   # API + Telegram webhook
.venv/bin/python -m harness.worker              # runs research jobs, sends results to Telegram
```

**Sign-in:** Neon Auth (Managed Better Auth, `auth: true` in `neon.ts`).
- The dashboard sends `Authorization: Bearer <JWT>`.
- The API checks the EdDSA signature, expiry, issuer and audience against `NEON_AUTH_JWKS_URL`. Banned users are refused.
- A coach row is created on first sign-in.

**Endpoints**

| | |
|---|---|
| `GET/DELETE /api/me` | account and setup status; delete everything |
| `GET/PUT /api/profile` | business profile |
| `GET /api/keys`, `PUT/DELETE /api/keys/{provider}` | key is checked first (free call); only the hint is ever returned |
| `PUT /api/limits` | daily spend limit |
| `POST /api/jobs`, `GET /api/jobs/{id}` | queue research from the dashboard |
| `GET /api/reports`, `GET /api/reports/{id}` | reports with findings and a 10-minute download link |
| `PUT /api/findings/{id}/feedback` | useful / wrong |
| `GET/POST/DELETE /api/bot`, `POST /api/bot/pairing` | connect a BotFather token, pairing link |
| `POST /tg/{bot_id}` | Telegram webhook |

**Telegram flow**

1. The coach pastes their BotFather token.
2. The API checks it with `getMe`, stores it encrypted, and calls `setWebhook` with a random secret for that bot. Only the secret's hash is stored.
3. The dashboard shows a link, `t.me/<bot>?start=<code>`. One tap pairs the coach's chat. Codes expire after 24 hours.
4. After pairing, the bot answers only the owner.
5. The coach can send:
   - any question
   - `/brief [days]`
   - `/competitor <name>`
   - `/status`
   - `/help`
6. A message queues a job, at most 3 waiting per coach.
7. The worker sends the answer, plus the full report as a `.md` file.

**Webhook safety:**
- An unknown bot, or a wrong or missing secret, gets the same 401 response.
- Telegram retries of the same `update_id` are ignored.
- Bodies over 1 MB are refused.
- Errors still answer 200, so Telegram doesn't retry forever.

Needs `HARNESS_PUBLIC_URL=https://…` (Telegram only calls HTTPS). Optional:
`HARNESS_WEB_ORIGINS` (CORS for the dashboard), `HARNESS_ENV=production` (hides /docs).

Tests: `tests/test_bot_auth.py` (offline) and `tests/test_api.py` (Neon dev branch,
real Neon Auth sign-in, fake Telegram and AI).

## Phase 1: weekly brief, monitoring, backups

**Weekly brief.**
- A coach picks a day, an hour and a time zone (dashboard → Weekly brief, `PUT /api/schedule`).
- The worker checks every minute (`enqueue_due_briefs`) and queues one `brief` job when that time comes in the coach's time zone.
- `schedules.last_run_on` keeps it to once a week, even with several workers or restarts.
- Coaches without a profile or a working key are skipped for that week.
- The result goes to their Telegram, if one is connected, and always to Reports.
- No extra process is needed: running the worker is enough.

**Monitoring (Sentry, org `repairshop`, project `harness-server`).**
- Set `SENTRY_DSN` for the API and the worker, plus `HARNESS_ENV=production` and `HARNESS_RELEASE=<git sha>` in production. Without the DSN it stays off.
- What gets sent (`harness/monitoring.py`):
  - errors
  - log lines (INFO and up)
  - traces: 100% locally, 10% in production
  - AI call stats: model, time and tokens
  - a worker heartbeat (cron monitor `harness-worker`), so Sentry alerts when the worker stops
- Never sent: request bodies, headers, cookies, stack variables, SQL values or AI prompts and answers.
- Anything shaped like an API key, bot token, JWT or database URL is masked as `[hidden]` in every event, span, log and breadcrumb.

**Backups.** There are two layers:
1. Neon point-in-time restore. It covers everything, including sign-in data. Restore to a new branch from the Neon console or with `neon branches restore`.
2. Our own copy of the app tables, taken from one consistent snapshot:
   ```sh
   python -m harness.db backup              # backups/harness-<branch>-<time>.tar.gz (chmod 600)
   python -m harness.db restore FILE --yes  # only into an EMPTY, migrated branch
   ```
   - API keys and bot tokens stay encrypted in the file.
   - A backup is useless without `secrets.env` (`HARNESS_MASTER_KEYS`), so keep a copy of that file in a password manager.
   - Sign-in tables (`neon_auth`) are left out of this file on purpose. Neon's restore covers them.

## Telegram: one-tap setup

Coaches get their own bot without copying a token (Telegram "Managed Bots"):

1. In the dashboard the coach taps **Create my assistant**. That opens `t.me/<setup bot>?start=<code>`, and the code tells us which coach this Telegram account belongs to.
2. The setup bot replies with a **✨ Create my assistant** button. The name and username are pre-filled and the coach can change them. Telegram shows its own confirm screen.
3. Telegram sends a `managed_bot` update to `POST /tg/setup`. We then:
   - fetch the token (`getManagedBotToken`) and store it encrypted;
   - set the new bot's webhook;
   - pair the bot with the coach who created it;
   - set its commands and description.
4. The setup bot replies with an **Open @their_bot** button.

Pasting a token from @BotFather still works. It is the fallback, and both paths share `attach_bot`.

**One-time setup (per environment):**
1. In @BotFather create the setup bot (e.g. `@HarnessSetupBot`).
2. Open the BotFather Mini App (`https://t.me/BotFather?startapp`), pick that bot and turn on **Bot Management Mode**.
3. Put its token in `HARNESS_SETUP_BOT_TOKEN`, and the server's address in `HARNESS_PUBLIC_URL` (must be `https://`).
4. Run `python -m harness.setupbot`. It checks the bot and points its webhook at `/tg/setup`.

Without `HARNESS_SETUP_BOT_TOKEN` the dashboard offers only the paste-a-token flow.

## Use it from code

```python
from harness import CoachProfile, Limits, run_job
from harness.engine import Keys
from harness.storage import MemoryStorage

store = MemoryStorage()
result = run_job(store, "coach-123", "brief",
                 CoachProfile(niche="Yoga for seniors in Pune"),
                 Keys(anthropic="sk-ant-..."),
                 limits=Limits(daily_usd=2.0), days=7)
print(result.report.to_markdown() if result.ok else result.message)
```

`result.message` is always a sentence you can show the coach, such as "Your
Anthropic API key was rejected." It never contains a key.

## Try it locally

```bash
cd backend
.venv/bin/python -m harness question "Is the 75 Hard trend dying?" \
    --profile examples/fitness_coach.toml --env ../.env --searches 3 --limit 0.5
.venv/bin/python -m harness brief --days 7 --profile examples/fitness_coach.toml --env ../.env
.venv/bin/python -m harness competitor "Fittr" --profile examples/fitness_coach.toml --env ../.env
```

A question with 3 searches costs about $0.15 on the coach's key.

## Tests

```bash
cd backend
.venv/bin/python -m unittest discover -s tests -v
```

These tests run offline, with no network calls and no cost. Between them they cover:

- repairing malformed model output
- keeping keys out of printed output
- profile checks
- provider order and fallback
- dropping findings that have no source
- "only what's new"
- the daily limit
- one job at a time per coach
- clear error messages
- isolation between coaches: each coach's key, reports and memory stay separate, including when 8 coaches run at the same time

**Tenant isolation.** `tests/test_isolation.py` acts as coach B and:
- calls every endpoint against coach A's ids;
- runs B's own research;
- deletes B's account;
- then checks that every row of A, in every table, is unchanged.

Run it after any change to the API or `storage/postgres.py`.

## Rules that must stay true

- The engine only reads and reports. It has no tool that sends, posts or deletes,
  so a web page with hidden instructions cannot make it act.
- Every finding must have a source URL; findings without one are dropped.
- A fresh API client per call; never cache one coach's client.
- Every storage method takes `coach_id` first.
- The daily limit is checked before each model call. A job can go over the limit
  by at most the one call that was already running.
