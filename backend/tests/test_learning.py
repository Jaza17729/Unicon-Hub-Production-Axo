from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.skills import QUESTIONS,NODES,evaluate,tree,validate_graph,recommend
from app.education import EXERCISES,MATH,READING_NODES
from app.diagnostics import MemoryDiagnosticRepository

A={"Authorization":"Bearer dev-student-a"}
B={"Authorization":"Bearer dev-student-b"}

@pytest.fixture
def client(): return TestClient(create_app(Settings(mode="test")))

def start(c,key="start",headers=A):
    r=c.post("/api/v1/diagnostics",json={"request_id":key},headers=headers)
    assert r.status_code==201
    return r.json()

def complete(c,sid,correct=True):
    for q in QUESTIONS:
        r=c.post(f"/api/v1/diagnostics/{sid}/answers",json={"question_id":q["id"],"answer":q["answer"] if correct else (q["answer"]+1)%len(q["options"])},headers=A)
        assert r.status_code==200
    return c.get(f"/api/v1/diagnostics/{sid}/result",headers=A).json()

def test_catalog_compatibility():
    assert len(QUESTIONS)==17 and len(NODES)==18
    assert {n["id"] for n in NODES}==set(MATH)|set(READING_NODES)
    assert [q["area"] for q in QUESTIONS]==["lectura"]*8+["matematicas"]*9
    assert all(q["id"].startswith("provisional-") for q in QUESTIONS)

def test_start_questions_privacy_idempotence(client):
    s=start(client)
    assert start(client)==s
    assert len(s["questions"])==17 and s["answered"]==0
    assert all("answer" not in q for q in s["questions"])
    assert client.get("/api/v1/diagnostics",headers=A).json()["diagnostics"]==[s]
    assert client.get("/api/v1/diagnostics",headers=B).json()["diagnostics"]==[]
    assert client.get("/api/v1/skills").status_code==401

@pytest.mark.parametrize("patch,status",[({"question_id":"missing","answer":0},404),({"question_id":QUESTIONS[0]["id"],"answer":True},422),({"question_id":QUESTIONS[0]["id"],"answer":"1"},422),({"question_id":QUESTIONS[0]["id"],"answer":99},422),({"question_id":QUESTIONS[1]["id"],"answer":0},409)])
def test_invalid_answers(client,patch,status):
    sid=start(client)["id"]
    assert client.post(f"/api/v1/diagnostics/{sid}/answers",json=patch,headers=A).status_code==status
    assert client.get(f"/api/v1/diagnostics/{sid}/result",headers=A).json()["answered"]==0

def test_owner_duplicates_incomplete(client):
    sid=start(client)["id"];path=f"/api/v1/diagnostics/{sid}/answers"
    data={"question_id":QUESTIONS[0]["id"],"answer":QUESTIONS[0]["answer"]}
    first=client.post(path,json=data,headers=A)
    assert client.post(path,json=data,headers=A).json()==first.json()
    assert client.post(path,json={**data,"answer":0},headers=A).status_code==409
    assert client.post(path,json=data,headers=B).status_code==404
    assert client.get(f"/api/v1/diagnostics/{sid}/result",headers=B).status_code==404
    result=client.get(f"/api/v1/diagnostics/{sid}/result",headers=A).json()
    assert not result["complete"]
    datos=next(s for s in result["skills"] if s["skill_id"]=="datos")
    assert datos["status"]=="not_evaluated" and datos["total"]==1
    assert client.get("/api/v1/me/recommendations",headers=A).json()["action"]=="take_diagnostic"

@pytest.mark.parametrize("correct,level",[(True,3),(False,1)])
def test_results_levels_and_recommendations(client,correct,level):
    sid=start(client)["id"];result=complete(client,sid,correct)
    assert result["complete"] and set(result["initial_levels"].values())=={level}
    assert not result["mastery_inferred"]
    assert bool(result["reinforcement"])!=correct
    assert all(s["status"]=="evaluated" for s in result["skills"])
    rec=client.get("/api/v1/me/recommendations",headers=A).json()
    assert rec==client.get("/api/v1/me/recommendations",headers=A).json()
    nodes=client.get("/api/v1/skills",headers=A).json()["nodes"]
    assert not any(n["mastery"] for n in nodes)
    if correct: assert any(n["placement"]=="inferred_by_prerequisites" for n in nodes)
    else: assert any(n["status"]=="locked" for n in nodes)
    assert client.get("/api/v1/skills/suma",headers=A).status_code==200
    assert client.get("/api/v1/skills/missing",headers=A).status_code==404
    assert client.get("/api/v1/me/recommendations",headers=B).json()["action"]=="take_diagnostic"

