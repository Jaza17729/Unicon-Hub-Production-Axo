import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.skills import QUESTIONS as DIAGNOSTIC
from app.comprehension import QUESTIONS as CHECKS
from app.education import EXERCISES

A={"Authorization":"Bearer dev-student-a"}
B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def client(): return TestClient(create_app(Settings(mode="test")))

def diagnostic(c,perfect=False):
    sid=c.post("/api/v1/diagnostics",json={"request_id":"adaptive"},headers=A).json()["id"]
    for q in DIAGNOSTIC:
        answer=q["answer"] if perfect or q["area"]=="lectura" else (q["answer"]+1)%len(q["options"])
        assert c.post(f"/api/v1/diagnostics/{sid}/answers",json={"question_id":q["id"],"answer":answer},headers=A).status_code==200

def rec(c,headers=A):
    r=c.get("/api/v1/me/recommendations",headers=headers)
    assert r.status_code==200
    return r.json()

def check(c,q,correct=True,key="check"):
    r=c.post("/api/v1/comprehension-attempts",json={"attempt_id":key,"question_id":q.id,"answer":q.answer if correct else (q.answer+1)%len(q.options)},headers=A)
    assert r.status_code==200
    return r.json()

def practice(c,e,hints=0,correct=True,key="practice"):
    sid=c.post("/api/v1/practice-sessions",json={"exercise_id":e.id},headers=A).json()["session_id"]
    for index in range(hints):
        assert c.post(f"/api/v1/exercises/{e.id}/hint",json={"session_id":sid,"hint_index":index},headers=A).status_code==200
    body={"attempt_id":key,"exercise_id":e.id,"session_id":sid,"answer":e.answer if correct else (e.answer+1)%len(e.options),"hints_used":hints,"duration_ms":1000}
    r=c.post("/api/v1/attempts",json=body,headers=A)
    assert r.status_code==200
    assert c.post("/api/v1/attempts",json=body,headers=A).json()==r.json()
    return r.json()

def test_complete_diagnostic_lesson_check_exercise_flow(client):
    assert rec(client)["action"]=="take_diagnostic"
    diagnostic(client)
    initial=rec(client)
    assert initial["action"]=="view_lesson" and initial["skill_id"]=="suma"
    assert initial["sequence"]==["explanation","worked_example","comprehension"]
    lesson=client.get("/api/v1/lessons/"+initial["lesson_id"],headers=A).json()
    assert lesson["explanation"] and lesson["worked_examples"][0]["steps"]
    public=client.get(f"/api/v1/lessons/{lesson['id']}/comprehension",headers=A).json()["questions"]
    assert all("answer" not in q for q in public)
    q=next(q for q in CHECKS if q.lesson_id==lesson["id"])
    check(client,q,False)
    assert rec(client)["action"]=="review_alternative_explanation"
    check(client,q,key="second-check")
    ready=rec(client)
    assert ready["action"]=="practice_exercise" and not ready["mastery_awarded"]
    e=next(e for e in EXERCISES if e.id==ready["exercise_id"])
    result=practice(client,e)
    assert result["correct"] and result["feedback"] and result["progress"]["attempts"]==1
    after=rec(client)
    assert after==rec(client)
    assert {e["source"] for e in after["evidence"]}=={"diagnostic","comprehension","practice"}
    assert not client.get("/api/v1/skills/suma",headers=A).json()["mastery"]
    assert rec(client,B)["action"]=="take_diagnostic"
    assert client.get("/api/v1/me/progress",headers=B).json()["attempts"]==0

@pytest.mark.parametrize("skill",["fracciones","inferencia"])
def test_new_demo_exercise_links_and_adaptive_resume(client,skill):
    diagnostic(client,perfect=True)
    lesson=client.get("/api/v1/lessons",params={"skill_id":skill},headers=A).json()["lessons"][0]
    assert lesson["synthetic"] and lesson["exercise_ids"]
    q=next(q for q in CHECKS if q.lesson_id==lesson["id"])
    check(client,q)
    recommendation=rec(client)
    assert recommendation["action"]=="practice_exercise" and recommendation["skill_id"]==skill
    exercise=client.get("/api/v1/exercises",params={"skill_id":skill},headers=A).json()["exercises"][0]
    assert exercise["synthetic"] and "answer" not in exercise
    e=next(e for e in EXERCISES if e.id==exercise["id"])
    practice(client,e,hints=1,correct=False)
    reinforcement=rec(client)
    assert reinforcement["action"]=="review_alternative_explanation"
    assert reinforcement["evidence"][-1]["hints_used"]==1
    check(client,q,key="retry-concept")
    assert rec(client)["action"]=="practice_exercise"
    assert not client.get("/api/v1/skills/"+lesson["node_id"],headers=A).json()["mastery"]


def test_checks_cannot_unlock_locked_node(client):
    diagnostic(client)
    fraction=next(q for q in CHECKS if q.lesson_id=="demo-lesson-fracciones-001")
    check(client,fraction)
    assert client.get("/api/v1/skills/fracciones",headers=A).json()["status"]=="locked"
    assert rec(client)["skill_id"]=="suma"
