from collections import Counter
from dataclasses import replace
import json
import math
import pytest
from fastapi.testclient import TestClient
from app.catalog import load_catalog, content_path, adapt
from app.content_validation import read_json
from app.config import Settings
from app.main import create_app
from app.education import grade, validate_answer, public
from app.repositories import MemoryRepository

A={"Authorization":"Bearer dev-student-a"}


def test_catalog_60_ids_and_filters():
    items=load_catalog();raw=read_json(content_path("exercises.json"))
    assert len(items)==60 and {e.id for e in items}=={e["id"] for e in raw}
    assert Counter(e.subject for e in items)=={"matematicas":30,"lectura":20,"ortografia":10}
    c=TestClient(create_app(Settings()))
    for subject,count in [("math",30),("reading",20),("spelling",10),("ortografia",10)]:
        r=c.get("/api/v1/exercises",headers=A,params={"subject":subject,"limit":100})
        assert r.status_code==200 and len(r.json()["exercises"])==count
    for skill in ("suma","fracciones","inferencia"):
        lesson=c.get("/api/v1/lessons",headers=A,params={"skill_id":skill}).json()["lessons"][0]
        assert lesson["exercise_ids"] and all(not eid.startswith("demo-") for eid in lesson["exercise_ids"])
    assert len(c.get("/api/v1/diagnostics",headers=A).json()["diagnostics"])==0


def test_all_answers_and_public_privacy():
    for e in load_catalog():
        assert grade(e,e.answer)
        payload=public(e)
        assert payload["hint_count"]==len(e.hints)
        assert not {"answer","answer_key","explanation","hints","evidence_paragraphs","tolerance","accepted"}&payload.keys()
        if e.answer_type=="choice":
            assert grade(e,e.choice_ids[e.answer])
            with pytest.raises(ValueError): validate_answer(e,True)
            with pytest.raises(ValueError): validate_answer(e,"unknown-option")
        if e.subject=="ortografia" and e.answer_type=="text":
            assert not grade(e,"".join(c for c in __import__("unicodedata").normalize("NFD",e.answer) if __import__("unicodedata").category(c)!="Mn"))


@pytest.mark.parametrize("answer",[True,"7",float("inf"),float("-inf"),float("nan")])
def test_numeric_strict(answer):
    e=next(e for e in load_catalog() if e.answer_type=="number")
    with pytest.raises(ValueError): grade(e,answer)


def test_tolerance_and_text_flags():
    e=next(e for e in load_catalog() if e.answer_type=="number" and e.tolerance>0)
    assert grade(e,e.answer+e.tolerance/2)
    assert not grade(e,e.answer+e.tolerance*2)
    t=next(e for e in load_catalog() if e.answer_type=="text")
    t=replace(t,accepted=("\u00c1rbol",),answer="\u00c1rbol",case_sensitive=True,strip_accents=False)
    assert grade(t,"\u00c1rbol") and not grade(t,"\u00e1rbol") and not grade(t,"Arbol")
    assert grade(replace(t,case_sensitive=False,strip_accents=True),"  arbol  ")


@pytest.mark.parametrize("mutate",[lambda x:x.append(x[0]),lambda x:x[0].update(subject="invalid"),lambda x:x[0].update(skill_id="inferencia"),lambda x:x[0].update(answer_key={"choice_id":"missing"}),lambda x:x[0].update(hints=[]),lambda x:x[0].update(private="leak")])
def test_invalid_catalog(tmp_path,mutate):
    data=read_json(content_path("exercises.json"));mutate(data)
    file=tmp_path/"bad.json";file.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises((ValueError,KeyError)): load_catalog(file)


def test_real_catalog_choice_api_idempotency_and_sequential_hints():
    c=TestClient(create_app(Settings()))
    e=next(e for e in load_catalog() if e.answer_type=="choice")
    sid=c.post("/api/v1/practice-sessions",headers=A,json={"exercise_id":e.id}).json()["session_id"]
    assert c.post(f"/api/v1/exercises/{e.id}/hint",headers=A,json={"session_id":sid,"hint_index":1}).status_code==400
    assert c.post(f"/api/v1/exercises/{e.id}/hint",headers=A,json={"session_id":sid,"hint_index":0}).status_code==200
    data={"attempt_id":"real","exercise_id":e.id,"session_id":sid,"answer":e.choice_ids[e.answer],"hints_used":1,"duration_ms":100}
    result=c.post("/api/v1/attempts",headers=A,json=data)
    assert result.status_code==200 and result.json()["correct"]
    assert c.post("/api/v1/attempts",headers=A,json=data).json()==result.json()
    assert c.post("/api/v1/attempts",headers=A,json={**data,"answer":e.answer}).status_code==409
    next_try={**data,"session_id":None,"attempt_id":"another","hints_used":0,"answer":e.answer}
    assert c.post("/api/v1/attempts",headers=A,json=next_try).json()["xp_awarded"]==0


