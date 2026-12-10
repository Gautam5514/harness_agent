# Harness for coaches: engine (Phase 0)

The research engine for the SaaS version, separate from the personal agent in the
folder above. See [../docs/SAAS_PLAN.md](../docs/SAAS_PLAN.md) for the full plan.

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
cd saas
../.venv/bin/python -m harness question "Is the 75 Hard trend dying?" \
    --profile examples/fitness_coach.toml --env ../.env --searches 3 --limit 0.5
../.venv/bin/python -m harness brief --days 7 --profile examples/fitness_coach.toml --env ../.env
../.venv/bin/python -m harness competitor "Fittr" --profile examples/fitness_coach.toml --env ../.env
```

A question with 3 searches costs about $0.15 on the coach's key.

## Tests

```bash
cd saas
../.venv/bin/python -m unittest discover -s tests -v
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

## Rules that must stay true

- The engine only reads and reports. It has no tool that sends, posts or deletes,
  so a web page with hidden instructions cannot make it act.
- Every finding must have a source URL; findings without one are dropped.
- A fresh API client per call; never cache one coach's client.
- Every storage method takes `coach_id` first.
- The daily limit is checked before each model call. A job can go over the limit
  by at most the one call that was already running.
