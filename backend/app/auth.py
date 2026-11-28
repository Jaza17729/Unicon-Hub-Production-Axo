from dataclasses import dataclass
from typing import Protocol
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import HTTPException, Request, Depends

@dataclass(frozen=True)
class Identity:
    external_id: str
    internal_id: str
    role: str
    verified: bool
    permissions: frozenset[str]

class Authenticator(Protocol):
    def authenticate(self, token: str) -> Identity | None: ...

class MockAuthenticator:
    # Fixed server-side demo identities; never interpret client claims as identity.
    users = {
        "dev-teacher-a": Identity("mock-teacher-a", "teacher-a", "teacher", True, frozenset({"practice"})),
        "dev-teacher-b": Identity("mock-teacher-b", "teacher-b", "teacher", True, frozenset({"practice"})),
        "dev-student-a": Identity("mock-a", "student-a", "student", True, frozenset({"practice"})),
        "dev-student-b": Identity("mock-b", "student-b", "student", True, frozenset({"practice"})),
        "dev-no-access": Identity("mock-c", "student-c", "student", True, frozenset()),
    }
    def authenticate(self, token: str) -> Identity | None:
        return self.users.get(token)

class UnconfiguredAuthenticator:
    def authenticate(self, token: str) -> Identity | None:
        return None

bearer = HTTPBearer(auto_error=False)

def authenticated_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Identity:
    auth = request.headers.get("Authorization", "")
    scheme, _, token = auth.partition(" ")
    identity = request.app.state.authenticator.authenticate(token) if scheme.lower() == "bearer" and token else None
    if identity is None or not identity.verified:
        raise HTTPException(401, "Autenticación requerida", headers={"WWW-Authenticate": "Bearer"})
    return identity

def require_identity(identity: Identity = Depends(authenticated_user)) -> Identity:
    if "practice" not in identity.permissions:
        raise HTTPException(403, "Permiso insuficiente")
    return identity


def require_student(identity: Identity = Depends(authenticated_user)) -> Identity:
    if identity.role != "student":
        raise HTTPException(403, "Student role required")
    return identity


def require_teacher(identity: Identity = Depends(authenticated_user)) -> Identity:
    if identity.role != "teacher":
        raise HTTPException(403, "Teacher role required")
    return identity
