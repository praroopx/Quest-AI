import re
from typing import Annotated, Any, Literal, Union

from croniter import croniter
from pydantic import BaseModel, Field, field_validator


class WebhookTrigger(BaseModel):
    type: Literal["webhook"] = "webhook"
    provider: Literal["generic", "github", "stripe"] = "generic"


class ScheduleTrigger(BaseModel):
    type: Literal["schedule"] = "schedule"
    cron: str

    @field_validator("cron")
    @classmethod
    def valid_cron(cls, v: str) -> str:
        if not croniter.is_valid(v):
            raise ValueError(f"invalid cron expression: {v!r}")
        return v


class AIStep(BaseModel):
    type: Literal["ai"] = "ai"
    prompt: str
    output: Literal["text", "json"] = "text"


class HttpStep(BaseModel):
    type: Literal["http"] = "http"
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    url: str
    headers: dict[str, str] = {}
    body: str | None = None


class EmailStep(BaseModel):
    type: Literal["email"] = "email"
    to: str
    subject: str
    body: str


class SlackStep(BaseModel):
    type: Literal["slack"] = "slack"
    # A secret's NAME, never its value: definitions are stored in every version and sent to the browser.
    secret: str = Field(pattern=r"^[A-Z][A-Z0-9_]{0,63}$",
                        description="Name of the stored secret holding the Slack webhook URL")
    text: str


class FilterStep(BaseModel):
    type: Literal["filter"] = "filter"
    left: str
    op: Literal["==", "!=", ">", "<", "contains", "exists"]
    right: str | None = None


Step = Annotated[
    Union[WebhookTrigger, ScheduleTrigger, AIStep, HttpStep, EmailStep, SlackStep, FilterStep],
    Field(discriminator="type"),
]

TRIGGER_TYPES = {"webhook", "schedule"}


class WorkflowDefinition(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    steps: list[Step] = Field(min_length=2, max_length=10)


_TEMPLATE = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")
_STEP_REF = re.compile(r"^steps\.(\d+)(\..+)?$")


def _strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _strings(v)]
    return []


def validate_workflow(defn: WorkflowDefinition) -> list[str]:
    """Rules the schema can't express. An empty list means the workflow is valid."""
    errors: list[str] = []
    if defn.steps[0].type not in TRIGGER_TYPES:
        errors.append("Step 0 must be a webhook or schedule trigger")
    for i, step in enumerate(defn.steps):
        if i > 0 and step.type in TRIGGER_TYPES:
            errors.append(f"Step {i}: only step 0 can be a trigger")
        for text in _strings(step.model_dump()):
            for ref in _TEMPLATE.findall(text):
                shown = "{{" + ref + "}}"
                root = ref.split(".", 1)[0]
                if root in ("trigger", "secrets"):
                    continue
                m = _STEP_REF.match(ref)
                if not m:
                    errors.append(f"Step {i}: unknown template {shown}")
                elif not 1 <= int(m.group(1)) < i:
                    errors.append(f"Step {i}: {shown} refers to a step that hasn't run yet")
    return errors
