import pytest
from pydantic import ValidationError

from app.workflows.schema import WorkflowDefinition, validate_workflow


def wf(*steps):
    return WorkflowDefinition(name="t", steps=list(steps))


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


def test_forward_reference_rejected():  # Review Focus 1
    d = wf(HOOK, {"type": "ai", "prompt": "{{steps.2.output}}"},
           {"type": "slack", "secret": "S", "text": "hi"})
    assert "Step 1: {{steps.2.output}} refers to a step that hasn't run yet" in validate_workflow(d)


def test_self_reference_rejected():  # Review Focus 1
    d = wf(HOOK, {"type": "ai", "prompt": "{{steps.1.output}}"})
    assert "Step 1: {{steps.1.output}} refers to a step that hasn't run yet" in validate_workflow(d)


@pytest.mark.parametrize("bad", ["{{user.email}}", "{{step.1.output}}"])
def test_unknown_root_rejected(bad):  # Review Focus 2
    d = wf(HOOK, {"type": "ai", "prompt": bad})
    assert f"Step 1: unknown template {bad}" in validate_workflow(d)


def test_invalid_cron_raises():
    with pytest.raises(ValidationError):
        wf({"type": "schedule", "cron": "every day"}, {"type": "ai", "prompt": "x"})


@pytest.mark.parametrize("bad", ["https://hooks.slack.com/services/T/B/XYZ", "slack billing", ""])
def test_slack_secret_must_be_a_name(bad):  # review I3
    with pytest.raises(ValidationError):
        wf(HOOK, {"type": "slack", "secret": bad, "text": "hi"})
