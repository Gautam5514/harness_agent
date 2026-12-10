# Harness for Coaches: SaaS Plan

**Status:** Draft v1, 10 December 2026
**Goal:** Turn this personal agent into a product that business coaches can sign up for and use from their phone.

---

## 1. The product in one paragraph

A coach signs up and tells Harness about their business: niche, audience, offers, competitors and region. They add their own AI API key, so we never pay for their usage, and connect a Telegram bot. From then on they message the bot from their phone, for example *"Research what's changing in online fitness coaching this month: what's working, what's dying, what I should do."* Harness searches the web, reads the sources and compares them with what it knows about the coach's business. It replies with a short answer in Telegram and a full report with sources in the web dashboard. Every finding is saved, so each new question builds on the earlier ones.

**Who it is for:** solo coaches and small coaching businesses, such as fitness, education, career, business and wellness coaches. They know their field but have no research team.

**The promise:** *"Your own research analyst, on your phone, who knows your business."*

---

## 2. Is there a gap in the market?

| What exists | What it does | What it lacks for this use |
|---|---|---|
| Coaching platforms (Kajabi, Paperbell and others) | Courses, booking, payments, client management | AI is either an add-on with credit limits (Kajabi) or not clearly offered (Paperbell). None does market research on the coach's niche. |
| General AI research tools (Perplexity, ChatGPT and others) | Answer any question with sources | Don't know the coach's business. Forget past research. No scheduled briefs. Coaches must write good prompts themselves. |
| Market research tools (GWI, Brandwatch and others) | Survey data, social listening | Built for brands and agencies. Expensive: GWI paid plans start around $150 per user per month. |

**The gap:** research that is about *this coach's* business, works in a chat app, remembers past findings and runs on the coach's own API key.

**Be honest about limits.** AI research summarises what is already public. It does not replace talking to the coach's own clients. Kajabi's research guide makes the same point. Say this in the product.

---

## 3. How a coach uses it (the user journey)

### 3.1 Sign-up and onboarding (web, about 10 minutes)

1. **Create an account:** email or Google login.
2. **Business profile:** a short form, which becomes what `[profile]` in `config.toml` is today.
   - Niche, for example "fat-loss coaching for working women in India"
   - Who their clients are, and what those clients pay
   - Their offers: programs, prices and format
   - 3 to 10 competitors, with links
   - Region and language
   - Where they get clients, for example Instagram, YouTube or referrals
   - Topics they care about, and topics to ignore
3. **Upload material (optional):** sales page, course outline, past client questions. Harness uses these as background.
4. **Add an API key:**
   - An Anthropic key is required.
   - OpenAI, Gemini or Groq keys are optional fallbacks.
   - Harness tests the key with one tiny call and shows "✓ working", or the exact error.
   - Show a link to the provider's console, plus a 60-second video on how to get a key.
5. **Connect Telegram:** see section 6.3. Ideally this is one tap.
6. **First win:** Harness immediately runs a "starter brief" on the coach's niche and sends it to Telegram. The coach should see value within the first 10 minutes.

### 3.2 Daily use (phone)