def test_graph_checks():
    bad=deepcopy(NODES);bad[0]["requires"]=["missing"]
    with pytest.raises(ValueError,match="Unknown"): validate_graph(bad)
    bad=deepcopy(NODES);bad[0]["requires"]=[bad[0]["id"]]
    with pytest.raises(ValueError,match="Cyclic"): validate_graph(bad)
    with pytest.raises(ValueError,match="Duplicate"): validate_graph([NODES[0],NODES[0]])

def test_mastery_requires_distinct_evidence_and_unlocks():
    r=evaluate({q["id"]:(q["answer"]+1)%len(q["options"]) for q in QUESTIONS})
    repeated=[{"node_id":"suma","exercise_id":"same","correct":True,"hints_used":0}]*3
    assert not next(n for n in tree(r,{"history":repeated}) if n["id"]=="suma")["mastery"]
    records=[{"node_id":"suma","exercise_id":str(i),"correct":True,"hints_used":0} for i in range(3)]
    nodes=tree(r,{"history":records})
    assert next(n for n in nodes if n["id"]=="suma")["status"]=="mastered"
    assert next(n for n in nodes if n["id"]=="resta")["status"]!="locked"

def test_concurrent_start_and_answer(client):
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids=list(pool.map(lambda _:start(client)["id"],range(12)))
    assert len(set(ids))==1
    path=f"/api/v1/diagnostics/{ids[0]}/answers"
    data={"question_id":QUESTIONS[0]["id"],"answer":1}
    with ThreadPoolExecutor(max_workers=8) as pool:
        responses=list(pool.map(lambda _:client.post(path,json=data,headers=A),range(12)))
    assert all(r.status_code==200 for r in responses)
    assert client.get(f"/api/v1/diagnostics/{ids[0]}/result",headers=A).json()["answered"]==1

def test_history_previous_results(client):
    a=start(client,"a")["id"];complete(client,a)
    b=start(client,"b")["id"];complete(client,b,False)
    assert client.get(f"/api/v1/diagnostics/{a}/result",headers=A).json()["initial_levels"]["lectura"]==3
    assert len(client.get("/api/v1/diagnostics",headers=A).json()["diagnostics"])==2


def test_frontend_status_distinguishes_placement_and_mastery():
    perfect=evaluate({q["id"]:q["answer"] for q in QUESTIONS})
    placed=next(n for n in tree(perfect) if n["id"]=="suma")
    assert placed["frontend_status"]=="placed"
    assert placed["status"]=="available" and not placed["mastery"]
    records=[{"node_id":"suma","exercise_id":str(i),"correct":True,"hints_used":0} for i in range(3)]
    mastered=next(n for n in tree(perfect,{"history":records}) if n["id"]=="suma")
    assert mastered["status"]==mastered["frontend_status"]=="mastered"
    assert mastered["mastery"] and mastered["placement"]=="inferred_by_prerequisites"


def test_available_is_not_mastery_and_checkpoint_requires_all():
    weak=evaluate({q["id"]:(q["answer"]+1)%len(q["options"]) for q in QUESTIONS})
    root=next(n for n in tree(weak) if n["id"]=="suma")
    assert root["frontend_status"]=="available" and not root["unlocks"] and not root["mastery"]
    perfect=evaluate({q["id"]:q["answer"] for q in QUESTIONS})
    # comparacion is a checkpoint, already placed by this diagnostic.
    records=[{"node_id":"comparacion","exercise_id":str(i),"correct":i!=2,"hints_used":0} for i in range(3)]
    checkpoint=next(n for n in tree(perfect,{"history":records}) if n["id"]=="comparacion")
    assert not checkpoint["mastery"] and checkpoint["frontend_status"]=="placed"
