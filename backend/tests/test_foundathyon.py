import time
from dataclasses import replace
import pytest
import httpx
from fastapi import Depends
from fastapi.testclient import TestClient
from app.auth import Identity, require_student, require_teacher, MockAuthenticator
from app.config import Settings
from app.main import create_app
from app.foundathyon_auth import FoundathyonAuthenticator, LocalStudentMapper


def test_local_profile_and_no_header():
    c=TestClient(create_app(Settings(mode="test")))
    assert c.get("/api/v1/me").status_code==401
    r=c.get("/api/v1/me",headers={"Authorization":"Bearer dev-student-a"})
    assert r.status_code==200 and r.json()["role"]=="student"
    assert set(r.json())=={"external_id","internal_id","role","authenticated","permissions"}
    r=c.get("/api/v1/me",headers={"Authorization":"Bearer dev-no-access"})
    assert r.status_code==200 and r.json()["permissions"]==[]


def test_configuration_and_mapping():
    with pytest.raises(ValueError): FoundathyonAuthenticator(Settings())
    with pytest.raises(ValueError): create_app(Settings(auth_mode="external"),authenticator=MockAuthenticator())
    mapper=LocalStudentMapper()
    assert mapper.resolve("issuer","aud","one")==mapper.resolve("issuer","aud","one")
    assert mapper.resolve("issuer","aud","one").internal_id!=mapper.resolve("issuer","aud","two").internal_id
    assert mapper.resolve("issuer","aud","one").role=="student"


@pytest.fixture
def crypto():
    jwt=pytest.importorskip("jwt",reason="Manual installation of PyJWT[crypto] required")
    rsa=pytest.importorskip("cryptography.hazmat.primitives.asymmetric.rsa")
    from cryptography.hazmat.primitives import serialization
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    pem=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    settings=Settings(mode="test",auth_mode="external",foundathyon_audience="app-test",foundathyon_issuer="issuer-test",foundathyon_public_key=pem)
    client=httpx.Client(transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"data":{"is_valid":True}})))
    adapter=FoundathyonAuthenticator(settings,client=client)
    claims={"sub":"external-a","aud":"app-test","iss":"issuer-test","exp":int(time.time())+120,"role":"provider-default"}
    yield jwt,key,settings,adapter,claims
    client.close()


@pytest.mark.parametrize("change",["valid","expired","audience","issuer","subject","missing_exp","missing_aud","missing_iss","missing_role","malformed","signature","tampered","algorithm","none"])
def test_signed_tokens(crypto,change):
    jwt,key,settings,adapter,claims=crypto
    expected=change=="valid"
    if change=="expired": claims["exp"]=int(time.time())-30
    if change=="audience": claims["aud"]="wrong"
    if change=="issuer": claims["iss"]="wrong"
    if change=="subject": claims.pop("sub")
    if change.startswith("missing_"): claims.pop(change[8:])
    token=jwt.encode(claims,key,algorithm="RS256")
    if change=="signature":
        from cryptography.hazmat.primitives.asymmetric import rsa
        token=jwt.encode(claims,rsa.generate_private_key(public_exponent=65537,key_size=2048),algorithm="RS256")
    if change=="tampered":
        claims["sub"]="attacker"
        parts=token.split(".");parts[1]=jwt.encode(claims,key,algorithm="RS256").split(".")[1];token=".".join(parts)
    if change=="algorithm": token=jwt.encode(claims,"untrusted-secret-at-least-32-bytes-long",algorithm="HS256")
    if change=="none": token=jwt.encode(claims,"",algorithm="none")
    if change=="malformed": token="not.a.token"
    identity=adapter.authenticate(token)
    assert (identity is not None)==expected
    if expected: assert identity.external_id=="external-a" and identity.verified


def test_external_endpoints_roles_isolation(crypto):
    jwt,key,settings,adapter,claims=crypto
    c=TestClient(create_app(settings,authenticator=adapter))
    a={"Authorization":"Bearer "+jwt.encode({**claims,"role":"teacher"},key,algorithm="RS256")}
    b={"Authorization":"Bearer "+jwt.encode({**claims,"sub":"external-b"},key,algorithm="RS256")}
    c.app.get("/test/student")(lambda identity=Depends(require_student): {"ok":True})
    c.app.get("/test/teacher")(lambda identity=Depends(require_teacher): {"ok":True})
    assert c.get("/api/v1/me",headers=a).json()["role"]=="student"
    assert c.get("/test/student",headers=a).status_code==200
    assert c.get("/test/teacher",headers=a).status_code==403
    assert c.get("/api/v1/exercises",headers=a).status_code==200
    sid=c.post("/api/v1/practice-sessions",json={"exercise_id":"demo-suma-001"},headers=a).json()["session_id"]
    assert c.post("/api/v1/exercises/demo-suma-001/hint",json={"session_id":sid,"hint_index":0},headers=b).status_code==404
    assert c.post("/api/v1/exercises/demo-suma-001/hint",json={"session_id":sid,"hint_index":0},headers=a).status_code==200
    body={"attempt_id":"one","exercise_id":"demo-suma-001","session_id":sid,"answer":1,"hints_used":1,"duration_ms":1}
    assert c.post("/api/v1/attempts",json=body,headers=a).status_code==200
    assert c.get("/api/v1/me/progress",headers=b).json()["attempts"]==0
    assert c.post("/api/v1/attempts",json={**body,"role":"teacher"},headers=a).status_code==422
    class TeacherMapper:
        def resolve(self,issuer,audience,subject): return Identity(subject,"teacher-internal","teacher",True,frozenset())
    adapter.mapper=TeacherMapper()
    assert c.get("/test/teacher",headers=a).status_code==200
    assert c.get("/test/student",headers=a).status_code==403
    assert c.get("/api/v1/attempts",headers=a).status_code==405
    assert c.get("/api/v1/exercises",headers=a).status_code==403


@pytest.mark.parametrize("response",[httpx.Response(401),httpx.Response(200,json={"data":{"is_valid":False}}),httpx.Response(200,text="bad")])
def test_provider_rejects_access(crypto,response):
    jwt,key,settings,adapter,claims=crypto
    with httpx.Client(transport=httpx.MockTransport(lambda r:response)) as client:
        adapter.client=client
        assert adapter.authenticate(jwt.encode(claims,key,algorithm="RS256")) is None


@pytest.mark.parametrize("failure",["timeout","network","500","redirect"])
def test_validate_access_failures(crypto,failure):
    jwt,key,settings,adapter,claims=crypto
    def handler(request):
        assert str(request.url)=="https://foundathyon.com/services/accounts/api/v1/validate-access"
        assert request.headers["Authorization"].startswith("Bearer ")
        assert "X-API-Key" not in request.headers
        if failure=="timeout": raise httpx.ReadTimeout("test",request=request)
        if failure=="network": raise httpx.ConnectError("test",request=request)
        return httpx.Response(500 if failure=="500" else 302,headers={"Location":"https://untrusted.invalid"})
    with httpx.Client(transport=httpx.MockTransport(handler),follow_redirects=False,timeout=5) as c:
        adapter.client=c
        assert adapter.authenticate(jwt.encode(claims,key,algorithm="RS256")) is None
