from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.main import create_app
from app.config import Settings
from app.comprehension import QUESTIONS, QuestionPrivate, MemoryQuestionRepository, MemoryCheckAttemptRepository
from app.lessons import DEMO_LESSONS, MemoryLessonRepository

A={"Authorization":"Bearer dev-student-a"}
B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def client(): return TestClient(create_app(Settings(mode="test")))

def body(**kw): return {"attempt_id":"check-1","question_id":QUESTIONS[0].id,"answer":0,**kw}

def test_query_privacy(client):
    for q in QUESTIONS:
        r=client.get(f"/api/v1/lessons/{q.lesson_id}/comprehension",headers=A)
        assert r.status_code==200
        question=r.json()["questions"][0]
        assert set(question)=={"id","lesson_id","prompt","options","synthetic"}
        assert question["id"]==q.id and len(question["options"])>=2
    assert client.get("/api/v1/lessons/missing/comprehension",headers=A).status_code==404
    schema=client.get("/openapi.json").json()["components"]["schemas"]
    assert "QuestionPrivate" not in schema

@pytest.mark.parametrize("q",QUESTIONS)
def test_correct_incorrect_and_no_mastery(client,q):
    before=client.get("/api/v1/me/progress",headers=A).json()
    skills=client.get("/api/v1/skills",headers=A).json()
    correct=client.post("/api/v1/comprehension-attempts",json=body(question_id=q.id,answer=q.answer),headers=A)
    assert correct.status_code==200 and correct.json()["correct"]
    assert correct.json()["mastery_awarded"] is False
    assert "answer" not in correct.json()
    if q==QUESTIONS[0]:
        assert correct.json()["recommendation"]["action"]=="practice_exercise"
        assert correct.json()["recommendation"]["exercise_id"]=="demo-suma-001"
    else:
        assert correct.json()["recommendation"]["action"]=="practice_exercise"
        assert correct.json()["recommendation"]["exercise_id"] in {"demo-fracciones-001","demo-inferencia-001"}
    wrong=client.post("/api/v1/comprehension-attempts",json=body(attempt_id="check-2",question_id=q.id,answer=(q.answer+1)%len(q.options)),headers=A)
    assert not wrong.json()["correct"] and wrong.json()["feedback"]
    assert wrong.json()["recommendation"]["action"]=="review_alternative_explanation"
    assert client.get("/api/v1/me/progress",headers=A).json()==before
    assert client.get("/api/v1/skills",headers=A).json()==skills

@pytest.mark.parametrize("patch",[{"answer":True},{"answer":0.0},{"answer":"0"},{"answer":-1},{"answer":3},{"answer":[]},{"attempt_id":""},{"owner":"student-b"},{"question_id":""}])
def test_strict_validation(client,patch):
    assert client.post("/api/v1/comprehension-attempts",json=body(**patch),headers=A).status_code==422
    assert client.get("/api/v1/me/comprehension-attempts",headers=A).json()=={"attempts":[]}

def test_idempotency_and_isolation(client):
    r=client.post("/api/v1/comprehension-attempts",json=body(),headers=A)
    assert client.post("/api/v1/comprehension-attempts",json=body(),headers=A).json()==r.json()
    assert client.post("/api/v1/comprehension-attempts",json=body(answer=1),headers=A).status_code==409
    assert len(client.get("/api/v1/me/comprehension-attempts",headers=A).json()["attempts"])==1
    assert client.get("/api/v1/me/comprehension-attempts",headers=B).json()["attempts"]==[]
    assert client.post("/api/v1/comprehension-attempts",json=body(answer=1),headers=B).status_code==200
    assert client.post("/api/v1/comprehension-attempts",json=body(attempt_id="retry-learning",answer=0),headers=A).status_code==200
    assert len(client.get("/api/v1/me/comprehension-attempts",headers=A).json()["attempts"])==2
    assert client.post("/api/v1/comprehension-attempts",json=body(question_id="missing"),headers=A).status_code==404

@pytest.mark.parametrize("method,path,payload",[("get","/api/v1/lessons/demo-lesson-suma-001/comprehension",None),("get","/api/v1/me/comprehension-attempts",None),("post","/api/v1/comprehension-attempts",body())])
def test_auth(client,method,path,payload):
    kwargs={"json":payload} if payload is not None else {}
    assert client.request(method,path,**kwargs).status_code==401
    assert client.request(method,path,headers={"Authorization":"Bearer invalid"},**kwargs).status_code==401
    assert client.request(method,path,headers={"Authorization":"Bearer dev-no-access"},**kwargs).status_code==403

def test_concurrent_retries(client):
    with ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda _:client.post("/api/v1/comprehension-attempts",json=body(),headers=A).json(),range(20)))
    assert all(r==results[0] for r in results)
    assert len(client.get("/api/v1/me/comprehension-attempts",headers=A).json()["attempts"])==1

@pytest.mark.parametrize("examples,action",[(True,"review_worked_example"),(False,"review_explanation")])
def test_feedback_fallback(examples,action):
    lesson=DEMO_LESSONS[0].model_copy(update={"alternative_explanations":(),"worked_examples":DEMO_LESSONS[0].worked_examples if examples else ()})
    c=TestClient(create_app(Settings(mode="test"),lesson_repository=MemoryLessonRepository((lesson,))))
    result=c.post("/api/v1/comprehension-attempts",json=body(answer=1),headers=A).json()
    assert result["recommendation"]["action"]==action

def test_private_catalog_validation_and_repository_copies():
    data=QUESTIONS[0].model_dump()
    with pytest.raises(ValidationError): QuestionPrivate(**{**data,"answer":True})
    with pytest.raises(ValidationError): QuestionPrivate(**{**data,"answer":99})
    with pytest.raises(ValueError): MemoryQuestionRepository((QUESTIONS[0],QUESTIONS[0]))
    repo=MemoryCheckAttemptRepository()
    repo.record("u",{"attempt_id":"x"},{"correct":True})
    data=repo.list("u");data[0]["correct"]=False
    assert repo.list("u")[0]["correct"] is True
