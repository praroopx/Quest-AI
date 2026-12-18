# Week 1: Foundation (sign-in, workflows, AI generator) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A signed-in user types a sentence, gets a validated workflow from an LLM (Gemini or OpenRouter), sees it as boxes, and saves it as a versioned workflow.

**Architecture:** A FastAPI service owns the data (Postgres) and the AI generator. A Next.js app handles sign-in with Auth.js, then calls the API with a short-lived HS256 JWT it signs server-side. No Kafka yet; that's Week 2.

**Tech Stack:** Python 3.12 + uv, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, PyJWT, anthropic SDK, croniter, pytest + httpx · Postgres 16 (Docker Compose) · Next.js 15 (App Router), Auth.js v5 (`next-auth@5`), `jose`, `@xyflow/react`, Vitest.

**Spec:** `docs/2026-12-18-ai-automation-builder-design.md`

**Later plans (one per week, written when the previous week ships):** Week 2: Kafka + workers. Week 3: live logs (WebSocket + Redis pub/sub). Week 4: retries/DLQ/replay/remaining blocks. Week 5: AWS + load test. Week 6: landing page + case study.

## Global Constraints

- Block `type` values, exactly: `webhook`, `schedule`, `ai`, `http`, `email`, `slack`, `filter`.
- Filter operators, exactly: `==`, `!=`, `>`, `<`, `contains`, `exists`.
- Template syntax: `{{trigger.<path>}}`, `{{steps.<N>.<path>}}`, `{{secrets.<NAME>}}`. No other roots.
- A workflow has 2–10 steps. Step index 0 is the only trigger (`webhook` or `schedule`); action steps are indexes 1..9 and are referenced as `steps.N`.
- Workflow definitions never contain secret values. Slack blocks reference a secret by name.
- Generator prompt: 1–2000 characters.
- LLM: any OpenAI-compatible endpoint via the OpenAI SDK, set by `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`. Default Gemini (`gemini-4-hydrogen`); OpenRouter also works. Changed from Claude on 2026-12-18 to match the keys the user has. Task 6 code below shows the original Claude version.
- Another user's workflow returns **404**, never 403.
- Every save of a workflow creates a new immutable version; versions start at 1.

## Review Focus

1. A step references itself or a later step (`{{steps.3.output}}` inside step 2) → rejected, and the error names the step. *(Task 2)*
2. A template uses an unknown root or a typo (`{{user.email}}`, `{{step.1.output}}`) → rejected. *(Task 2)*
3. User B reads, updates or deletes user A's workflow → 404. *(Task 5)*
4. The prompt asks for something v1 can't do ("read my Gmail inbox", "loop over every row") → 422 with a readable reason and no invented block. *(Task 6)*
5. An expired or tampered API token → 401. *(Task 4)*

## File Structure

```
docker-compose.yml               Postgres 16 (dev db + test db)
api/
  pyproject.toml
  alembic.ini, alembic/          migrations
  app/main.py                    create_app(), mounts routers, GET /health
  app/config.py                  Settings: DATABASE_URL, API_JWT_SECRET, ANTHROPIC_API_KEY
  app/db.py                      engine, SessionLocal, get_db()
  app/models.py                  User, Workflow, WorkflowVersion
  app/auth.py                    get_current_user()
  app/workflows/schema.py        block models, WorkflowDefinition, validate_workflow()
  app/workflows/hashing.py       step_hashes()
  app/workflows/generator.py     generate_workflow()
  app/workflows/routes.py        CRUD + generate endpoints
  tests/conftest.py              db fixture, client fixture, make_token()
  tests/test_*.py
web/
  auth.ts                        Auth.js config (GitHub + Google)
  lib/api-token.ts               mintApiToken()
  lib/api.ts                     apiFetch()
  app/(app)/workflows/...        list, new, [id] pages
  components/FlowView.tsx        read-only React Flow render
```

---

### Task 1: Repo skeleton, Postgres, health check

