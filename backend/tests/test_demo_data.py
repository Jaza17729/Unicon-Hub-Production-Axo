from copy import deepcopy
import json
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.demo_data import load_demo
from app.catalog import content_path
from app.content_validation import read_json

T={"Authorization":"Bearer dev-seed-teacher"}
S={"Authorization":"Bearer dev-seed-student-01"}
OTHER={"Authorization":"Bearer dev-teacher-a"}
CID="cls-1b-demo-2026"


def test_explicit_repeatable_demo_and_statistics():
    app=create_app(Settings(demo_seed=True));c=TestClient(app)
    assert load_demo(app,Settings())==app.state.demo_report
    r=c.get(f"/api/v1/classrooms/{CID}/statistics",headers=T)
    assert r.status_code==200
    data=r.json();historical=data["historical_synthetic"]
    assert data["enrolled_students"]==45 and data["diagnostics_completed"]==0
    assert historical["summary"]["diagnostics_completed"]==42
    assert historical["activity_grades"]==84 and historical["summarized_attempts"]==84
    assert historical["authentic_attempts_created"]==0 and not historical["mastery_verified"]
    assert app.state.demo_report["summary_differences"]=={}
    assert historical["summary"]["average_lectura_pct"]==67.6
    assert historical["summary"]["average_matematicas_pct"]==62.2
    assert c.get("/api/v1/me/progress",headers=S).json()["attempts"]==0
    assert c.get("/api/v1/me/progress",headers=S).json()["xp"]==0
    assert c.get(f"/api/v1/classrooms/{CID}/statistics",headers=S).status_code==403
    assert c.get(f"/api/v1/classrooms/{CID}/statistics",headers=OTHER).status_code==404
    student=c.get(f"/api/v1/classrooms/{CID}/students/usr-student-demo-43/progress",headers=T).json()
    assert not student["historical_synthetic"]["diagnostic"]["completed"]
    assert student["diagnostics"]["data_status"]=="no_data"
    assert c.get("/api/v1/me/comprehension-attempts",headers=S).json()=={"attempts":[]}
    # Separate runtime evidence, never reconstructed from historical summaries.
    exercise=app.state.repository.exercises()[0]
    answer=exercise.choice_ids[exercise.answer] if exercise.answer_type=="choice" else exercise.answer
    assert c.post("/api/v1/attempts",headers=S,json={"attempt_id":"live","exercise_id":exercise.id,"answer":answer,"hints_used":0,"duration_ms":1}).status_code==200
    data=c.get(f"/api/v1/classrooms/{CID}/statistics",headers=T).json()
    assert data["practice"]["attempts"]==1 and data["historical_synthetic"]["summarized_attempts"]==84


def test_demo_disabled_by_default_and_production_guard():
    app=create_app(Settings())
    assert not hasattr(app.state,"demo_history")
    with pytest.raises(ValueError): Settings(mode="production",auth_mode="external",demo_seed=True)
    with pytest.raises(ValueError): load_demo(app,Settings(mode="production",auth_mode="external"))


@pytest.mark.parametrize("mutate",[lambda x:x["students"].append(x["students"][0]),lambda x:x["classroom"].update(teacher_user_id="wrong"),lambda x:x["students"][0]["recent_attempts"][0].update(exercise_id="missing"),lambda x:x["students"][0]["diagnostic"]["raw_answers"].__setitem__(0,99),lambda x:x["students"][0]["activity_grades"][0].update(percentage=0)])
def test_invalid_seed_is_atomic(tmp_path,mutate):
    app=create_app(Settings());data=read_json(content_path("data_demo_teacher_classroom_seed.json"));mutate(data)
    file=tmp_path/"seed.json";file.write_text(json.dumps(data),encoding="utf-8")
    with pytest.raises(ValueError): load_demo(app,Settings(),file)
    assert not hasattr(app.state,"demo_history")
    assert "dev-seed-teacher" not in app.state.authenticator.users


def test_capacity_full_does_not_duplicate_members():
    app=create_app(Settings(demo_seed=True));c=TestClient(app)
    inv=c.post(f"/api/v1/classrooms/{CID}/invitations",headers=T,json={}).json()
    assert c.post("/api/v1/classrooms/join",headers={"Authorization":"Bearer dev-student-a"},json={"code":inv["code"]}).status_code==409
    assert c.post("/api/v1/classrooms/join",headers=S,json={"code":inv["code"]}).status_code==200
    assert len(c.get(f"/api/v1/classrooms/{CID}/students",headers=T).json()["students"])==45


def test_capacity_concurrent_distinct_students():
    from dataclasses import replace
    from concurrent.futures import ThreadPoolExecutor
    from app.classrooms import MemoryClassroomRepository
    from app.auth import MockAuthenticator
    from app.classrooms import ClassroomError
    repo=MemoryClassroomRepository()
    classroom=repo.create("teacher","Capacity one","")
    repo._classrooms[classroom.id]=replace(classroom,student_capacity=1)
    invitation,code=repo.invite("teacher",classroom.id,60)
    def join(student):
        try: repo.join(student,code);return 200
        except ClassroomError as exc: return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(join,["a","b"]))
    assert sorted(results)==[200,409]
    assert len(repo.students("teacher",classroom.id))==1