def test_spelling_does_not_enter_diagnostic():
    from app.skills import QUESTIONS,NODES
    assert all(q["area"] in {"lectura","matematicas"} for q in QUESTIONS)
    e=next(e for e in load_catalog() if e.subject=="ortografia")
    assert e.node_id is None
    c=TestClient(create_app(Settings()))
    answer=e.choice_ids[e.answer] if e.answer_type=="choice" else e.answer
    r=c.post("/api/v1/attempts",headers=A,json={"attempt_id":"spell","exercise_id":e.id,"answer":answer,"hints_used":0,"duration_ms":1})
    assert r.status_code==200 and r.json()["correct"]


def test_packaged_content_matches_originals():
    from app.catalog import SOURCE_ROOT, DATA_ROOT
    import hashlib
    for name in ("exercises.json","exercise.schema.json","data_demo_teacher_classroom_seed.json","contracts_classroom_analytics.schema.json"):
        if (SOURCE_ROOT/name).exists():
            assert hashlib.sha256((SOURCE_ROOT/name).read_bytes()).digest()==hashlib.sha256((DATA_ROOT/name).read_bytes()).digest()


def test_nonfinite_request_rejected():
    c=TestClient(create_app(Settings()))
    e=next(e for e in load_catalog() if e.answer_type=="number")
    data={"attempt_id":"badnumber","exercise_id":e.id,"answer":float("nan"),"hints_used":0,"duration_ms":1}
    r=c.post("/api/v1/attempts",headers={**A,"Content-Type":"application/json"},content=json.dumps(data))
    assert r.status_code==422


def test_real_catalog_full_learning_and_assignment_flow():
    from app.skills import QUESTIONS
    c=TestClient(create_app(Settings()))
    teacher={"Authorization":"Bearer dev-teacher-a"}
    cid=c.post("/api/v1/classrooms",headers=teacher,json={"name":"Real catalog flow"}).json()["id"]
    code=c.post(f"/api/v1/classrooms/{cid}/invitations",headers=teacher,json={}).json()["code"]
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":code}).status_code==200
    sid=c.post("/api/v1/diagnostics",headers=A,json={"request_id":"full"}).json()["id"]
    for q in QUESTIONS:
        answer=q["answer"] if q["area"]=="lectura" else (q["answer"]+1)%len(q["options"])
        assert c.post(f"/api/v1/diagnostics/{sid}/answers",headers=A,json={"question_id":q["id"],"answer":answer}).status_code==200
    rec=c.get("/api/v1/me/recommendations",headers=A).json()
    assert rec["action"]=="view_lesson" and rec["skill_id"]=="suma"
    lesson=c.get("/api/v1/lessons/"+rec["lesson_id"],headers=A).json()
    assert lesson["explanation"] and lesson["worked_examples"]
    c.post("/api/v1/comprehension-attempts",headers=A,json={"attempt_id":"understood","question_id":"demo-check-suma-001","answer":0})
    rec=c.get("/api/v1/me/recommendations",headers=A).json()
    assert rec["action"]=="practice_exercise" and not rec["exercise_id"].startswith("demo-")
    assignment=c.post(f"/api/v1/classrooms/{cid}/assignments",headers=teacher,json={"request_id":"a","resource_type":"exercise","resource_id":rec["exercise_id"]}).json()
    e=next(e for e in load_catalog() if e.id==rec["exercise_id"])
    answer=e.choice_ids[e.answer] if e.answer_type=="choice" else e.answer
    result=c.post("/api/v1/attempts",headers=A,json={"attempt_id":"learned","exercise_id":e.id,"answer":answer,"hints_used":0,"duration_ms":1})
    assert result.status_code==200 and result.json()["correct"]
    assert c.get("/api/v1/me/assignments",headers=A).json()["assignments"][0]["progress"]["status"]=="completed"
    assert c.get(f"/api/v1/classrooms/{cid}/statistics",headers=teacher).json()["practice"]["attempts"]==1
    assert not c.get("/api/v1/skills/suma",headers=A).json()["mastery"]