**Files:**
- Create: `docker-compose.yml`, `api/pyproject.toml`, `api/app/main.py`, `api/app/config.py`, `api/app/db.py`, `api/tests/conftest.py`
- Test: `api/tests/test_health.py`

**Interfaces:**
- Produces: `create_app() -> FastAPI`; `get_db() -> Iterator[Session]`; `Settings` with `database_url: str`, `api_jwt_secret: str`, `anthropic_api_key: str | None`. Test fixture `client` (TestClient on `create_app()`, `get_db` overridden to the test database).

- [ ] **Step 1: Write `docker-compose.yml`** with service `postgres` (`postgres:16`, port 5432, `POSTGRES_PASSWORD=dev`) and an init script that creates databases `app` and `app_test`.
- [ ] **Step 2: Write the failing test**

```python
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}
```

- [ ] **Step 3: Run it.** `cd api && uv run pytest tests/test_health.py -v` → FAIL (no app).
- [ ] **Step 4: Implement** `create_app()` with `GET /health`, `Settings` via pydantic-settings, `db.py` with SQLAlchemy 2 engine and `get_db()`.
- [ ] **Step 5: Run it.** `docker compose up -d postgres && cd api && uv run pytest -v` → PASS.
- [ ] **Step 6: Commit** `feat: api skeleton with health check`

---

### Task 2: Workflow schema and validation

**Files:**
- Create: `api/app/workflows/schema.py`
- Test: `api/tests/test_schema.py`

**Interfaces:**
- Produces:
  - Block models (Pydantic, discriminated on `type`):
    - `WebhookTrigger(type="webhook", provider: Literal["generic","github","stripe"]="generic")`
    - `ScheduleTrigger(type="schedule", cron: str)`: validated with `croniter.is_valid`
    - `AIStep(type="ai", prompt: str, output: Literal["text","json"]="text")`
    - `HttpStep(type="http", method: Literal["GET","POST","PUT","PATCH","DELETE"], url: str, headers: dict[str,str]={}, body: str | None=None)`
    - `EmailStep(type="email", to: str, subject: str, body: str)`
    - `SlackStep(type="slack", secret: str, text: str)`: `secret` is the secret's name, e.g. `SLACK_BILLING`
    - `FilterStep(type="filter", left: str, op: Literal["==","!=",">","<","contains","exists"], right: str | None=None)`
  - `Step = Annotated[Union[...all seven], Field(discriminator="type")]`
  - `WorkflowDefinition(name: str (1–80 chars), steps: list[Step] (2–10 items))`
  - `validate_workflow(defn: WorkflowDefinition) -> list[str]`: empty list means valid.

- [ ] **Step 1: Write the failing tests**

```python
def wf(*steps): return WorkflowDefinition(name="t", steps=list(steps))
HOOK = {"type": "webhook"}

def test_valid_flow():
    d = wf(HOOK, {"type": "ai", "prompt": "Summarize {{trigger.body}}"},
           {"type": "slack", "secret": "SLACK", "text": "{{steps.1.output}}"})
    assert validate_workflow(d) == []

def test_first_step_must_be_trigger():
    d = wf({"type": "ai", "prompt": "x"}, {"type": "slack", "secret": "S", "text": "y"})
    assert "Step 0 must be a webhook or schedule trigger" in validate_workflow(d)

def test_only_one_trigger():
    d = wf(HOOK, {"type": "schedule", "cron": "0 9 * * *"})
    assert "Step 1: only step 0 can be a trigger" in validate_workflow(d)

def test_forward_reference_rejected():          # Review Focus 1
    d = wf(HOOK, {"type": "ai", "prompt": "{{steps.2.output}}"},
           {"type": "slack", "secret": "S", "text": "hi"})
    assert "Step 1: {{steps.2.output}} refers to a step that hasn't run yet" in validate_workflow(d)

def test_self_reference_rejected():             # Review Focus 1
    d = wf(HOOK, {"type": "ai", "prompt": "{{steps.1.output}}"})
    assert "Step 1: {{steps.1.output}} refers to a step that hasn't run yet" in validate_workflow(d)

@pytest.mark.parametrize("bad", ["{{user.email}}", "{{step.1.output}}"])
def test_unknown_root_rejected(bad):            # Review Focus 2
    d = wf(HOOK, {"type": "ai", "prompt": bad})
    assert f"Step 1: unknown template {bad}" in validate_workflow(d)

def test_invalid_cron_raises():
    with pytest.raises(ValidationError):
        wf({"type": "schedule", "cron": "every day"}, {"type": "ai", "prompt": "x"})
```

