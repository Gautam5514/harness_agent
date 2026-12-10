# Harness

| Folder | What | Language |
|---|---|---|
| [`backend/`](backend/README.md) | SaaS API, research engine, Telegram webhook, worker, database (Neon) | Python, FastAPI |
| [`frontend/`](frontend/README.md) | Coach dashboard: sign-in, onboarding, research, reports, settings | Next.js 16, TypeScript |
| [`docs/`](docs/SAAS_PLAN.md) | Product and architecture plan | Markdown |
| [`personal/`](personal/README.md) | The original personal agent (job search, outreach); separate from the SaaS | Python |

Run the SaaS locally (3 terminals):

```sh
cd backend && .venv/bin/uvicorn harness.api:app --port 8000   # API
cd backend && .venv/bin/python -m harness.worker              # research jobs
cd frontend && npm run dev                                    # dashboard on :3000
```