| The coach types | Harness does |
|---|---|
| "What's new in my field this week?" | Searches news, blogs, YouTube and Reddit, and compares results with past findings. Replies with what is *new* since the last brief. |
| "Research my competitor fitwithriya.com" | Reads their site, offers, prices and content. Saves a competitor card. |
| "Give me 10 reel ideas from this week's trends" | Writes ideas based on real, cited trends. |
| "Is the 75 Hard trend dying?" | Gathers evidence for and against, then gives a verdict and how confident it is. |
| "Full report on my market" | Writes a long report: a PDF in Telegram, plus a web page in the dashboard. |
| *(nothing; it's Monday 8am)* | Sends the scheduled weekly brief. |

### 3.3 Dashboard (web)

- **Reports:** all past reports, searchable, each with its sources.
- **Knowledge:** saved findings, grouped as trends, threats, opportunities, competitors and ideas. The coach can mark each one "useful" or "wrong".
- **Schedule:** weekly brief on or off, day and time.
- **Usage:** API spend today and this month, against the coach's own limits.
- **Settings:** profile, keys, Telegram, data export, delete account.

---

## 4. What a good report looks like

Every report uses the same structure, so coaches learn to read it fast:

1. **Top line:** 3 sentences on what changed and what to do.
2. **What's working (opportunities):** each with evidence and a source link.
3. **What's fading or risky (threats):** for example algorithm changes, regulation, saturated offers or price pressure.
4. **New things coming:** tools, formats and platform features.
5. **Competitor moves:** new offers, price changes, content that took off.
6. **What this means for *you*:** 3 to 5 actions that fit the coach's own offers.
7. **Sources:** every claim links to a source with its date. Anything unconfirmed is marked "unconfirmed".

**Quality rules.** We already learned these in this repo:
- Never invent a number. If a source doesn't give one, say so.
- Every item needs a source URL and a date. Drop anything older than the chosen window.
- Mark how confident each finding is: high, medium or low.
- Deduplicate against stored knowledge, so "new" really means new.

---

## 5. What we already have, and what changes

| Today (personal agent) | SaaS version |
|---|---|
| `config.toml` holds one person's profile | `coach_profiles` table in Postgres, one row per coach, edited in the dashboard |
| `.env` holds one set of API keys | Encrypted per-coach keys (section 7) |
| `data/state.json` and files | Postgres tables, with every row tagged with `coach_id` |
| `agent.research()` with web search and fetch | **Keep.** This is the core engine. Make the task prompt come from the coach's profile and question. |
| `clean_items()`, schema checks, `errors.log` | **Keep.** Move error logs to a real error tracker (Sentry or similar). |
| Fixed tasks: jobs, outreach, clothes, trends | Generic task types: `brief`, `competitor`, `question`, `ideas` and `report`. Delete the job-hunting and clothes tasks for the SaaS. |
| `providers.py` fallback | **Keep.** It already handles coaches who only have an OpenAI or Gemini key. |
| Daily budget check | **Keep,** per coach: a daily limit and a monthly limit, which the coach sets. |
| `fcntl` file lock | Replaced by one queued job at a time per coach (section 6.2). |
| `bot.py` long-polling for one bot | A webhook server that handles many bots (section 6.3). |
| Pairing code in the bot | **Keep.** Only the paired owner can talk to their bot. |
| Email sending (Gmail SMTP) | Not needed for the MVP. Coaches don't want cold emails sent for them. |
| `launchd` and `schedule.sh` | Scheduler in the worker, per coach. |
| `tests/test_agent.py` | **Keep and extend.** Add a test that proves one coach can never see another coach's data. |

About 40% of the agent logic carries over. The new work is mostly around it: accounts, storage, many-bot Telegram, the web app and billing.

---

## 6. Architecture

```
 Coach's phone (Telegram)          Coach's browser
          │                               │
          ▼                               ▼
 ┌─────────────────┐            ┌──────────────────┐
 │ Telegram webhook│            │  Web app         │
 │ /tg/{bot_id}    │            │  Next.js         │
 └────────┬────────┘            └────────┬─────────┘
          │                              │
          ▼                              ▼
 ┌─────────────────────────────────────────────────┐
 │  API server (FastAPI, Python)                   │
 │  auth · profiles · keys · reports · billing     │
 └────────┬───────────────────────┬────────────────┘
          │ enqueue job           │ read/write
          ▼                       ▼
 ┌─────────────────┐      ┌─────────────────────┐
 │ Job queue       │      │ Postgres            │
 │ (Redis)         │      │ (every row has      │
 └────────┬────────┘      │  coach_id)          │
          ▼               └─────────────────────┘
 ┌─────────────────┐      ┌─────────────────────┐
 │ Worker(s)       │─────▶│ File storage (S3)   │
 │ agent.research()│      │ uploads, PDFs       │
 │ uses COACH's key│      └─────────────────────┘
 └─────────────────┘
```

### 6.1 Recommended stack

These choices fit skills you already have: Python, FastAPI, Next.js, Postgres and Redis.

| Part | Pick | Why |
|---|---|---|
| Web app | **Next.js** with Tailwind and shadcn/ui | You know it. Fast to build a clean dashboard. |
| API | **FastAPI** | Same language as the agent, so `agent.py` can be imported directly. |
| Database | **Postgres on Neon** (chosen), plus Neon Object Storage for files | Managed, has backups, and row-level security adds a second tenant-isolation guard. |
| Queue and worker | **Postgres jobs table** (`FOR UPDATE SKIP LOCKED`); chosen in Phase 1 | Research takes 1 to 5 minutes, so it can't run inside a web request. One less service than Redis. |
| Auth | **Neon Auth** (Managed Better Auth), chosen | Don't build login yourself. The API verifies its JWTs. |
| File storage | S3-compatible storage (Cloudflare R2, Supabase Storage) | Uploads and PDFs |
| Secrets | Envelope encryption with a cloud KMS (AWS KMS or GCP KMS) | See section 7 |
| Payments | **Razorpay** for India, **Stripe** or Lemon Squeezy for international | Coaches pay you a subscription. They pay their AI provider directly. |
| Hosting | API and worker on Railway, Render or Fly.io; web app on Vercel | Cheap to start, easy to scale |
| Monitoring | Sentry for errors, plus a simple uptime check | Replaces `errors.log` |

### 6.2 Jobs and fairness

- Every Telegram message or dashboard request becomes a **job row**: queued, running, done or failed.
- Each coach runs **one job at a time**. Further requests wait in line, and the bot says so. This replaces today's `state_lock()`.
- The worker checks the coach's spend limit **before** starting and stops a job that goes over.
- Jobs have a timeout of 10 minutes and are retried once on network errors. They are never retried on "invalid key" or "out of credit". In those cases the coach gets a clear message instead.
- The bot answers "🔎 Researching, about 2 minutes…" right away, then edits that message or sends the result.

### 6.3 Telegram: one bot per coach

Each coach gets **their own bot**, with their name, photo and username. It feels like their own assistant, and one coach's chats never mix with another's.

**Option A (recommended): Telegram "Managed Bots"** (Bot API 9.6, April 2026)
- We run one **manager bot**, for example `@HarnessSetupBot`, with "Bot Management Mode" turned on in BotFather.
- In onboarding, the coach taps a link like `https://t.me/newbot/HarnessSetupBot/riyafit_assistant_bot?name=Riya's%20Assistant`.
- Telegram shows a confirm screen. The coach taps Create.
- Our manager bot receives a `managed_bot` update, calls `getManagedBotToken` and stores the token encrypted.
- **The coach never copies a token.** This is the biggest onboarding improvement available.
- Use `replaceManagedBotToken` if a token leaks.
- Built: `backend/harness/setupbot.py`. The dashboard link `t.me/<setup bot>?start=<code>` tells the setup bot which coach this is; its `request_managed_bot` keyboard button opens Telegram's create screen; on the `managed_bot` update we fetch the token, set the webhook, pair the creator and set commands and description.

**Option B (fallback): paste a BotFather token**
- The coach creates a bot in @BotFather and pastes the token into the dashboard.
- Harness validates it with `getMe`.
- This works everywhere, but some non-technical coaches will get stuck. Offer a 60-second video.

**For both options:**
- Use **webhooks, not polling**. When a bot is connected, call `setWebhook` with the URL `https://api.yourapp.com/tg/{bot_id}` and a random `secret_token` for that bot.
- On every incoming request, check that the `X-Telegram-Bot-Api-Secret-Token` header matches that bot's secret, and reject it otherwise.
- Path-based routing lets one server handle thousands of bots.
- Keep today's **pairing code**. The bot only answers the coach's own Telegram account until the coach invites others.

### 6.4 Later: WhatsApp

Many coaches in India live on WhatsApp, not Telegram. The WhatsApp Business Cloud API works, but it needs Meta business verification, approved message templates and per-conversation fees. **Launch on Telegram, and add WhatsApp in Phase 3** once paying coaches ask for it.

---

## 7. Coach API keys (BYOK): do this right

Coaches will trust you with a key that can spend their money, so this part has to be solid.

**Storage**
- Encrypt every key with **AES-256-GCM**, using a data key that is protected by a cloud **KMS**. This is called envelope encryption. The database alone is useless to a thief.
- Never log keys. Scrub them from error reports, so Sentry never sees them.
- Never send a key back to the browser. Show only a hint such as `sk-ant-…a9F2`.
- Decrypt only inside the worker, for one job, and create a **fresh API client per job**. Never cache one coach's client where another job could reuse it.

**Validation and limits**
- Test on save: one tiny request, with a clear error if it fails, such as "key invalid", "no credit" or "model not allowed".
- Each coach sets a **daily and monthly spend cap**, enforced by us. This reuses today's `daily_budget_usd` logic.
- Tell coaches to also set a spend limit in their provider's console as a second safety net.
- Show the estimated cost before big jobs: "Full report ≈ $0.40 on your key".

**Terms and honesty**
- Each coach uses their own provider account under that provider's terms. Read Anthropic's current **Commercial Terms** and **Usage Policy** before launch. Have a lawyer look at the key-handling section of your own Terms.
- Your Terms and Privacy Policy must say plainly that you store the key encrypted, use it only to run the coach's own requests, and delete it when they remove it or close their account.

**Typical cost for a coach.** These figures come from this repo's own test runs.

| Action | Rough cost on the coach's key |
|---|---|
| Short question with 2 to 3 searches | $0.03 to $0.10 |
| Weekly brief with 6 searches and fetches | $0.15 to $0.40 |
| Full market report | $0.40 to $1.00 |
| A typical month (4 briefs and about 40 questions) | **About $3 to $8** |

Tell coaches this up front. It's a strong selling point compared with $50 to $150 a month research tools.

---

## 8. Data model (first version)

```
coaches          id, email, name, plan, created_at, deleted_at
coach_profiles   coach_id, niche, audience, offers(json), competitors(json),
                 region, language, topics_include, topics_exclude, tone
api_keys         id, coach_id, provider, encrypted_key, key_hint, status, last_checked_at
bots             id, coach_id, telegram_bot_id, username, encrypted_token,
                 webhook_secret_hash, owner_chat_id, pairing_code, status
jobs             id, coach_id, kind, input, status, cost_usd, error, started_at, finished_at
reports          id, coach_id, job_id, title, summary, body_md, pdf_path, created_at
findings         id, coach_id, report_id, type(trend|threat|opportunity|competitor|idea),
                 title, detail, source_url, source_date, confidence, feedback, hash
documents        id, coach_id, file_path, extracted_text, created_at
usage_daily      coach_id, date, cost_usd, jobs
schedules        coach_id, kind, cron, timezone, enabled
subscriptions    coach_id, provider, plan, status, renews_at
```

**Rules**
- Every query filters by `coach_id`. Add Postgres **row-level security** as a second guard.
- Write a test that logs in as coach A and tries to read coach B's report, bot and key. It must fail.
- The `findings.hash` field, built from the source URL and title, gives the "only show what's new" behaviour.

---

## 9. Safety, privacy and trust

**For the coach**
- **Tenant isolation:** see section 8.
- **Prompt injection:** web pages can contain hidden instructions. The research agent must have **no tools that act**: no sending, posting or deleting. It only reads and reports. Today's job-hunting email features stay out of the SaaS.
- **Data export and delete:** one click to export everything, and one click to delete the account. Deleting also removes keys and bot tokens and calls `deleteWebhook`.
- **Privacy law:** India's DPDP Act, and GDPR if you serve EU coaches. You need a privacy policy, a list of the processors you use, and a data-deletion process.

**For the coach's clients and the public**
- Reports must not contain clients' personal data. Profile uploads are the coach's own business material only. Warn against uploading client health records.
- **Fitness and health niches:** add a standard note that research is not medical advice. Never generate health claims without sources.
- **No fake content:** every claim is sourced, and anything unconfirmed is labelled. This protects the coach's reputation when they reuse the content publicly.
- **No spam:** no auto-DMs or auto-emails to strangers in the SaaS version.

---

## 10. Pricing (suggestion; test with real coaches)

Because coaches bring their own key, your cost per coach is small: servers, database and storage, probably under $1 per coach per month at the start. You charge for the product.

| Plan | Price (suggested) | Includes |
|---|---|---|
| **Free trial** | 14 days | Everything, with up to 10 research jobs |
| **Solo** | ₹999 / $15 a month | 1 bot, weekly brief, unlimited questions (on their key), 30-day report history |
| **Pro** | ₹2,499 / $35 a month | Daily briefs, competitor tracking, PDF reports with branding, full history, document uploads |
| **Team** (later) | ₹6,999 / $99 a month | Several team members on one bot, shared knowledge, WhatsApp |

**Later idea:** a "managed key" plan where *you* supply the AI and charge per usage. This is easier for non-technical coaches, but you take on the cost risk. Do it only once BYOK is proven.

---

## 11. Roadmap

### Phase 0: Prepare the code (1 week) ✅ done 10 Dec 2026
The new engine is in `backend/` on the `saas` branch. The original personal agent was removed from this branch (it stays on `main` and in the `personal-v1` tag). See `backend/README.md`.

- [x] Commit the current code to git and tag it `personal-v1`.
- [x] Split `agent.py` into a package: `engine/` (research, providers, cleaning), `tasks/` and `storage/`.
- [x] Remove the job-hunting, clothes and email-outreach parts from the SaaS branch.
- [x] Make `research()` take a `profile` object and an `api_key` as arguments, instead of reading `config.toml` and `.env`.
- [x] Make the existing 30 tests pass on the new structure.

### Phase 1: MVP for 5 to 10 pilot coaches (3 to 5 weeks)
- [x] Postgres schema (section 8) and migrations
- [x] FastAPI with auth, profile, keys (encrypted), bots and reports endpoints
- [x] Worker and queue, with one job per coach, spend caps and timeouts
- [x] Telegram webhook server for many bots: Option B (BotFather token) done. Option A (Managed Bots) comes later.
- [x] Task types: `question`, `brief`, `competitor` (`report` comes later)
- [x] Findings memory with "only what's new"
- [x] Next.js pages: sign-up and sign-in, setup checklist, ask research, reports list, report page, settings (profile, keys, Telegram, account)
- [x] Weekly brief scheduler (in the worker; coach picks day, hour and time zone)
- [x] Sentry (secrets masked), backups (Neon restore + `python -m harness.db backup`), and a tenant-isolation test
- [x] Terms, privacy policy, and a cost explanation page (drafts: get a lawyer to check them before launch)
- [ ] Deploy: frontend on Vercel, API and worker on a server, Neon production branch
- [ ] **Run it with real coaches you know personally.** Watch them onboard and note where they get stuck.

### Phase 2: Public launch (3 to 4 weeks after the pilot)
- [ ] Payments (Razorpay and Stripe), trial, and plans
- [x] Managed Bots one-tap setup (setup bot + `managed_bot` updates; token paste stays as fallback)
- [ ] PDF reports with the coach's logo
- [ ] Document uploads used as background
- [ ] "Useful" and "wrong" feedback on findings, used to improve the next briefs
- [ ] Landing page with a demo video, and a niche-specific sample report for fitness, education and business coaches

### Phase 3: Grow
- [ ] WhatsApp channel
- [ ] Content tools: turn findings into reels, posts and email drafts (drafts only; the coach posts them)
- [ ] Team seats
- [ ] Optional managed-key plan
- [ ] Integrations: Notion and Google Drive export

---

## 12. What to measure

| Metric | Healthy target in the pilot |
|---|---|
| Onboarding completed: profile, key and bot | Over 70% of sign-ups |
| Time to first report | Under 10 minutes |
| Weekly active coaches (asked at least 1 question) | Over 60% |
| Findings marked "useful" | Over 70% |
| Failed jobs | Under 5% |
| Average API cost per coach per month | Under $10 |
| Trial to paid | Over 15% |

---

## 13. Open decisions for you

1. **Name and brand.** "Harness" works as a code name. Check that the domain and trademark are free before using it publicly.
2. **First niche.** Picking one niche, for example fitness coaches in India, makes the onboarding, sample reports and marketing much sharper. I recommend starting narrow.
3. **Telegram only, or WhatsApp sooner?** Ask 10 target coaches which they use daily before building.
4. **Database host:** Supabase gives auth, storage and Postgres in one, so it's the fastest start. Neon plus separate services gives more control.
5. **Keep the personal agent?** I suggest keeping it as a separate folder or branch for yourself, and building the SaaS as a new structure that reuses the engine.

---

## 14. Sources

- Telegram Bot API changelog (Managed Bots in 9.6): https://core.telegram.org/bots/api-changelog
- Telegram bot features, Managed Bots: https://core.telegram.org/bots/features
- Telegram managed bots (MTProto details): https://core.telegram.org/api/bots/managed-bots
- Telegram `setWebhook` and `secret_token`: https://core.telegram.org/bots/api#setwebhook
- python-telegram-bot, webhooks for several bots: https://github.com/python-telegram-bot/python-telegram-bot/wiki/Webhooks
- BYOK key encryption design (masking, per-user clients): https://manavgup.github.io/wikimind/architecture/adr/adr-026-byok-api-key-encryption/
- Common BYOK mistakes: https://ironcorelabs.com/blog/2024/five-things-saas-mess-up-with-byok/
- Letting users bring OpenAI or Anthropic keys without plaintext storage: https://dev.to/c9dn/how-to-let-users-bring-their-own-openai-or-anthropic-api-keys-without-storing-them-in-plaintext-12m
- Anthropic Commercial Terms: https://www.anthropic.com/legal/commercial-terms
- Commentary on Anthropic terms for SaaS (opinion, not legal advice): https://www.sitepoint.com/end-wrapper-era-anthropic-api-terms-saas/
- Coaching software pricing: https://paperbell.com/kajabi-vs-paperbell/ , https://www.g2.com/compare/paperbell-vs-practice , https://freshlearn.com/blog/online-coaching-platforms/
- AI tools for coaches in 2026: https://circle.so/blog/ai-tools-for-coaches , https://resources.rework.com/tools/ai-tools/best-ai-tools-for-coaches-2026
- AI market research tools and pricing: https://www.jotform.com/ai/ai-market-research/
- Limits of AI market research for coaches: https://www.kajabi.com/blog/ai-market-research-expert-business
