from typing import Any

from fastapi import HTTPException
import openai
from openai import OpenAI
from pydantic import ValidationError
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


class InvalidReply(Exception):
    """The model's JSON didn't match the schema (e.g. an invented block type). Worth one retry."""


class ProviderUnavailable(Exception):
    pass


class GenerationFailed(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def get_llm_client() -> OpenAI:
    settings = get_settings()
    if not settings.llm_api_key:
        raise HTTPException(503, "AI generation is unavailable: LLM_API_KEY is not set on the server.")
    return OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, timeout=60, max_retries=1)


def _portable(node: Any) -> Any:
    """Many models accept only a subset of JSON Schema: no oneOf/discriminator/const, so rewrite them."""
    if isinstance(node, list):
        return [_portable(n) for n in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for key, value in node.items():
        if key == "discriminator":
            continue
        if key == "const":
            out["enum"] = [value]
        else:
            out["anyOf" if key == "oneOf" else key] = _portable(value)
    return out


def llm_schema() -> dict:
    return _portable(GenerationResult.model_json_schema())


def _ask(client, messages: list[dict]) -> GenerationResult:
    settings = get_settings()
    extra = {}
    if "openrouter.ai" in settings.llm_base_url:
        # Only route to OpenRouter providers that honour response_format.
        extra["extra_body"] = {"provider": {"require_parameters": True}}
    try:
        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT}, *messages],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "generation_result", "strict": False, "schema": llm_schema()},
            },
            **extra,
        )
    except openai.APIError as e:
        raise ProviderUnavailable(type(e).__name__) from e
    content = response.choices[0].message.content if response.choices else None
    if not content:
        raise GenerationFailed(["The model returned no workflow. Try rephrasing."])
    try:
        return GenerationResult.model_validate_json(content)
    except ValidationError as e:
        raise InvalidReply(content, e) from e


def generate_workflow(prompt: str, client) -> WorkflowDefinition:
    """Ask the model for a workflow; if it breaks our rules, show it the errors and ask once more."""
    messages = [{"role": "user", "content": prompt}]
    errors: list[str] = []
    for _ in range(2):
        try:
            result = _ask(client, messages)
        except InvalidReply as e:
            reply, err = e.args
            errors = ["The AI produced a workflow Quest-AI can't run. Try rephrasing."]
            messages += [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "That reply doesn't match the schema. Use only the listed block types "
                                            f"and fields, and return the whole result again. Errors:\n{err}"},
            ]
            continue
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