- [ ] **Step 2: Run them.** `uv run pytest tests/test_schema.py -v` → FAIL (import error).
- [ ] **Step 3: Implement** the models and `validate_workflow`. Find templates with `re.findall(r"\{\{\s*([^}]+?)\s*\}\}", text)` across every string field of a step (`model_dump()` values, recursively). Root must be `trigger`, `secrets`, or `steps.<int>`; for `steps.N` in step `i`, require `1 <= N < i`. Error strings exactly as in the tests.
- [ ] **Step 4: Run them.** → PASS.
- [ ] **Step 5: Commit** `feat: workflow schema with template validation`

---

### Task 3: Database models, versions, step hashes

**Files:**
- Create: `api/app/models.py`, `api/app/workflows/hashing.py`, `api/alembic/` (initial migration)
- Test: `api/tests/test_hashing.py`, `api/tests/test_models.py`

**Interfaces:**
- Consumes: `WorkflowDefinition` (Task 2).
- Produces:
  - `User(id: UUID, email: str unique, name: str | None, created_at)`
  - `Workflow(id: UUID, user_id: FK users, name: str, current_version: int, created_at, updated_at)`
  - `WorkflowVersion(id: UUID, workflow_id: FK workflows ON DELETE CASCADE, version: int, definition: JSONB, step_hashes: JSONB, created_at)`, unique `(workflow_id, version)`
  - `step_hashes(defn: WorkflowDefinition) -> list[str]`: sha256 hex of each step's `json.dumps(step.model_dump(), sort_keys=True, separators=(",", ":"))`

- [ ] **Step 1: Write the failing tests**

```python
def test_hashes_stable_and_per_step():
    a = WorkflowDefinition(name="a", steps=[{"type": "webhook"}, {"type": "ai", "prompt": "x"}])
    b = WorkflowDefinition(name="b", steps=[{"type": "webhook"}, {"type": "ai", "prompt": "y"}])
    ha, hb = step_hashes(a), step_hashes(b)
    assert len(ha) == 2 and ha[0] == hb[0] and ha[1] != hb[1]

def test_version_unique(db, user):
    w = Workflow(user_id=user.id, name="w", current_version=1); db.add(w); db.flush()
    db.add(WorkflowVersion(workflow_id=w.id, version=1, definition={}, step_hashes=[]))
    db.add(WorkflowVersion(workflow_id=w.id, version=1, definition={}, step_hashes=[]))
    with pytest.raises(IntegrityError): db.flush()
```

- [ ] **Step 2: Run them.** → FAIL.
- [ ] **Step 3: Implement** the models and `step_hashes`; generate the migration with `uv run alembic revision --autogenerate -m init`. Add `db` and `user` fixtures to `conftest.py` (create tables on `app_test`, roll back per test).
- [ ] **Step 4: Run them.** `uv run alembic upgrade head && uv run pytest -v` → PASS.
- [ ] **Step 5: Commit** `feat: users, workflows, versions with step hashes`

---

### Task 4: API auth

**Files:**
- Create: `api/app/auth.py`
- Test: `api/tests/test_auth.py`

**Interfaces:**
- Consumes: `User` (Task 3), `Settings.api_jwt_secret`.
- Produces: `get_current_user(authorization: str = Header(...), db=Depends(get_db)) -> User`. Expects `Bearer <jwt>`, HS256, claims `email` (required), `name` (optional), `exp` (required). Upserts the `User` by email. Raises 401 otherwise. Test helper `make_token(email, *, secret=None, exp_delta=timedelta(minutes=5)) -> str` in `conftest.py`.

