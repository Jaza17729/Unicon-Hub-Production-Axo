import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from app.main import create_app
from app.config import Settings
from app.lessons import Lesson, DEMO_LESSONS, MemoryLessonRepository
from app.skills import NODES
from app.education import EXERCISES

A={"Authorization":"Bearer dev-student-a"}
B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def client(): return TestClient(create_app(Settings(mode="test")))


def test_list_detail_and_data_contract(client):
    response=client.get("/api/v1/lessons",headers=A)
    assert response.status_code==200
    lessons=response.json()["lessons"]
    assert len(lessons)==3
    assert {e["skill_id"] for e in lessons}=={"suma","fracciones","inferencia"}
    for lesson in lessons:
        assert lesson["synthetic"] and lesson["accessible_text"]
        assert lesson["worked_examples"][0]["steps"]
        assert client.get("/api/v1/lessons/"+lesson["id"],headers=A).json()==lesson
        assert not {"answer","answers","hints","owner","user_id","token","grading_rules"}&lesson.keys()
        assert lesson["node_id"] in {n["id"] for n in NODES}
        assert set(lesson["exercise_ids"]) <= {e.id for e in EXERCISES}
    # No fabricated exercise IDs for unsupported content.
    assert next(e for e in lessons if e["skill_id"]=="fracciones")["exercise_ids"]==["demo-fracciones-001"]


@pytest.mark.parametrize("params,skills",[({"skill_id":"suma"},{"suma"}),({"difficulty":2},{"fracciones"}),({"skill_id":"inferencia","difficulty":1},{"inferencia"}),({"skill_id":"suma","difficulty":3},set()),({"skill_id":"unknown"},set())])
def test_filters(client,params,skills):
    r=client.get("/api/v1/lessons",headers=A,params=params)
    assert r.status_code==200
    assert {x["skill_id"] for x in r.json()["lessons"]}==skills


@pytest.mark.parametrize("params",[{"difficulty":0},{"difficulty":4},{"difficulty":"bad"},{"skill_id":""},{"skill_id":"x"*101}])
def test_invalid_queries(client,params):
    assert client.get("/api/v1/lessons",headers=A,params=params).status_code==422


@pytest.mark.parametrize("path",["/api/v1/lessons","/api/v1/lessons/demo-lesson-suma-001"])
def test_authentication(client,path):
    assert client.get(path).status_code==401
    assert client.get(path,headers={"Authorization":"Bearer invalid"}).status_code==401
    assert client.get(path,headers={"Authorization":"Bearer dev-no-access"}).status_code==403
    assert client.get(path,headers=A).status_code==200


def test_missing_and_no_progress_side_effects(client):
    assert client.get("/api/v1/lessons/missing",headers=A).status_code==404
    before=client.get("/api/v1/me/progress",headers=A).json()
    a=client.get("/api/v1/lessons",headers=A).json()
    assert client.get("/api/v1/lessons",headers=B).json()==a
    assert client.get("/api/v1/me/progress",headers=A).json()==before
    assert client.get("/api/v1/me/progress",headers=B).json()==before
    a["lessons"][0]["title"]="changed"
    assert client.get("/api/v1/lessons",headers=A).json()!=a


@pytest.mark.parametrize("patch",[{"difficulty":True},{"difficulty":"1"},{"difficulty":4},{"title":""},{"answer":"private"}])
def test_content_validation(patch):
    data=DEMO_LESSONS[0].model_dump()
    with pytest.raises(ValidationError): Lesson(**{**data,**patch})


def test_repository_injection_and_openapi(client):
    empty=TestClient(create_app(Settings(mode="test"),lesson_repository=MemoryLessonRepository(())))
    assert empty.get("/api/v1/lessons",headers=A).json()=={"lessons":[]}
    assert client.get("/openapi.json").json()["paths"]["/api/v1/lessons/{lesson_id}"]["get"]["responses"]["200"]["content"]["application/json"]["schema"]["$ref"].endswith("/Lesson")
    with pytest.raises(ValueError): MemoryLessonRepository((DEMO_LESSONS[0],DEMO_LESSONS[0]))
