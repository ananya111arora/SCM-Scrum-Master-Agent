import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.orchestrator import get_orchestrator


@pytest.fixture
def client(orchestrator):
    app.dependency_overrides[get_orchestrator] = lambda: orchestrator
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_endpoints(client):
    assert client.get("/sprint/current").json()["name"] == "Sprint 24"
    assert len(client.get("/sprint/issues").json()) == 12
    assert client.get("/sprint/metrics").json()["total_story_points"] == 67
    assert client.get("/sprint/risks").json()["counts"]["HIGH"] >= 1
    assert client.get("/sprint/capacity").json()["imbalance_detected"] is True
    a = client.post("/sprint/analyze").json()
    assert a["sprint"] == "Sprint 24" and a["recommendations"]
    s = client.get("/sprint/analyze/summary").json()
    assert s["capacity_risk"] is True and s["blockers"] == 3
    assert "DAILY SPRINT" in client.get("/reports/daily").text
    assert client.post("/scrum/chat", json={"question": "Show me the blockers"}).status_code == 200


def test_action_approval_flow(client):
    actions = client.get("/actions").json()
    aid = actions[0]["id"]
    assert client.post(f"/actions/{aid}/reject").json()["status"] == "REJECTED"
    assert client.post("/actions/nope/approve").status_code == 404