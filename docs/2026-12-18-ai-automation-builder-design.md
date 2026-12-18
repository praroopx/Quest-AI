# AI Automation Builder: Design (v1)

*Working name: TBD. Date: 2026-12-18.*

> **One line:** Describe an automation in plain English. AI builds it, runs it, and shows every step live.

## Why

- **Portfolio:** one project that's clearly Praroop's own, with a live URL, sign-in and a case study page, on the level of kantrishi.com.
- **Skills gap:** prove WebSocket, pub/sub, Kafka and AWS in a real system, not a tutorial.
- **Story:** "I build n8n automations for clients every day, so I built the AI-native version." It's true, so it holds up in interviews.

## Goals

1. A user signs in, types a sentence, and gets a working automation in under a minute.
2. Every run streams live to the browser, step by step.
3. A failed run can be **replayed** from the failed step with one click.
4. Deployed on AWS with a live public URL.
5. Load tested, with real numbers published in the case study.

## Non-goals (v1)

- No drag-and-drop editor. The AI builds the flow; the user edits fields in a form.
- No OAuth integrations (Gmail, Google Sheets, Stripe apps). Each one is about a week of work, and Gmail's send scope needs Google's app verification.
- No branching or loops. Flows are a straight line of steps.
- No teams, billing or marketplace.

## Anti-goals (fails even if it works)

- Turns into a Zapier clone with 30 half-working integrations.
- The AI decides what to do *at run time* on every run. Runs must be deterministic and replayable.
- Someone can use the HTTP block to reach internal AWS addresses (SSRF).

## Approaches considered

| | Approach | Verdict |
|---|---|---|
| A | Full Zapier-style: visual editor + OAuth integrations | **Rejected.** Integrations eat months; the hard part ends up being API paperwork, not systems. |
| B | **AI generates a fixed-schema workflow from 6 blocks; read-only flow view + form editing; no OAuth** | **Chosen.** Small enough to finish, and all of the depth goes into the event pipeline. |
| C | Chat agent that decides every run on the fly | **Rejected.** Not deterministic, costly, nothing meaningful to replay. |

## The 7 blocks (v1)

| Block | Kind | Notes |
|---|---|---|
| Webhook | Trigger | Each workflow gets a unique URL `POST /hooks/{token}` |
| Schedule | Trigger | Cron expression, e.g. every day at 9am |
| AI step | Action | Prompt template + the previous step's output → text or JSON (Gemini or OpenRouter, set in .env) |
| HTTP request | Action | Any public URL. **SSRF guard:** block private/link-local IPs, including `169.254.169.254`; check after DNS resolution |
| Send email | Action | Via Resend (or SES), sent from the app's own domain. No user OAuth. **Recipients must be verified:** the user's own address plus up to 5 addresses they confirm by clicking an email link. Stops the app being used as a spam relay *(call made in review)* |
| Slack message | Action | The user pastes a Slack *incoming webhook URL*. No OAuth |
| Filter | Control | Continue only if a condition is true, e.g. `{{steps.1.output.severity}} == "high"`; otherwise end the run as `filtered` (not failed). Operators: `==`, `!=`, `>`, `<`, `contains`, `exists` |

Steps pass data with simple templates: `{{trigger.body.email}}`, `{{steps.2.output}}`, `{{secrets.GITHUB_TOKEN}}`. Secrets are resolved only inside the worker and never stored in step outputs or logs.

## Connecting apps (no OAuth in v1)

