import pytest

import json

from app.workflows.generator import GenerationFailed, GenerationResult, llm_schema, generate_workflow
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
    assert fake.calls[0]["model"] == "test-model"


def test_retries_once_with_errors_then_succeeds():
    fake = FakeClient([FWD, GOOD])
    generate_workflow("x", fake)
    assert len(fake.calls) == 2
    assert "refers to a step that hasn't run yet" in str(fake.calls[1]["messages"])


def test_fails_after_second_invalid():
    with pytest.raises(GenerationFailed):
        generate_workflow("x", FakeClient([FWD, FWD]))


def test_generate_endpoint_returns_definition(client, auth_a, fake_llm):
    fake_llm.queue(GOOD)
    r = client.post("/workflows/generate", json={"prompt": "ping slack"}, headers=auth_a)
    assert r.status_code == 200 and r.json()["definition"]["name"] == "w"


def test_unsupported_request_endpoint(client, auth_a, fake_llm):  # Review Focus 4
    fake_llm.queue(GenerationResult(
        workflow=None, unsupported_reason="Reading your Gmail inbox isn't supported yet."))
    r = client.post("/workflows/generate", json={"prompt": "read my gmail inbox"}, headers=auth_a)
    assert r.status_code == 422 and "Gmail" in r.json()["detail"]


def test_prompt_too_long(client, auth_a, fake_llm):
    r = client.post("/workflows/generate", json={"prompt": "a" * 2001}, headers=auth_a)
    assert r.status_code == 422


def test_empty_response_fails_cleanly():
    with pytest.raises(GenerationFailed):
        generate_workflow("x", FakeClient([None]))


def test_schema_uses_only_widely_supported_keywords():
    text = json.dumps(llm_schema())
    assert "oneOf" not in text and "discriminator" not in text and '"const"' not in text
    assert "anyOf" in text and '"enum": ["webhook"]' in text


def test_missing_api_key_returns_503(client, auth_a, monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "llm_api_key", None)
    r = client.post("/workflows/generate", json={"prompt": "ping slack"}, headers=auth_a)
    assert r.status_code == 503 and "LLM_API_KEY" in r.json()["detail"]


def test_openrouter_only_options_sent_only_to_openrouter(monkeypatch):
    from app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "llm_base_url", "https://openrouter.ai/api/v1")
    fake = FakeClient([GOOD])
    generate_workflow("x", fake)
    assert fake.calls[0]["extra_body"] == {"provider": {"require_parameters": True}}

    monkeypatch.setattr(settings, "llm_base_url", "https://generativelanguage.googleapis.com/v1beta/openai/")
    fake = FakeClient([GOOD])
    generate_workflow("x", fake)
    assert "extra_body" not in fake.calls[0]


BAD_BLOCK = '{"workflow": {"name": "w", "steps": [{"type": "webhook"}, {"type": "gmail_read"}]}, "unsupported_reason": null}'


def test_schema_invalid_reply_is_retried():  # review I1
    fake = FakeClient([BAD_BLOCK, GOOD])
    assert generate_workflow("x", fake).name == "w"
    assert len(fake.calls) == 2
    assert "gmail_read" in str(fake.calls[1]["messages"])


def test_schema_invalid_twice_gives_readable_error():  # review I1
    with pytest.raises(GenerationFailed) as e:
        generate_workflow("x", FakeClient([BAD_BLOCK, BAD_BLOCK]))
    assert e.value.errors == ["The AI produced a workflow Quest-AI can't run. Try rephrasing."]


def test_provider_error_returns_502(client, auth_a, fake_llm):  # review I2
    import httpx
    import openai
    req = httpx.Request("POST", "https://llm.example/v1/chat/completions")
    fake_llm.queue(openai.RateLimitError("quota", response=httpx.Response(429, request=req), body=None))
    r = client.post("/workflows/generate", json={"prompt": "ping slack"}, headers=auth_a)
    assert r.status_code == 502 and r.json()["detail"].startswith("AI provider unavailable")


def test_client_has_bounded_timeout(monkeypatch):  # review I2
    from app.config import get_settings
    from app.workflows.generator import get_llm_client
    monkeypatch.setattr(get_settings(), "llm_api_key", "k")
    c = get_llm_client()
    assert c.timeout == 60 and c.max_retries == 1
