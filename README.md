# Quest-AI

> Describe an automation in plain English. AI builds it, runs it, and shows every step live.

*"When a GitHub issue is opened, rate its severity with AI and post the high ones to Slack"* → Quest-AI turns that into a workflow of blocks you can review, edit and save.

**Status:** Week 1 of 6. Sign-in, AI workflow generation and versioned workflows work. Running workflows (Kafka workers, live logs over WebSocket, replay) comes next. See the [design](docs/2026-12-18-ai-automation-builder-design.md).

## Stack

- **API:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Postgres 16
- **Web:** Next.js 15, Auth.js (GitHub sign-in), React Flow, Tailwind
- **AI:** any OpenAI-compatible LLM endpoint (Gemini or OpenRouter), with schema-constrained JSON output, validation, and one automatic repair retry

## Blocks

| Block | Kind | What it does |
|---|---|---|
| `webhook` | Trigger | Starts a run when an app (GitHub, Stripe, Tally…) POSTs to the workflow's URL |
| `schedule` | Trigger | Starts a run on a cron schedule |
| `ai` | Action | Runs a prompt over earlier data, returns text or JSON |
| `http` | Action | Calls any public URL |
| `email` | Action | Emails your verified addresses |
| `slack` | Action | Posts to a Slack incoming webhook |
| `filter` | Control | Continues only if a condition is true |

Steps pass data with templates: `{{trigger.body.issue.title}}`, `{{steps.1.output.severity}}`, `{{secrets.SLACK_BILLING}}`.

## Run it locally

You need Docker, [uv](https://docs.astral.sh/uv/) and Node 22.

```bash
docker compose up -d postgres
```

```bash
cd api && cp .env.example .env   # set API_JWT_SECRET and LLM_API_KEY
uv sync && uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

```bash
cd web && cp .env.example .env.local   # GitHub OAuth app + the same API_JWT_SECRET
npm install && npm run dev
```

Open http://localhost:3000.

## Tests

```bash
cd api && uv run pytest
```

```bash
cd web && npm test
```