- [ ] **Step 1: Write the failing tests** (against a throwaway `GET /me` route returning `{"email": user.email}`, kept in the app)

```python
def test_valid_token_creates_user(client):
    r = client.get("/me", headers={"Authorization": f"Bearer {make_token('a@x.com')}"})
    assert r.status_code == 200 and r.json() == {"email": "a@x.com"}

def test_missing_token(client):
    assert client.get("/me").status_code == 401

def test_expired_token(client):                 # Review Focus 5
    t = make_token("a@x.com", exp_delta=timedelta(seconds=-1))
    assert client.get("/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401

def test_wrong_secret(client):                  # Review Focus 5
    t = make_token("a@x.com", secret="not-the-secret")
    assert client.get("/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401
```

- [ ] **Step 2: Run them.** → FAIL.
- [ ] **Step 3: Implement** with `jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp", "email"]})`. Map any `jwt.PyJWTError` to `HTTPException(401)`.
- [ ] **Step 4: Run them.** → PASS.
- [ ] **Step 5: Commit** `feat: api auth via short-lived HS256 tokens`

---

### Task 5: Workflow CRUD

**Files:**
- Create: `api/app/workflows/routes.py`
- Test: `api/tests/test_workflow_routes.py`

**Interfaces:**
- Consumes: `get_current_user` (Task 4), `WorkflowDefinition`, `validate_workflow` (Task 2), `step_hashes` and models (Task 3).
- Produces (all require auth):
  - `POST /workflows` body `{"definition": WorkflowDefinition}` → 201 `{"id", "name", "version": 1, "definition"}`
  - `GET /workflows` → 200 `[{"id", "name", "version", "updated_at"}]`, own workflows only, newest first
  - `GET /workflows/{id}` → 200 `{"id", "name", "version", "definition"}` (latest version)
  - `PUT /workflows/{id}` body `{"definition"}` → 200, same shape, `version` + 1
  - `DELETE /workflows/{id}` → 204
  - `validate_workflow` errors → 422 `{"detail": [<error strings>]}`

- [ ] **Step 1: Write the failing tests**

```python
DEF = {"name": "Billing", "steps": [{"type": "webhook", "provider": "stripe"},
       {"type": "slack", "secret": "SLACK", "text": "Payment failed"}]}

def test_create_then_update_bumps_version(client, auth_a):
    r = client.post("/workflows", json={"definition": DEF}, headers=auth_a)
    assert r.status_code == 201 and r.json()["version"] == 1
    wid = r.json()["id"]
    r = client.put(f"/workflows/{wid}", json={"definition": {**DEF, "name": "Billing 2"}}, headers=auth_a)
    assert r.json()["version"] == 2 and r.json()["name"] == "Billing 2"

def test_invalid_definition_422(client, auth_a):
    bad = {**DEF, "steps": [DEF["steps"][1], DEF["steps"][0]]}
    r = client.post("/workflows", json={"definition": bad}, headers=auth_a)
    assert r.status_code == 422 and "Step 0 must be a webhook or schedule trigger" in r.json()["detail"]

@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_other_users_workflow_is_404(client, auth_a, auth_b, method):   # Review Focus 3
    wid = client.post("/workflows", json={"definition": DEF}, headers=auth_a).json()["id"]
    kwargs = {"json": {"definition": DEF}} if method == "put" else {}
    assert getattr(client, method)(f"/workflows/{wid}", headers=auth_b, **kwargs).status_code == 404

def test_list_only_own(client, auth_a, auth_b):
    client.post("/workflows", json={"definition": DEF}, headers=auth_a)
    assert client.get("/workflows", headers=auth_b).json() == []
```

- [ ] **Step 2: Run them.** → FAIL.
- [ ] **Step 3: Implement** the routes. Each save writes a `WorkflowVersion` with `step_hashes(defn)` and sets `Workflow.current_version`. Load a workflow with `WHERE id = :id AND user_id = :me`; missing → 404. Add `auth_a` / `auth_b` header fixtures to `conftest.py`.
- [ ] **Step 4: Run them.** → PASS.
- [ ] **Step 5: Commit** `feat: versioned workflow CRUD`

