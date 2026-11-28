from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.skills import VERSION,QUESTIONS

T={"Authorization":"Bearer dev-teacher-a"};U={"Authorization":"Bearer dev-teacher-b"}
A={"Authorization":"Bearer dev-student-a"};B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def setup():
    c=TestClient(create_app(Settings(mode="test")))
    cid=c.post("/api/v1/classrooms",headers=T,json={"name":"Assignments demo"}).json()["id"]
    code=c.post(f"/api/v1/classrooms/{cid}/invitations",headers=T,json={}).json()["code"]
    c.post("/api/v1/classrooms/join",headers=A,json={"code":code})
    return c,cid

def payload(**kw): return {"request_id":"r1","resource_type":"exercise","resource_id":"demo-suma-001","instructions":"Practica con calma.",**kw}

def assign(c,cid,**kw):
    r=c.post(f"/api/v1/classrooms/{cid}/assignments",headers=T,json=payload(**kw));assert r.status_code==201
    return r.json()

def mine(c): return c.get("/api/v1/me/assignments",headers=A).json()["assignments"]

def practice(c,key="p",correct=True):
    body={"attempt_id":key,"exercise_id":"demo-suma-001","answer":1 if correct else 0,"hints_used":0,"duration_ms":1}
    assert c.post("/api/v1/attempts",headers=A,json=body).status_code==200

@pytest.mark.parametrize("kind,rid",[("diagnostic",VERSION),("skill","suma"),("skill","inferencia"),("lesson","demo-lesson-suma-001"),("exercise","demo-suma-001"),("comprehension","demo-check-suma-001")])
def test_references_and_creation(setup,kind,rid):
    c,cid=setup;a=assign(c,cid,resource_type=kind,resource_id=rid)
    assert a["resource_type"]==kind and a["teacher_id"]=="teacher-a" and a["status"]=="active"
    assert mine(c)[0]["progress"]["status"]=="not_started"
    assert c.get(f"/api/v1/classrooms/{cid}/assignments",headers=T).json()["assignments"]==[a]

@pytest.mark.parametrize("kind",["diagnostic","skill","lesson","exercise","comprehension"])
def test_missing_resource(setup,kind):
    c,cid=setup
    assert c.post(f"/api/v1/classrooms/{cid}/assignments",headers=T,json=payload(resource_type=kind,resource_id="missing")).status_code==404

@pytest.mark.parametrize("patch",[{"resource_type":"unknown"},{"request_id":""},{"instructions":"x"*2001},{"due_at":"2000-01-01T00:00:00Z"},{"due_at":"2099-01-01T00:00:00"},{"due_at":True},{"teacher_id":"teacher-b"}])
def test_validation(setup,patch):
    c,cid=setup
    assert c.post(f"/api/v1/classrooms/{cid}/assignments",headers=T,json=payload(**patch)).status_code==422

def test_idempotent_and_concurrent(setup):
    c,cid=setup
    def send(_): return c.post(f"/api/v1/classrooms/{cid}/assignments",headers=T,json=payload()).json()
    with ThreadPoolExecutor(max_workers=8) as pool: rows=list(pool.map(send,range(16)))
    assert all(r==rows[0] for r in rows) and len(mine(c))==1
    assert c.post(f"/api/v1/classrooms/{cid}/assignments",headers=T,json=payload(instructions="changed")).status_code==409

def test_progress_prior_evidence_no_xp_side_effect(setup):
    c,cid=setup;practice(c,"before")
    a=assign(c,cid)
    assert mine(c)[0]["progress"]["status"]=="not_started"
    practice(c,"after-wrong",False)
    assert mine(c)[0]["progress"]["status"]=="in_progress"
    practice(c,"after-correct")
    before=c.get("/api/v1/me/progress",headers=A).json()
    assert mine(c)[0]["progress"]["status"]=="completed"
    s=c.get(f"/api/v1/classrooms/{cid}/assignments/{a['id']}/statistics",headers=T).json()
    assert s["completion_rate"]==1 and s["completed_students"]==1
    assert not s["students"][0]["mastery_awarded"] and s["students"][0]["xp_awarded"]==0
    assert c.get("/api/v1/me/progress",headers=A).json()==before
    assert before["xp"]==10
    assert not c.get("/api/v1/skills/suma",headers=A).json()["mastery"]

@pytest.mark.parametrize("kind,rid",[("lesson","demo-lesson-suma-001"),("comprehension","demo-check-suma-001")])
def test_conceptual_evidence(setup,kind,rid):
    c,cid=setup;assign(c,cid,resource_type=kind,resource_id=rid)
    c.post("/api/v1/comprehension-attempts",headers=A,json={"attempt_id":"wrong","question_id":"demo-check-suma-001","answer":1})
    assert mine(c)[0]["progress"]["status"]=="in_progress"
    c.post("/api/v1/comprehension-attempts",headers=A,json={"attempt_id":"correct","question_id":"demo-check-suma-001","answer":0})
    assert mine(c)[0]["progress"]["status"]=="completed"
    assert c.get("/api/v1/me/progress",headers=A).json()["xp"]==0

def test_diagnostic_and_skill_evidence(setup):
    c,cid=setup;assign(c,cid,resource_type="diagnostic",resource_id=VERSION)
    sid=c.post("/api/v1/diagnostics",headers=A,json={"request_id":"diag"}).json()["id"]
    assert mine(c)[0]["progress"]["status"]=="in_progress"
    for q in QUESTIONS:
        assert c.post(f"/api/v1/diagnostics/{sid}/answers",headers=A,json={"question_id":q["id"],"answer":q["answer"]}).status_code==200
    assert mine(c)[0]["progress"]["status"]=="completed"
    assign(c,cid,request_id="skill",resource_type="skill",resource_id="suma")
    practice(c)
    assert mine(c)[1]["progress"]["status"]=="completed"

def test_permissions_membership_and_cross_classroom(setup):
    c,cid=setup;a=assign(c,cid)
    path=f"/api/v1/classrooms/{cid}/assignments"
    assert c.post(path,headers=A,json=payload()).status_code==403
    assert c.post(path,headers=U,json=payload()).status_code==404
    assert c.get(path,headers=U).status_code==404
    assert c.get(path,headers=A).status_code==403
    assert c.get(path+f"/{a['id']}/statistics",headers=U).status_code==404
    assert c.get(path+f"/{a['id']}/statistics",headers=A).status_code==403
    assert c.get("/api/v1/me/assignments",headers=B).json()["assignments"]==[]
    assert c.get("/api/v1/me/assignments",headers=T).status_code==403
    assert c.get("/api/v1/me/assignments").status_code==401
    other=c.post("/api/v1/classrooms",headers=T,json={"name":"Other"}).json()["id"]
    assert c.get(f"/api/v1/classrooms/{other}/assignments/{a['id']}/statistics",headers=T).status_code==404
    c.delete(f"/api/v1/classrooms/{cid}/membership",headers=A)
    assert mine(c)==[]
    assert c.get(path+f"/{a['id']}/statistics",headers=T).json()["completion_rate"] is None
