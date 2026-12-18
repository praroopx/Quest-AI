from typing import Any

from fastapi import HTTPException
from google import genai
from pydantic import BaseModel

from app.config import get_settings
from app.workflows.schema import WorkflowDefinition, validate_workflow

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


def get_llm_client() -> genai.Client:
    key = get_settings().gemini_api_key
    if not key:
        raise HTTPException(503, "AI generation is unavailable: GEMINI_API_KEY is not set on the server.")
    return genai.Client(api_key=key)


def _gemini_safe(node: Any) -> Any:
    """Gemini accepts a subset of JSON Schema: no oneOf/discriminator/const, so rewrite them."""
    if isinstance(node, list):
        return [_gemini_safe(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for key, value in node.items():
        if key == "discriminator":
            continue
        if key == "const":
            out["enum"] = [value]
        else:
            out["anyOf" if key == "oneOf" else key] = _gemini_safe(value)
    return out


def gemini_schema() -> dict:
    return _gemini_safe(GenerationResult.model_json_schema())


def _ask(client, contents: list[dict]) -> GenerationResult:
    response = client.models.generate_content(
        model=get_settings().gemini_model,
        contents=contents,
        config={
            "system_instruction": SYSTEM_PROMPT,
            "response_mime_type": "application/json",
            "response_json_schema": gemini_schema(),
        },
    )
    if not response.text:  # blocked by safety filters or empty
        raise GenerationFailed(["The model returned no workflow. Try rephrasing."])
    try:
        return GenerationResult.model_validate_json(response.text)
    except ValueError as e:
        raise GenerationFailed([f"The model returned an invalid workflow: {e}"])


def generate_workflow(prompt: str, client) -> WorkflowDefinition:
    """Ask Gemini for a workflow; if it breaks our rules, show it the errors and ask once more."""
    contents = [{"role": "user", "parts": [{"text": prompt}]}]
    errors: list[str] = []
    for _ in range(2):
        result = _ask(client, contents)
        if result.workflow is None:
            raise UnsupportedRequest(result.unsupported_reason or "That automation isn't supported yet.")
        errors = validate_workflow(result.workflow)
        if not errors:
            return result.workflow
        contents += [
            {"role": "model", "parts": [{"text": result.model_dump_json()}]},
            {"role": "user", "parts": [{"text": "That workflow has errors. Fix them and return the whole workflow again:\n- "
                                                + "\n- ".join(errors)}]},
        ]
    raise GenerationFailed(errors)
