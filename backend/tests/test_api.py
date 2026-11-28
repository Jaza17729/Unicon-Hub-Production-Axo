from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.auth import MockAuthenticator

@pytest.fixture
def client():
    return TestClient(create_app(Settings(mode="test")))

def auth(token="dev-student-a"):
    return {"Authorization": "Bearer " + token}

def attempt(**kwargs):
    return {"attempt_id": "a-1", "exercise_id": "demo-suma-001", "answer": 1, "hints_used": 0, "duration_ms": 1000, **kwargs}

def test_health_and_production():
    c = TestClient(create_app(Settings(mode="test")))
    assert c.get("/health").json() == {"status": "ok", "mode": "test", "persistence": "memory", "authentication": "mock"}
    with pytest.raises(ValueError): Settings(mode="production", auth_mode="mock")
    with pytest.raises(ValueError): create_app(Settings(mode="production", auth_mode="external"), authenticator=MockAuthenticator())
    with pytest.raises(ValueError): create_app(Settings(mode="production", auth_mode="external"))

def test_auth(client):
    assert client.get("/api/v1/exercises").status_code == 401
    assert client.get("/api/v1/exercises", headers=auth("invalid")).status_code == 401
    assert client.get("/api/v1/exercises", headers=auth("dev-no-access")).status_code == 403
    assert client.get("/api/v1/exercises", headers=auth()).status_code == 200

def test_filters_and_privacy(client):
    data = client.get("/api/v1/exercises", params={"skill_id":"suma", "difficulty":1, "limit":1}, headers=auth()).json()["exercises"]
    assert len(data) == 1 and data[0]["id"] == "demo-suma-001"
    assert "answer" not in data[0] and "hints" not in data[0]
    assert len(client.get("/api/v1/exercises", params={"node_id":"lectura-1a", "subject":"lectura"}, headers=auth()).json()["exercises"]) == 1
    assert client.get("/api/v1/exercises", params={"difficulty":9}, headers=auth()).status_code == 422

def test_attempts_isolation_idempotency_and_conflicts(client):
    first = client.post("/api/v1/attempts", json=attempt(), headers=auth())
    assert first.status_code == 200 and first.json()["correct"] and first.json()["xp_awarded"] == 10
    assert client.post("/api/v1/attempts", json=attempt(), headers=auth()).json() == first.json()
    assert client.post("/api/v1/attempts", json=attempt(answer=0), headers=auth()).status_code == 409
    wrong = client.post("/api/v1/attempts", json=attempt(attempt_id="a-2", answer=0), headers=auth()).json()
    assert not wrong["correct"] and wrong["xp_awarded"] == 0 and wrong["progress"]["attempts"] == 2
    assert client.get("/api/v1/me/progress", headers=auth("dev-student-b")).json()["xp"] == 0
    assert client.post("/api/v1/attempts", json=attempt(answer=0), headers=auth("dev-student-b")).status_code == 200

def test_hints(client):
    path = "/api/v1/exercises/demo-suma-001/hint"
    assert client.post(path, json={"hint_index":1}, headers=auth()).status_code == 400
    assert client.post(path, json={"hint_index":0}, headers=auth()).json()["has_more"]
    assert client.post(path, json={"hint_index":0}, headers=auth()).status_code == 200
    assert client.post("/api/v1/attempts", json=attempt(), headers=auth()).status_code == 400
    result = client.post("/api/v1/attempts", json=attempt(hints_used=1), headers=auth()).json()
    assert result["xp_awarded"] == 8
    sid = client.post("/api/v1/practice-sessions", json={"exercise_id":"demo-suma-001"}, headers=auth()).json()["session_id"]
    client.post(path, json={"hint_index":0,"session_id":sid}, headers=auth())
    assert client.post(path, json={"hint_index":1,"session_id":sid}, headers=auth()).json()["has_more"] is False
    assert client.post(path, json={"hint_index":2}, headers=auth()).status_code == 400

def test_validation_and_missing(client):
    for patch in ({"answer": 7}, {"duration_ms": -1}, {"hints_used": True}, {"attempt_id":""}, {"extra":1}):
        assert client.post("/api/v1/attempts", json=attempt(**patch), headers=auth()).status_code == 422
    assert client.post("/api/v1/attempts", json=attempt(exercise_id="missing"), headers=auth()).status_code == 404
    assert client.post("/api/v1/exercises/missing/hint", json={"hint_index":0}, headers=auth()).status_code == 404

def test_concurrent_retries(client):
    def send(_): return client.post("/api/v1/attempts", json=attempt(), headers=auth()).json()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(send, range(20)))
    assert all(result == results[0] for result in results)
    assert client.get("/api/v1/me/progress", headers=auth()).json()["attempts"] == 1
    assert client.get("/api/v1/me/progress", headers=auth()).json()["xp"] == 10