- **Inbound** (GitHub, Stripe, Tally, Typeform, Shopify): the user pastes the workflow's webhook URL into the app's webhook settings.
- **Outbound:** Slack via a pasted incoming-webhook URL; GitHub and other APIs via the HTTP block with an optional token from Secrets; email needs nothing.
- **Signature check:** the webhook block has a `provider` field (`generic`, `github`, `stripe`). For GitHub, verify `X-Hub-Signature-256` (HMAC-SHA256 with the user's webhook secret); for Stripe, verify `Stripe-Signature`. Invalid → 401, no run created.
- **Setup checklist:** after the AI builds a flow, each block shows setup steps for its app. The webhook block shows "Waiting for first event…" and flips to "✓ Received" live over the WebSocket when the first event arrives.
- **v2:** a real "Connect Slack" OAuth button, then a GitHub App. Gmail stays out.

## User flow

1. Sign in with GitHub or Google.
2. Type: *"When a Stripe payment fails, email me the details and post in #billing."* (Emails go only to verified addresses; see the email block.)
3. The AI returns a workflow as JSON, validated against the block schema (Pydantic). If it's invalid, retry once, then show the error.
4. The flow appears as boxes (read-only, React Flow). Clicking a box opens a form to edit its fields.
5. Deploy → the user gets a webhook URL or the schedule turns on.
6. The runs page shows every run; open one to watch its steps stream live.
7. On a failed run → **Replay from step N**.

## Architecture

```
Browser (Next.js) ──REST──► API (FastAPI) ──► Postgres
     ▲                        │
     │ WebSocket               │ produce
     │                        ▼
WS gateway ◄── Redis pub/sub ◄── Projector ◄── Kafka: run-events
(2 instances)                                     ▲
                                                  │ produce
Webhook / Scheduler ──► Kafka: run-requests ──► Workers (N)
```

- **Kafka topics** (Redpanda):
  - `run-requests` (key = run_id, so runs spread across partitions and workers; runs of the same workflow don't need to stay in order)
  - `run-events` (key = run_id, so a run's events stay in order)
  - `run-requests-dlq` for runs that fail all retries
- **Workers** run the steps in order. They retry each step 3 times with backoff and emit `step.started`, `step.succeeded` or `step.failed` to `run-events`.
- **Projector** consumes `run-events`, writes run and step state to Postgres, and publishes to the Redis channel `run:{run_id}`.
- **WS gateway** (2 instances, to prove pub/sub across servers): the browser subscribes to a run, and the gateway relays from Redis.
- **Workflow versions:** every save creates a new immutable version. Each run stores the `workflow_version_id` it ran with.
- **Replay:** re-produce a `run-request` with `resume_from_step = N` and the stored outputs of steps 1..N-1.
  - Default: replay with the run's **original** version.
  - "Replay with latest": allowed only if steps 1..N-1 are unchanged in the latest version (compare a hash of each step's definition). Otherwise the user must re-run from the start.
- **Delivery promise (what the case study can honestly claim):** *at-least-once* for steps, *effectively-once* for email.
  - Step key = `run_id:step_index` (no attempt number, so retries share it).
  - Before an action, the worker records the key in `run_steps`. If it's already marked succeeded, skip.
  - Email: pass the step key as the provider's idempotency key where supported.
  - Slack and HTTP can still repeat after a timeout. Say so plainly on the case study page.

## Data (Postgres)

`users`, `workflows`, `workflow_versions` (definition JSON, step hashes), `verified_emails`, `runs` (status, trigger payload, workflow_version_id), `run_steps` (input, output, error, attempt), `secrets` (encrypted Slack URLs and API keys; Fernet, key kept in AWS Secrets Manager).

## Safety and limits

- SSRF guard on the HTTP block (see above).
- Per-user quotas: e.g. 100 runs/day and 50 AI calls/day, so a public demo can't run up the LLM bill.
- Webhook tokens are random and long. Rate limit per token.
- Secrets are never sent back to the browser after they're saved.

## Deploy (AWS)

- **v1 (cheap, like Nocturn):** one EC2 instance running Docker Compose (API, WS ×2, workers, projector, Redpanda, Redis) + nginx. RDS Postgres free tier, or Postgres in Compose. S3 for run logs older than 7 days. Frontend on Vercel.
- **Stretch:** move the services to ECS Fargate behind an ALB (which supports WebSocket).
- **Day 1:** an AWS billing alarm.
- CI: GitHub Actions → build images → push to ECR → deploy.

## Milestones (evenings, ~2 hrs/day)

| Week | Done when |
|---|---|
| 1 | Sign-in, workflow CRUD, AI turns a sentence into valid workflow JSON |
| 2 | Kafka + workers run the webhook → AI → Slack path end to end |
| 3 | Live run logs over WebSocket, 2 gateway instances, Redis pub/sub |
| 4 | Retries, DLQ, replay, schedule trigger, email + HTTP blocks with SSRF guard, Filter block, webhook signature check, setup checklist with live "listening" |
| 5 | AWS deploy, billing alarm, CI, k6 load test (e.g. 1,000 webhook runs/min) |
| 6 | Polished landing page with a hero that plays the product, 3 demo templates, case study page |

**Load test:** run it with `PROVIDERS=mock` (stub the LLM, Slack and email with realistic delays). Label the numbers "pipeline throughput, providers mocked". The real-provider quotas stay on for the public site.

**If it runs over, cut in this order:** (1) ECS stretch, (2) schedule trigger, (3) HTTP block, (4) DLQ (keep retries). **Never cut:** Kafka + workers, live WebSocket logs with 2 gateways (2 containers, cheap, and the pub/sub proof), replay, AWS deploy, case study page.

## Success looks like

- A live URL a stranger can sign up on and use within 1 minute.
- A case study page with 4–5 "problem → what I did" blocks and real load test numbers.
- Published on the resume and on praroop.site.

## Left to the builder

Folder layout, ORM choice, styling details, exact retry backoff values, prompt wording for the generator, test framework.