---

### Task 6: AI generator

**Files:**
- Create: `api/app/workflows/generator.py`
- Modify: `api/app/workflows/routes.py` (add generate endpoint)
- Test: `api/tests/test_generator.py`

**Interfaces:**
- Consumes: `WorkflowDefinition`, `validate_workflow` (Task 2).
- Produces:
  - `GenerationResult(BaseModel)`: `workflow: WorkflowDefinition | None`, `unsupported_reason: str | None`
  - `class UnsupportedRequest(Exception)` with `.reason: str`; `class GenerationFailed(Exception)` with `.errors: list[str]`
  - `generate_workflow(prompt: str, client) -> WorkflowDefinition`
  - `get_anthropic_client() -> anthropic.Anthropic` (FastAPI dependency; tests override it with a fake)
  - `POST /workflows/generate` body `{"prompt": str (1–2000 chars)}` → 200 `{"definition"}` (not saved) · `UnsupportedRequest` → 422 `{"detail": reason}` · `GenerationFailed` → 502 `{"detail": errors}`

- [ ] **Step 1: Write the failing tests.** Use a `FakeClient` whose `.beta.messages.parse(**kw)` returns queued objects with `.parsed_output` and `.stop_reason`, and records the calls.

```python
GOOD = GenerationResult(workflow=WorkflowDefinition(name="w", steps=[{"type": "webhook"},
       {"type": "slack", "secret": "S", "text": "hi"}]), unsupported_reason=None)
FWD = GenerationResult(workflow=WorkflowDefinition(name="w", steps=[{"type": "webhook"},
       {"type": "ai", "prompt": "{{steps.2.output}}"}, {"type": "slack", "secret": "S", "text": "x"}]),
       unsupported_reason=None)

def test_returns_valid_workflow():
    fake = FakeClient([GOOD])
    assert generate_workflow("ping slack on webhook", fake).name == "w"
    assert fake.calls[0]["model"] == "claude-opus-5-5"

def test_retries_once_with_errors_then_succeeds():
    fake = FakeClient([FWD, GOOD])
    generate_workflow("x", fake)
    assert len(fake.calls) == 2
    assert "refers to a step that hasn't run yet" in str(fake.calls[1]["messages"])

def test_fails_after_second_invalid():
    with pytest.raises(GenerationFailed):
        generate_workflow("x", FakeClient([FWD, FWD]))

def test_unsupported_request_endpoint(client, auth_a, fake_claude):    # Review Focus 4
    fake_claude.queue(GenerationResult(workflow=None,
        unsupported_reason="Reading your Gmail inbox isn't supported yet."))
    r = client.post("/workflows/generate", json={"prompt": "read my gmail inbox"}, headers=auth_a)
    assert r.status_code == 422 and "Gmail" in r.json()["detail"]

def test_prompt_too_long(client, auth_a):
    r = client.post("/workflows/generate", json={"prompt": "a" * 2001}, headers=auth_a)
    assert r.status_code == 422
```

- [ ] **Step 2: Run them.** → FAIL.
- [ ] **Step 3: Add the test fakes** to `conftest.py`: `FakeClient(results: list[GenerationResult])` exposes `.beta.messages.parse(**kw)`, which appends `kw` to `.calls` and returns `SimpleNamespace(parsed_output=<next result>, stop_reason="end_turn")`. The `fake_claude` fixture overrides `get_anthropic_client` with a `FakeClient` that has a `.queue(result)` method.
- [ ] **Step 4: Implement `generate_workflow`.** Call:

```python
client.beta.messages.parse(
    model="claude-opus-5-5", max_tokens=16000,
    betas=["server-side-fallback-2026-07-01"], fallbacks="default",
    system=SYSTEM_PROMPT, messages=messages, output_format=GenerationResult,
)
```

