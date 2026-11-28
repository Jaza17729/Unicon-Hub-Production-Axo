from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.repositories import MemoryRepository
from app.education import EXERCISES

A = {"Authorization": "Bearer dev-student-a"}
B = {"Authorization": "Bearer dev-student-b"}

@pytest.fixture
def client():
    multi = replace(EXERCISES[0], id="test-multi", answer_type="multi_choice", answer=(0, 2))
    return TestClient(create_app(Settings(mode="test"), repository=MemoryRepository((*EXERCISES, multi))))

def body(**kw):
    return {"attempt_id":"one", "exercise_id":"demo-suma-001", "answer":1, "hints_used":0, "duration_ms":10, **kw}

def session(c, exercise="demo-suma-001", headers=A):
    r=c.post("/api/v1/practice-sessions",json={"exercise_id":exercise},headers=headers)
    assert r.status_code==201
    return r.json()["session_id"]

@pytest.mark.parametrize("exercise,answer",[("demo-suma-001",1),("demo-resta-001",7),("demo-resta-001",7.0),("demo-lectura-datos-001"," HUERTO "),("test-multi",[2,0])])
def test_formats(client,exercise,answer):
    r=client.post("/api/v1/attempts",json=body(exercise_id=exercise,answer=answer),headers=A)
    assert r.status_code==200 and r.json()["correct"]

@pytest.mark.parametrize("exercise,answer",[("demo-suma-001",True),("demo-suma-001",1.0),("demo-suma-001","1"),("demo-suma-001",-1),("demo-suma-001",3),("demo-resta-001","7"),("demo-resta-001",False),("demo-lectura-datos-001",7),("demo-lectura-datos-001"," "),("test-multi",[True]),("test-multi",[0,0]),("test-multi",[3]),("test-multi",[])])
def test_invalid_formats(client,exercise,answer):
    assert client.post("/api/v1/attempts",json=body(exercise_id=exercise,answer=answer),headers=A).status_code==422
    assert client.get("/api/v1/me/progress",headers=A).json()["attempts"]==0

def test_sessions(client):
    x,y=session(client),session(client)
    path="/api/v1/exercises/demo-suma-001/hint"
    assert client.post(path,json={"session_id":x,"hint_index":1},headers=A).status_code==400
    first=client.post(path,json={"session_id":x,"hint_index":0},headers=A)
    assert first.status_code==200
    assert client.post(path,json={"session_id":x,"hint_index":0},headers=A).json()==first.json()
    assert client.post(path,json={"session_id":x,"hint_index":0},headers=B).status_code==404
    assert client.post("/api/v1/attempts",json=body(session_id=x),headers=A).status_code==400
    assert client.post("/api/v1/attempts",json=body(session_id=y),headers=A).json()["xp_awarded"]==10
    assert client.post(path,json={"session_id":y,"hint_index":0},headers=A).status_code==409
    assert client.post("/api/v1/attempts",json=body(session_id=x,hints_used=1,attempt_id="two"),headers=A).json()["xp_awarded"]==0
    assert client.post("/api/v1/attempts",json=body(session_id=x,attempt_id="three"),headers=B).status_code==404

def test_learning_and_reward(client):
    wrong=client.post("/api/v1/attempts",json=body(answer=0),headers=A).json()
    assert not wrong["correct"]
    first=client.post("/api/v1/attempts",json=body(attempt_id="two"),headers=A).json()
    assert first["xp_awarded"]==10
    assert client.post("/api/v1/attempts",json=body(attempt_id="two"),headers=A).json()==first
    assert client.post("/api/v1/attempts",json=body(attempt_id="two",answer=0),headers=A).status_code==409
    assert client.post("/api/v1/attempts",json=body(attempt_id="three"),headers=A).json()["xp_awarded"]==0
    p=client.get("/api/v1/me/progress",headers=A).json()
    assert (p["attempts"],p["correct"],p["xp"],len(p["history"]))==(3,2,10,3)
    assert client.get("/api/v1/me/progress",headers=B).json()["history"]==[]

def test_concurrent_distinct_attempts(client):
    def send(i):
        return client.post("/api/v1/attempts",json=body(attempt_id=f"parallel-{i}"),headers=A)
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses=list(pool.map(send,range(24)))
    assert all(r.status_code==200 for r in responses)
    assert sum(r.json()["xp_awarded"] for r in responses)==10
    p=client.get("/api/v1/me/progress",headers=A).json()
    assert p["attempts"]==24 and len(p["history"])==24

@pytest.mark.parametrize("repository",[None,MemoryRepository()])
def test_production_fails(repository):
    with pytest.raises(ValueError):
        create_app(Settings(mode="production",auth_mode="external"),repository=repository)

def test_unconfigured_external():
    with pytest.raises(ValueError): create_app(Settings(auth_mode="external"))

def test_cors_and_openapi(client):
    c=TestClient(create_app(Settings(cors_origins=("http://localhost:5173",))))
    assert c.options("/api/v1/attempts",headers={"Origin":"http://localhost:5173","Access-Control-Request-Method":"POST"}).headers["access-control-allow-origin"]=="http://localhost:5173"
    assert "access-control-allow-origin" not in c.options("/api/v1/attempts",headers={"Origin":"https://unknown.invalid","Access-Control-Request-Method":"POST"}).headers
    assert "/api/v1/practice-sessions" in client.get("/openapi.json").json()["paths"]
    for ex in client.get("/api/v1/exercises",headers=A).json()["exercises"]:
        assert not ({"answer","hints","grading_rules"}&ex.keys())


def test_wrong_session_exercise_and_sequential_hints(client):
    sid=session(client)
    assert client.post("/api/v1/exercises/demo-resta-001/hint",json={"session_id":sid,"hint_index":0},headers=A).status_code==404
    path="/api/v1/exercises/demo-suma-001/hint"
    def send(_): return client.post(path,json={"session_id":sid,"hint_index":0},headers=A)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(send,range(16)))
    assert all(r.status_code==200 for r in results)
    assert client.post(path,json={"session_id":sid,"hint_index":1},headers=A).status_code==200
    r=client.post("/api/v1/attempts",json=body(session_id=sid,hints_used=2),headers=A)
    assert r.json()["xp_awarded"]==6
    assert client.post("/api/v1/attempts",json=body(session_id=sid,hints_used=2),headers=A).json()==r.json()


def test_numeric_idempotency_and_reward_ownership(client):
    data=body(exercise_id="demo-resta-001",answer=7)
    assert client.post("/api/v1/attempts",json=data,headers=A).json()["xp_awarded"]==10
    assert client.post("/api/v1/attempts",json={**data,"answer":7.0},headers=A).status_code==409
    assert client.post("/api/v1/attempts",json=data,headers=B).json()["xp_awarded"]==10


def test_security_openapi_and_memory_guard(client):
    schema=client.get("/openapi.json").json()
    assert "HTTPBearer" in schema["components"]["securitySchemes"]
    with pytest.raises(ValueError,match="Memory persistence"):
        create_app(Settings(mode="production",auth_mode="external"),repository=MemoryRepository())
