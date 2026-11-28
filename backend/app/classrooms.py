"""Classrooms and revocable invitations; no SQL or student performance sharing."""
from dataclasses import dataclass, asdict, replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from secrets import token_urlsafe
from threading import RLock
from typing import Annotated, Protocol
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from .auth import Identity, authenticated_user, require_student, require_teacher


def utcnow():
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Classroom:
    id: str
    owner_id: str
    name: str
    description: str
    created_at: datetime
    student_capacity: int = 45


@dataclass(frozen=True)
class ClassroomMembership:
    classroom_id: str
    student_id: str
    joined_at: datetime


@dataclass(frozen=True)
class ClassroomInvitation:
    id: str
    classroom_id: str
    code_hash: str
    expires_at: datetime
    revoked: bool = False


class ClassroomInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[StrictStr, Field(min_length=1, max_length=120)]
    description: Annotated[StrictStr, Field(max_length=1000)] = ""


class ClassroomPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[StrictStr, Field(min_length=1, max_length=120)] | None = None
    description: Annotated[StrictStr, Field(max_length=1000)] | None = None

    @model_validator(mode="after")
    def nonempty(self):
        if not self.model_fields_set or any(getattr(self, k) is None for k in self.model_fields_set):
            raise ValueError("Provide non-null fields to edit")
        return self


class InvitationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expires_in_seconds: Annotated[StrictInt, Field(ge=60, le=604800)] = 86400


class JoinInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: Annotated[StrictStr, Field(min_length=32, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")]


class ClassroomRepository(Protocol):
    def create(self, owner_id: str, name: str, description: str) -> Classroom: ...
    def list(self, identity: Identity) -> tuple[Classroom, ...]: ...
    def get(self, identity: Identity, classroom_id: str) -> Classroom: ...
    def update(self, owner_id: str, classroom_id: str, changes: dict) -> Classroom: ...
    def invite(self, owner_id: str, classroom_id: str, ttl: int) -> tuple[ClassroomInvitation, str]: ...
    def revoke(self, owner_id: str, classroom_id: str, invitation_id: str) -> None: ...
    def join(self, student_id: str, code: str) -> ClassroomMembership: ...
    def students(self, owner_id: str, classroom_id: str) -> tuple[ClassroomMembership, ...]: ...
    def leave(self, student_id: str, classroom_id: str) -> None: ...


class ClassroomError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code, self.detail = status_code, detail
        super().__init__(detail)


class MemoryClassroomRepository:
    def __init__(self, clock=utcnow):
        self._clock = clock
        self._lock = RLock()
        self._classrooms = {}
        self._memberships = {}
        self._invitations = {}
        self._codes = {}

    def _owned(self, owner_id, classroom_id):
        c = self._classrooms.get(classroom_id)
        if c is None or c.owner_id != owner_id:
            raise ClassroomError(404, "Aula no encontrada")
        return c

    def create(self, owner_id, name, description):
        with self._lock:
            c = Classroom(str(uuid4()), owner_id, name, description, self._clock())
            self._classrooms[c.id] = c
            return c

    def list(self, identity):
        with self._lock:
            return tuple(c for c in self._classrooms.values() if
                         (identity.role == "teacher" and c.owner_id == identity.internal_id) or
                         (identity.role == "student" and (c.id, identity.internal_id) in self._memberships))

    def get(self, identity, classroom_id):
        with self._lock:
            c = self._classrooms.get(classroom_id)
            if c is None or not ((identity.role == "teacher" and c.owner_id == identity.internal_id) or
                                 (identity.role == "student" and (classroom_id, identity.internal_id) in self._memberships)):
                raise ClassroomError(404, "Aula no encontrada")
            return c

    def update(self, owner_id, classroom_id, changes):
        with self._lock:
            c = replace(self._owned(owner_id, classroom_id), **changes)
            self._classrooms[c.id] = c
            return c

    def invite(self, owner_id, classroom_id, ttl):
        with self._lock:
            self._owned(owner_id, classroom_id)
            code = token_urlsafe(32)  # 256 bits, never log or retain plaintext.
            digest = sha256(code.encode()).hexdigest()
            while digest in self._codes:
                code = token_urlsafe(32)
                digest = sha256(code.encode()).hexdigest()
            invitation = ClassroomInvitation(str(uuid4()), classroom_id, digest, self._clock() + timedelta(seconds=ttl))
            self._invitations[invitation.id] = invitation
            self._codes[digest] = invitation.id
            return invitation, code

    def revoke(self, owner_id, classroom_id, invitation_id):
        with self._lock:
            self._owned(owner_id, classroom_id)
            invitation = self._invitations.get(invitation_id)
            if invitation is None or invitation.classroom_id != classroom_id:
                raise ClassroomError(404, "Invitación no encontrada")
            self._invitations[invitation_id] = replace(invitation, revoked=True)

    def join(self, student_id, code):
        with self._lock:
            key = self._codes.get(sha256(code.encode()).hexdigest())
            invitation = self._invitations.get(key)
            if invitation is None or invitation.revoked or invitation.expires_at <= self._clock():
                raise ClassroomError(400, "Código inválido o no disponible")
            membership_key = (invitation.classroom_id, student_id)
            if membership_key not in self._memberships:
                capacity = self._classrooms[invitation.classroom_id].student_capacity
                if sum(m.classroom_id == invitation.classroom_id for m in self._memberships.values()) >= capacity:
                    raise ClassroomError(409, "Aula sin capacidad disponible")
                self._memberships[membership_key] = ClassroomMembership(invitation.classroom_id, student_id, self._clock())
            return self._memberships[membership_key]

    def students(self, owner_id, classroom_id):
        with self._lock:
            self._owned(owner_id, classroom_id)
            return tuple(m for m in self._memberships.values() if m.classroom_id == classroom_id)

    def leave(self, student_id, classroom_id):
        with self._lock:
            self._memberships.pop((classroom_id, student_id), None)

    def import_synthetic(self, classroom, memberships):
        """Explicit demo-only adapter entry point; no invitation plaintext imported."""
        with self._lock:
            existing = self._classrooms.get(classroom.id)
            if existing is not None:
                if existing != classroom: raise ValueError("Synthetic classroom conflicts with existing data")
                return
            if len(memberships) > classroom.student_capacity: raise ValueError("Capacity exceeded")
            if len({m.student_id for m in memberships}) != len(memberships): raise ValueError("Duplicate membership")
            self._classrooms[classroom.id] = classroom
            for member in memberships:
                self._memberships[(classroom.id, member.student_id)] = member


def classroom_public(c):
    # Members never receive owner IDs, invitations or other student identities.
    return {"id": c.id, "name": c.name, "description": c.description, "created_at": c.created_at}


def classroom_router(repository: ClassroomRepository):
    router = APIRouter(prefix="/api/v1/classrooms", tags=["Classrooms"])

    @router.post("", status_code=201)
    def create(body: ClassroomInput, identity: Identity = Depends(require_teacher)):
        return classroom_public(repository.create(identity.internal_id, body.name, body.description))

    @router.get("")
    def classrooms(identity: Identity = Depends(authenticated_user)):
        if identity.role not in {"teacher", "student"}:
            raise HTTPException(403, "Rol no autorizado")
        return {"classrooms": [classroom_public(c) for c in repository.list(identity)]}

    @router.post("/join")
    def join(body: JoinInput, identity: Identity = Depends(require_student)):
        return asdict(repository.join(identity.internal_id, body.code))

    @router.get("/{classroom_id}")
    def get(classroom_id: str, identity: Identity = Depends(authenticated_user)):
        return classroom_public(repository.get(identity, classroom_id))

    @router.patch("/{classroom_id}")
    def update(classroom_id: str, body: ClassroomPatch, identity: Identity = Depends(require_teacher)):
        return classroom_public(repository.update(identity.internal_id, classroom_id, body.model_dump(exclude_unset=True)))

    @router.post("/{classroom_id}/invitations", status_code=201)
    def invite(classroom_id: str, body: InvitationInput, identity: Identity = Depends(require_teacher)):
        invitation, code = repository.invite(identity.internal_id, classroom_id, body.expires_in_seconds)
        return {"id": invitation.id, "classroom_id": classroom_id, "code": code, "expires_at": invitation.expires_at, "revoked": False}

    @router.delete("/{classroom_id}/invitations/{invitation_id}", status_code=204)
    def revoke(classroom_id: str, invitation_id: str, identity: Identity = Depends(require_teacher)):
        repository.revoke(identity.internal_id, classroom_id, invitation_id)
        return Response(status_code=204)

    @router.get("/{classroom_id}/students")
    def students(classroom_id: str, identity: Identity = Depends(require_teacher)):
        return {"students": [asdict(m) for m in repository.students(identity.internal_id, classroom_id)]}

    @router.delete("/{classroom_id}/membership", status_code=204)
    def leave(classroom_id: str, identity: Identity = Depends(require_student)):
        repository.leave(identity.internal_id, classroom_id)
        return Response(status_code=204)

    return router
