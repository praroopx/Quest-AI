import anthropic
from pydantic import BaseModel

from app.config import get_settings
from app.workflows.schema import WorkflowDefinition, validate_workflow

MODEL = "claude-opus-5-5"

SYSTEM_PROMPT = """You turn a plain-English automation request into a Quest-AI workflow.

A workflow is a straight line of 2-10 steps. Step 0 is the only trigger; every later step is an action.

Triggers (step 0 only):
- webhook: {"type": "webhook", "provider": "generic" | "github" | "stripe"}. Fires when an app POSTs to the workflow's URL.
- schedule: {"type": "schedule", "cron": "<5-field cron>"}.

Actions:
- ai: {"type": "ai", "prompt": "...", "output": "text" | "json"}. Use "json" when a later step reads a field from it.
- http: {"type": "http", "method": "GET" | "POST" | "PUT" | "PATCH" | "DELETE", "url": "...", "headers": {}, "body": null | "..."}.
- email: {"type": "email", "to": "...", "subject": "...", "body": "..."}. Only to the user's own verified addresses; use "me" when the user says "me".
- slack: {"type": "slack", "secret": "<SECRET_NAME>", "text": "..."}. The secret is the NAME of a stored Slack webhook URL, e.g. "SLACK_BILLING". Never put a URL here.
- filter: {"type": "filter", "left": "...", "op": "==" | "!=" | ">" | "<" | "contains" | "exists", "right": "..." | null}. The run stops quietly when the condition is false.

Templates pass data between steps:
- {{trigger.<path>}} reads the trigger payload, e.g. {{trigger.body.issue.title}}.
- {{steps.N.output}} or {{steps.N.output.<field>}} reads action step N's output. N must be an EARLIER action step (1 <= N < current step index).
- {{secrets.NAME}} reads a stored secret. Never write a secret value into a workflow.

Give the workflow a short, clear name (max 80 characters).

If the request needs anything these blocks can't do (reading an email inbox, Google Sheets, logging in to the user's accounts, loops over lists, branching beyond filter, delays/waits), set "workflow" to null and explain in "unsupported_reason" in one plain sentence. Otherwise set "unsupported_reason" to null."""


class GenerationResult(BaseModel):
    workflow: WorkflowDefinition | None
    unsupported_reason: str | None


class UnsupportedRequest(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class GenerationFailed(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def get_anthropic_client() -> anthropic.Anthropic:
    key = get_settings().anthropic_api_key
    # No key: the SDK falls back to ANTHROPIC_API_KEY or an `ant auth login` profile.
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def _ask(client, messages: list[dict]) -> GenerationResult:
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM_PROMPT,
        messages=messages,
        output_format=GenerationResult,
    )
    if response.stop_reason == "refusal":
        raise GenerationFailed(["The request was declined."])
    return response.parsed_output


def generate_workflow(prompt: str, client) -> WorkflowDefinition:
    """Ask Claude for a workflow; if it breaks our rules, show it the errors and ask once more."""
    messages = [{"role": "user", "content": prompt}]
    errors: list[str] = []
    for _ in range(2):
        result = _ask(client, messages)
        if result.workflow is None:
            raise UnsupportedRequest(result.unsupported_reason or "That automation isn't supported yet.")
        errors = validate_workflow(result.workflow)
        if not errors:
            return result.workflow
        messages += [
            {"role": "assistant", "content": result.model_dump_json()},
            {"role": "user", "content": "That workflow has errors. Fix them and return the whole workflow again:\n- "
                                        + "\n- ".join(errors)},
        ]
    raise GenerationFailed(errors)
