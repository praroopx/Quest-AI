import pytest

from app.workflows.generator import GenerationFailed, GenerationResult, generate_workflow
from app.workflows.schema import WorkflowDefinition
from tests.conftest import FakeClient

GOOD = GenerationResult(workflow=WorkflowDefinition(name="w", steps=[
    {"type": "webhook"}, {"type": "slack", "secret": "S", "text": "hi"}]), unsupported_reason=None)
FWD = GenerationResult(workflow=WorkflowDefinition(name="w", steps=[
    {"type": "webhook"}, {"type": "ai", "prompt": "{{steps.2.output}}"},
    {"type": "slack", "secret": "S", "text": "x"}]), unsupported_reason=None)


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


def test_generate_endpoint_returns_definition(client, auth_a, fake_claude):
    fake_claude.queue(GOOD)
    r = client.post("/workflows/generate", json={"prompt": "ping slack"}, headers=auth_a)
    assert r.status_code == 200 and r.json()["definition"]["name"] == "w"


def test_unsupported_request_endpoint(client, auth_a, fake_claude):  # Review Focus 4
    fake_claude.queue(GenerationResult(
        workflow=None, unsupported_reason="Reading your Gmail inbox isn't supported yet."))
    r = client.post("/workflows/generate", json={"prompt": "read my gmail inbox"}, headers=auth_a)
    assert r.status_code == 422 and "Gmail" in r.json()["detail"]


def test_prompt_too_long(client, auth_a):
    r = client.post("/workflows/generate", json={"prompt": "a" * 2001}, headers=auth_a)
    assert r.status_code == 422
