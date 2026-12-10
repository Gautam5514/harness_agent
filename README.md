# Harness

| Folder | What | Language |
|---|---|---|
| [`backend/`](backend/README.md) | SaaS API, research engine, Telegram webhook, worker, database (Neon) | Python, FastAPI |
| [`frontend/`](frontend/README.md) | Coach dashboard: sign-in, onboarding, research, reports, settings | Next.js 16, TypeScript |
| [`docs/`](docs/SAAS_PLAN.md) | Product and architecture plan | Markdown |
| this folder (`agent.py`, `bot.py`, …) | The original personal agent (job search, outreach); separate from the SaaS | Python |

Run the SaaS locally (3 terminals):

```sh
cd backend && .venv/bin/uvicorn harness.api:app --port 8000   # API
cd backend && .venv/bin/python -m harness.worker              # research jobs
cd frontend && npm run dev                                    # dashboard on :3000
```

---

# Personal agent

## Setup (ek baar)

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp config.example.toml config.toml   # CHANGE_ME bharo
cp .env.example .env                 # keys bharo
brew install tectonic                # resume PDF banane ke liye
```

API key: https://platform.claude.com (claude.ai subscription se alag account hai).

## Roz ka use

```sh
.venv/bin/python agent.py run              # config wale tasks
.venv/bin/python agent.py run trends       # sirf ek task: jobs, outreach, clothes, trends
.venv/bin/python agent.py review           # emails dekho aur bhejo
```

Report `reports/` mein banti hai (aur aapko email bhi hoti hai).

## Automatic

```sh
chmod +x schedule.sh
./schedule.sh 9          # roz subah 9 baje
./schedule.sh remove     # band karna
```

Mac band ho to run nahi hoga. Sleep mein ho to jaagne par chalega.

## Rules

- LinkedIn aur Naukri: search aur fetch dono block hain.
- Job portals par agent submit nahi karta. Link aur cover note deta hai.
- Ek company ko ek hi baar email. Din mein `daily_limit` se zyada nahi.
- `auto_send = true` par email tabhi apne aap jaata hai jab address source page par mile aur fact-check pass ho.
- `exclude_companies` wali companies ko kabhi email nahi.
- Replies `contact_email` par aate hain.

## Resume

- Paanch base resume: `resumes/content.py` (sde, ai, mobile, backend, fullstack). Resume badle to yahin edit karo.
- Har role ke liye agent ek chunta hai aur sirf wording aur order badalta hai. Project, link, company, date, education locked hain.
- Tailored PDF: `data/resumes/`. Bhejne se pehle `review` mein khol kar dekho.

## Volume

- `[volume]` in config.toml: `daily_target` (emails + openings), `max_batches`, `daily_budget_usd`.
- `[email] daily_limit`: emails per day. Bounce ya spam warning aaye to kam karo.

## Telegram

```sh
./bot_service.sh          # bot chalu (Mac on rehna chahiye)
./bot_service.sh remove   # band
```

- Pehli baar: `data/bot.log` mein likha PAIR code bot ko bhejo. Bot sirf usi account ko jawab dega.
- `/new` se nayi baat. Email tabhi jaata hai jab aap Send dabate ho.
- Chat ka kharcha `daily_budget_usd` mein hi gina jaata hai.

## Doosre AI (Groq, OpenAI, Gemini)

- `.env` mein key daalo: `GROQ_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`. Phir `./bot_service.sh`.
- Order `config.toml` ke `providers` mein. Pehla fail ho to agla.
- Telegram: `/model groq` se sirf Groq, `/model auto` se wapas.
- `daily_budget_usd` sirf Anthropic ka kharcha ginta hai.

## Testing and errors

```sh
.venv/bin/python -m unittest discover -s tests -v   # offline: no API, email or Telegram
```

- A task that crashes is marked FAILED in the report; the full traceback goes to `data/errors.log`.
- Only one run at a time. Telegram Send/Discard waits while a run is going, so an email can never be sent twice.
- Telegram chat spend is kept in `data/bot_spend.json` and counts toward `daily_budget_usd`.
- `[agent] search_effort` (default "medium") sets how hard searches work; `max_fetches` limits page reads.
