from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.classrooms import MemoryClassroomRepository

def auth(token): return {"Authorization":"Bearer dev-"+token}
T=auth("teacher-a");U=auth("teacher-b");A=auth("student-a");B=auth("student-b")

@pytest.fixture
def setup():
    now=[datetime(2026,11,28,tzinfo=timezone.utc)]
    repo=MemoryClassroomRepository(clock=lambda:now[0])
    return TestClient(create_app(Settings(mode="test"),classroom_repository=repo)),repo,now

def create(c):
    r=c.post("/api/v1/classrooms",headers=T,json={"name":"Matematicas demo","description":"Datos ficticios"})
    assert r.status_code==201
    return r.json()["id"]

def invite(c,cid,ttl=60):
    r=c.post(f"/api/v1/classrooms/{cid}/invitations",headers=T,json={"expires_in_seconds":ttl})
    assert r.status_code==201
    return r.json()

def test_teacher_owner_edit_and_isolation(setup):
    c,repo,now=setup;cid=create(c);path=f"/api/v1/classrooms/{cid}"
    assert c.get("/api/v1/classrooms",headers=T).json()["classrooms"][0]["id"]==cid
    assert c.get("/api/v1/classrooms",headers=U).json()=={"classrooms":[]}
    assert c.get(path,headers=U).status_code==404
    assert c.patch(path,headers=U,json={"name":"steal"}).status_code==404
    assert c.patch(path,headers=T,json={"name":"New name"}).json()["name"]=="New name"
    assert c.get(path,headers=A).status_code==404
    assert c.post(path+"/invitations",headers=U,json={}).status_code==404
    assert c.get(path+"/students",headers=U).status_code==404

def test_join_duplicates_privacy_and_leave(setup):
    c,repo,now=setup;cid=create(c);i=invite(c,cid);path=f"/api/v1/classrooms/{cid}"
    first=c.post("/api/v1/classrooms/join",headers=A,json={"code":i["code"]})
    assert first.status_code==200
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":i["code"]}).json()==first.json()
    c.post("/api/v1/classrooms/join",headers=B,json={"code":i["code"]})
    assert len(c.get(path+"/students",headers=T).json()["students"])==2
    assert c.get(path+"/students",headers=A).status_code==403
    public=c.get(path,headers=A).json()
    assert set(public)=={"id","name","description","created_at"}
    assert c.get("/api/v1/classrooms",headers=A).json()["classrooms"]==[public]
    assert c.delete(path+"/membership",headers=A).status_code==204
    assert c.delete(path+"/membership",headers=A).status_code==204
    assert c.get(path,headers=A).status_code==404
    assert c.get("/api/v1/classrooms",headers=A).json()["classrooms"]==[]
    assert c.get(path,headers=B).status_code==200

def test_codes_expire_revoke_and_hash_storage(setup):
    c,repo,now=setup;cid=create(c);i=invite(c,cid)
    assert len(i["code"])>=43
    assert i["code"] not in repr(repo._invitations)
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":"x"*43}).status_code==400
    now[0]+=timedelta(seconds=60)
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":i["code"]}).status_code==400
    j=invite(c,cid)
    path=f"/api/v1/classrooms/{cid}/invitations/{j['id']}"
    assert c.delete(path,headers=U).status_code==404
    assert c.delete(path,headers=T).status_code==204
    assert c.delete(path,headers=T).status_code==204
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":j["code"]}).status_code==400

def test_wrong_roles_and_escalation(setup):
    c,repo,now=setup;cid=create(c);path=f"/api/v1/classrooms/{cid}"
    assert c.post("/api/v1/classrooms",headers=A,json={"name":"No"}).status_code==403
    assert c.patch(path,headers=A,json={"name":"No"}).status_code==403
    assert c.post(path+"/invitations",headers=A,json={}).status_code==403
    assert c.post("/api/v1/classrooms/join",headers=T,json={"code":"x"*43}).status_code==403
    assert c.delete(path+"/membership",headers=T).status_code==403
    assert c.post("/api/v1/classrooms",headers=T,json={"name":"No","owner_id":"teacher-b"}).status_code==422
    assert c.get(path,headers={"Authorization":"Bearer invalid"}).status_code==401
    assert c.get("/api/v1/classrooms").status_code==401

@pytest.mark.parametrize("payload",[{"name":""},{"name":" "},{"name":"x"*121},{"name":True}])
def test_create_validation(setup,payload):
    c,_,_=setup
    assert c.post("/api/v1/classrooms",headers=T,json=payload).status_code==422

@pytest.mark.parametrize("payload",[{}, {"name":None},{"description":None},{"name":""},{"owner_id":"x"}])
def test_patch_validation(setup,payload):
    c,_,_=setup;cid=create(c)
    assert c.patch(f"/api/v1/classrooms/{cid}",headers=T,json=payload).status_code==422

@pytest.mark.parametrize("ttl",[True,0,59,604801,"60"])
def test_invitation_validation(setup,ttl):
    c,_,_=setup;cid=create(c)
    assert c.post(f"/api/v1/classrooms/{cid}/invitations",headers=T,json={"expires_in_seconds":ttl}).status_code==422

def test_concurrent_join_and_invitation_scope(setup):
    c,repo,now=setup;cid=create(c);i=invite(c,cid)
    def join(_): return c.post("/api/v1/classrooms/join",headers=A,json={"code":i["code"]})
    with ThreadPoolExecutor(max_workers=8) as pool: results=list(pool.map(join,range(20)))
    assert all(r.status_code==200 for r in results)
    assert len(c.get(f"/api/v1/classrooms/{cid}/students",headers=T).json()["students"])==1
    other=create(c)
    assert c.delete(f"/api/v1/classrooms/{other}/invitations/{i['id']}",headers=T).status_code==404
    assert c.post("/api/v1/classrooms/join",headers=A,json={"code":"short"}).status_code==422
