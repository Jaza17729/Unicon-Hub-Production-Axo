import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.skills import QUESTIONS

T={"Authorization":"Bearer dev-teacher-a"}
U={"Authorization":"Bearer dev-teacher-b"}
A={"Authorization":"Bearer dev-student-a"}
B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def setup():
    c=TestClient(create_app(Settings(mode="test")))
    cid=c.post("/api/v1/classrooms",headers=T,json={"name":"Analytics demo"}).json()["id"]
    code=c.post(f"/api/v1/classrooms/{cid}/invitations",headers=T,json={}).json()["code"]
    return c,cid,code

def join(c,code,h):
    assert c.post("/api/v1/classrooms/join",headers=h,json={"code":code}).status_code==200

def stats(c,cid):
    r=c.get(f"/api/v1/classrooms/{cid}/statistics",headers=T)
    assert r.status_code==200
    return r.json()

def start(c,h,key="d"):
    return c.post("/api/v1/diagnostics",headers=h,json={"request_id":key}).json()["id"]

def answer(c,sid,q,h,correct=True):
    assert c.post(f"/api/v1/diagnostics/{sid}/answers",headers=h,json={"question_id":q["id"],"answer":q["answer"] if correct else (q["answer"]+1)%len(q["options"])}).status_code==200

def test_empty_and_no_data(setup):
    c,cid,code=setup
    empty=stats(c,cid)
    assert empty["enrolled_students"]==0 and empty["practice"]["accuracy"] is None
    assert empty["comprehension"]["accuracy"] is None and empty["skills_needing_reinforcement"]==[]
    join(c,code,A)
    data=stats(c,cid)
    assert data["students_without_diagnostic"]==1
    assert all(s["not_evaluated_students"]==1 and s["needs_review_students"]==0 for s in data["skills"])
    own=c.get(f"/api/v1/classrooms/{cid}/students/student-a/progress",headers=T).json()
    assert own["diagnostics"]["data_status"]=="no_data"
    assert own["needs_reinforcement"]==[] and own["evolution"]==[]

def test_partial_diagnostic_is_not_failed_skill(setup):
    c,cid,code=setup;join(c,code,A)
    sid=start(c,A);answer(c,sid,QUESTIONS[0],A,False)
    data=stats(c,cid)
    assert data["diagnostics_started"]==1 and data["diagnostics_completed"]==0
    datos=next(s for s in data["skills"] if s["skill_id"]=="datos")
    assert datos["evaluated_students"]==0 and datos["diagnostic_answers"]==0
    assert datos["diagnostic_accuracy"] is None and datos["needs_review_students"]==0
    individual=c.get(f"/api/v1/classrooms/{cid}/students/student-a/progress",headers=T).json()
    assert individual["diagnostics"]["result"]["answered"]==1
    assert individual["diagnostics"]["data_status"]=="partial"

def test_aggregate_denominators_hints_and_immediate_comprehension(setup):
    c,cid,code=setup;join(c,code,A);join(c,code,B)
    sid=start(c,A)
    for q in QUESTIONS: answer(c,sid,q,A,correct=q["skill"]!="suma")
    check={"attempt_id":"check","question_id":"demo-check-suma-001","answer":0}
    assert c.post("/api/v1/comprehension-attempts",headers=A,json=check).status_code==200
    ps=c.post("/api/v1/practice-sessions",headers=A,json={"exercise_id":"demo-suma-001"}).json()["session_id"]
    c.post("/api/v1/exercises/demo-suma-001/hint",headers=A,json={"session_id":ps,"hint_index":0})
    b={"attempt_id":"p1","exercise_id":"demo-suma-001","session_id":ps,"answer":0,"hints_used":1,"duration_ms":1}
    assert c.post("/api/v1/attempts",headers=A,json=b).status_code==200
    b={**b,"attempt_id":"p2","answer":1}
    assert c.post("/api/v1/attempts",headers=A,json=b).status_code==200
    c.post("/api/v1/attempts",headers=A,json=b)
    result=stats(c,cid)
    assert result["enrolled_students"]==2 and result["students_with_completed_diagnostic"]==1
    assert result["practice"]["attempts"]==2 and result["practice"]["accuracy"]==0.5
    assert result["practice"]["hints_used"]==1 and result["practice"]["student_exercise_pairs"]==1
    suma=next(s for s in result["skills"] if s["skill_id"]=="suma")
    assert (suma["evaluated_students"],suma["not_evaluated_students"],suma["needs_review_students"])==(1,1,1)
    assert suma["diagnostic_answers"]==1 and suma["diagnostic_accuracy"]==0
    assert result["comprehension"]["accuracy"]==1
    assert result["demonstrated_mastery"]["student_node_pairs"]==0
    assert result["evolution"][0]["exercise_attempts"]==2
    individual=c.get(f"/api/v1/classrooms/{cid}/students/student-a/progress",headers=T).json()
    assert individual["comprehension"]["latest_accuracy"]==1 and "suma" in individual["needs_reinforcement"]
    assert all(not n["mastery"] for n in individual["nodes"])
    assert sum(d["exercise_attempts"] for d in individual["evolution"])==2
    assert "answer" not in str(individual.keys())

def test_auth_membership_classroom_isolation(setup):
    c,cid,code=setup;join(c,code,A)
    for suffix in ["statistics","students/student-a/progress"]:
        path=f"/api/v1/classrooms/{cid}/{suffix}"
        assert c.get(path).status_code==401
        assert c.get(path,headers=A).status_code==403
        assert c.get(path,headers=B).status_code==403
        assert c.get(path,headers=U).status_code==404
    path=f"/api/v1/classrooms/{cid}/students/student-b/progress"
    assert c.get(path,headers=T).status_code==404
    other=c.post("/api/v1/classrooms",headers=U,json={"name":"Other"}).json()["id"]
    assert c.get(f"/api/v1/classrooms/{other}/students/student-a/progress",headers=T).status_code==404
    assert stats(c,cid)["enrolled_students"]==1
    c.delete(f"/api/v1/classrooms/{cid}/membership",headers=A)
    assert c.get(f"/api/v1/classrooms/{cid}/students/student-a/progress",headers=T).status_code==404
    assert stats(c,cid)["enrolled_students"]==0

def test_latest_completed_snapshot_not_all_diagnostics_pooled(setup):
    c,cid,code=setup;join(c,code,A)
    for key,correct in [("first",False),("second",True)]:
        sid=start(c,A,key)
        for q in QUESTIONS: answer(c,sid,q,A,correct)
    start(c,A,"third-incomplete")
    result=stats(c,cid)
    assert result["diagnostics_started"]==3 and result["diagnostics_completed"]==2
    assert result["skills_needing_reinforcement"]==[]
    suma=next(s for s in result["skills"] if s["skill_id"]=="suma")
    assert suma["diagnostic_answers"]==1 and suma["diagnostic_accuracy"]==1
