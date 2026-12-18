import pytest

DEF = {"name": "Billing", "steps": [{"type": "webhook", "provider": "stripe"},
       {"type": "slack", "secret": "SLACK", "text": "Payment failed"}]}


def test_create_then_update_bumps_version(client, auth_a):
    r = client.post("/workflows", json={"definition": DEF}, headers=auth_a)
    assert r.status_code == 201 and r.json()["version"] == 1
    wid = r.json()["id"]
    r = client.put(f"/workflows/{wid}", json={"definition": {**DEF, "name": "Billing 2"}}, headers=auth_a)
    assert r.json()["version"] == 2 and r.json()["name"] == "Billing 2"
    assert client.get(f"/workflows/{wid}", headers=auth_a).json()["version"] == 2


def test_invalid_definition_422(client, auth_a):
    bad = {**DEF, "steps": [DEF["steps"][1], DEF["steps"][0]]}
    r = client.post("/workflows", json={"definition": bad}, headers=auth_a)
    assert r.status_code == 422 and "Step 0 must be a webhook or schedule trigger" in r.json()["detail"]


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_other_users_workflow_is_404(client, auth_a, auth_b, method):  # Review Focus 3
    wid = client.post("/workflows", json={"definition": DEF}, headers=auth_a).json()["id"]
    kwargs = {"json": {"definition": DEF}} if method == "put" else {}
    assert getattr(client, method)(f"/workflows/{wid}", headers=auth_b, **kwargs).status_code == 404


def test_list_only_own(client, auth_a, auth_b):
    client.post("/workflows", json={"definition": DEF}, headers=auth_a)
    assert client.get("/workflows", headers=auth_b).json() == []
    assert len(client.get("/workflows", headers=auth_a).json()) == 1


def test_delete(client, auth_a):
    wid = client.post("/workflows", json={"definition": DEF}, headers=auth_a).json()["id"]
    assert client.delete(f"/workflows/{wid}", headers=auth_a).status_code == 204
    assert client.get(f"/workflows/{wid}", headers=auth_a).status_code == 404