If the installed SDK rejects `betas`/`fallbacks` on `parse`, drop both and use `client.messages.parse(...)`; refusals are still handled below. `SYSTEM_PROMPT` lists the 7 blocks with their fields, the template rules from Global Constraints, and this rule: "If the request needs anything these blocks can't do (reading an inbox, Google Sheets, loops, branching other than filter, delays), set `workflow` to null and explain in `unsupported_reason` in one plain sentence." If `stop_reason == "refusal"` → `GenerationFailed(["The request was declined."])`. Run `validate_workflow`; if there are errors, append the assistant's JSON and a user turn listing the errors, then call once more; still invalid → `GenerationFailed(errors)`.
- [ ] **Step 5: Run them.** → PASS.
- [ ] **Step 6: Manual check** (real API, costs a few cents): `export ANTHROPIC_API_KEY=...` (or `ant auth login`), start the API, then POST `"When a GitHub issue is opened, label its severity with AI and post high ones to Slack"` → 200, with a `filter` step and no validation errors.
- [ ] **Step 7: Commit** `feat: AI workflow generator with validation retry`

---

### Task 7: Web app (sign-in, generate, view, save)

**Files:**
- Create: `web/` (Next.js 15 App Router), `web/auth.ts`, `web/lib/api-token.ts`, `web/lib/api.ts`, `web/components/FlowView.tsx`, pages `web/app/(app)/workflows/page.tsx`, `.../new/page.tsx`, `.../[id]/page.tsx`
- Test: `web/lib/api-token.test.ts`

**Interfaces:**
- Consumes: the API endpoints from Tasks 5–6.
- Produces:
  - `mintApiToken(user: {email: string; name?: string | null}, secret: string) -> Promise<string>`: HS256 via `jose` `SignJWT`, claims `email`, `name`, `exp` = now + 5 min
  - `apiFetch(path: string, init?: RequestInit) -> Promise<Response>`: server-only; reads the Auth.js session, attaches `Authorization: Bearer <mintApiToken(...)>`, prefixes `API_URL`
  - `<FlowView definition={WorkflowDefinition} onSelect={(index) => void} />`: steps in a row with React Flow, `nodesDraggable={false}`, each node labelled with the block type and its main field

- [ ] **Step 1: Write the failing test**

```ts
test("mintApiToken signs claims the API expects", async () => {
  const secret = "s".repeat(32);
  const t = await mintApiToken({ email: "a@x.com", name: "A" }, secret);
  const { payload } = await jwtVerify(t, new TextEncoder().encode(secret), { algorithms: ["HS256"] });
  expect(payload.email).toBe("a@x.com");
  expect(payload.exp! - Math.floor(Date.now() / 1000)).toBeLessThanOrEqual(300);
});
```

- [ ] **Step 2: Run it.** `cd web && npx vitest run` → FAIL.
- [ ] **Step 3: Implement** `mintApiToken`, `apiFetch`, and Auth.js with the GitHub and Google providers (env: `AUTH_SECRET`, `AUTH_GITHUB_ID/SECRET`, `AUTH_GOOGLE_ID/SECRET`, `API_JWT_SECRET`, `API_URL`). Pages:
  - `/workflows`: list + "New" button
  - `/workflows/new`: textarea (max 2000) → server action calls `/workflows/generate` → shows `FlowView` + a 422 reason inline → "Save" posts to `/workflows`
  - `/workflows/[id]`: `FlowView`, plus a side panel with the selected step's fields as a form; "Save" sends `PUT`
- [ ] **Step 4: Run it.** `npx vitest run` → PASS.
- [ ] **Step 5: Manual end-to-end check.** `docker compose up -d`, start the API and `npm run dev`. Sign in with GitHub → New → type the GitHub-issue sentence → boxes appear → Save → the list shows version 1 → edit a field, save → version 2. Sign in as a second account: the first account's workflow URL shows "Not found."
- [ ] **Step 6: Commit** `feat: web sign-in, generate, view and save workflows`

---

**Week 1 is done when:** `uv run pytest` and `npx vitest run` both pass, and the manual end-to-end check in Task 7 works.
