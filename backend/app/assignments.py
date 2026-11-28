"""Assignments use existing evidence; they never write XP or mastery."""
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from threading import RLock
from typing import Annotated, Literal, Protocol
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictStr, field_validator

from .auth import Identity, require_student, require_teacher
from .repositories import Conflict
from .skills import VERSION, NODES, evaluate


class AssignmentInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: Annotated[StrictStr, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")]
    resource_type: Literal["diagnostic", "skill", "lesson", "exercise", "comprehension"]
    resource_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    instructions: Annotated[StrictStr, Field(max_length=2000)] = ""
    due_at: AwareDatetime | None = None

    @field_validator("due_at", mode="before")
    @classmethod
    def no_numeric_date(cls, value):
        if value is not None and not isinstance(value, (str, datetime)):
            raise ValueError("Use an ISO timestamp with timezone")
        return value


@dataclass(frozen=True)
class Assignment:
    id: str
    classroom_id: str
    teacher_id: str
    resource_type: str
    resource_id: str
    instructions: str
    created_at: datetime
    due_at: datetime | None
    status: str = "active"


class AssignmentRepository(Protocol):
    def create(self, teacher_id: str, classroom_id: str, body: AssignmentInput) -> Assignment: ...
    def list(self, classroom_id: str) -> tuple[Assignment, ...]: ...
    def get(self, classroom_id: str, assignment_id: str) -> Assignment | None: ...


class MemoryAssignmentRepository:
    def __init__(self, clock=lambda: datetime.now(timezone.utc)):
        self._lock, self._clock = RLock(), clock
        self._assignments, self._requests = {}, {}

    def create(self, teacher_id, classroom_id, body):
        with self._lock:
            key = (teacher_id, classroom_id, body.request_id)
            payload = body.model_dump()
            previous = self._requests.get(key)
            if previous:
                if previous[0] != payload:
                    raise Conflict()
                return self._assignments[previous[1]]
            now = self._clock()
            if body.due_at is not None and body.due_at <= now:
                raise ValueError("Due date must be in the future")
            a = Assignment(str(uuid4()), classroom_id, teacher_id, body.resource_type,
                           body.resource_id, body.instructions, now, body.due_at)
            self._assignments[a.id] = a
            self._requests[key] = (payload, a.id)
            return a

    def list(self, classroom_id):
        with self._lock:
            return tuple(a for a in self._assignments.values() if a.classroom_id == classroom_id)

    def get(self, classroom_id, assignment_id):
        with self._lock:
            a = self._assignments.get(assignment_id)
            return a if a and a.classroom_id == classroom_id else None


class AssignmentService:
    def __init__(self, repository, classrooms, diagnostics, lessons, practice, comprehension):
        self.repository, self.classrooms, self.diagnostics = repository, classrooms, diagnostics
        self.lessons, self.practice, self.comprehension = lessons, practice, comprehension

    def resource_exists(self, kind, resource_id):
        if kind == "diagnostic": return resource_id == VERSION
        if kind == "skill": return resource_id in {s for n in NODES for s in n["skills"]}
        if kind == "lesson": return self.lessons.get(resource_id) is not None
        if kind == "exercise": return any(e.id == resource_id for e in self.practice.exercises())
        if kind == "comprehension": return self.comprehension.questions.get(resource_id) is not None
        return False

    def create(self, teacher_id, classroom_id, body):
        self.classrooms.students(teacher_id, classroom_id)  # authorize before resource lookup
        if not self.resource_exists(body.resource_type, body.resource_id):
            raise HTTPException(404, "Recurso educativo no encontrado")
        return self.repository.create(teacher_id, classroom_id, body)

    def progress(self, assignment, student_id):
        def after(record):
            return datetime.fromisoformat(record["created_at"]) >= assignment.created_at
        evidence, attempts, complete, criterion = [], 0, False, ""
        if assignment.resource_type == "diagnostic":
            sessions = [s for s in self.diagnostics.repository.list(student_id)
                        if s["version"] == assignment.resource_id and after(s)]
            attempts = len(sessions)
            complete = any(evaluate(s["answers"])["complete"] for s in sessions)
            evidence = [{"diagnostic_id": s["id"], "complete": evaluate(s["answers"])["complete"]} for s in sessions]
            criterion = "diagnostic_started_after_assignment_and_completed"
        elif assignment.resource_type in {"exercise", "skill"}:
            catalog = {e.id: e for e in self.practice.exercises()}
            records = [r for r in self.practice.progress(student_id).get("history", []) if after(r)
                       and ((assignment.resource_type == "exercise" and r["exercise_id"] == assignment.resource_id)
                            or (assignment.resource_type == "skill" and r["exercise_id"] in catalog
                                and catalog[r["exercise_id"]].skill_id == assignment.resource_id))]
            attempts, complete = len(records), any(r["correct"] for r in records)
            evidence = [{"attempt_id": r["attempt_id"], "correct": r["correct"]} for r in records]
            criterion = "one_correct_practice_attempt_not_skill_mastery"
        else:
            records = [r for r in self.comprehension.attempts.list(student_id) if after(r)
                       and (r["question_id"] == assignment.resource_id if assignment.resource_type == "comprehension"
                            else r["lesson_id"] == assignment.resource_id)]
            latest = {r["question_id"]: r for r in records}
            required = ({assignment.resource_id} if assignment.resource_type == "comprehension" else
                        {q.id for q in self.comprehension.questions.list(assignment.resource_id)})
            attempts = len(records)
            complete = bool(required) and all(latest.get(q, {}).get("correct") for q in required)
            evidence = [{"attempt_id": r["attempt_id"], "question_id": r["question_id"], "correct": r["correct"]} for r in records]
            criterion = "latest_correct_conceptual_checks_not_reading_telemetry" if required else "no_completion_evidence_available"
        return {"status": "completed" if complete else ("in_progress" if attempts else "not_started"),
                "attempts": attempts, "criterion": criterion, "evidence": evidence,
                "mastery_awarded": False, "xp_awarded": 0,
                "overdue": not complete and assignment.due_at is not None and datetime.now(timezone.utc) > assignment.due_at}

    def mine(self, identity):
        return [{**asdict(a), "progress": self.progress(a, identity.internal_id)}
                for c in self.classrooms.list(identity) for a in self.repository.list(c.id)]

    def statistics(self, teacher_id, classroom_id, assignment_id):
        members = self.classrooms.students(teacher_id, classroom_id)
        a = self.repository.get(classroom_id, assignment_id)
        if a is None: raise HTTPException(404, "Asignación no encontrada")
        rows = [{"student_id": m.student_id, **self.progress(a, m.student_id)} for m in members]
        count = sum(r["status"] == "completed" for r in rows)
        return {"assignment": asdict(a), "enrolled_students": len(rows), "completed_students": count,
                "completion_rate": count / len(rows) if rows else None, "students": rows}


def assignment_router(service):
    router = APIRouter(prefix="/api/v1", tags=["Assignments"])

    @router.post("/classrooms/{classroom_id}/assignments", status_code=201)
    def create(classroom_id: str, body: AssignmentInput, identity: Identity = Depends(require_teacher)):
        try: return asdict(service.create(identity.internal_id, classroom_id, body))
        except Conflict: raise HTTPException(409, "Identificador de solicitud reutilizado")
        except ValueError: raise HTTPException(422, "Fecha límite inválida")

    @router.get("/classrooms/{classroom_id}/assignments")
    def list_assignments(classroom_id: str, identity: Identity = Depends(require_teacher)):
        service.classrooms.students(identity.internal_id, classroom_id)
        return {"assignments": [asdict(a) for a in service.repository.list(classroom_id)]}

    @router.get("/me/assignments")
    def mine(identity: Identity = Depends(require_student)):
        return {"assignments": service.mine(identity)}

    @router.get("/classrooms/{classroom_id}/assignments/{assignment_id}/statistics")
    def statistics(classroom_id: str, assignment_id: str, identity: Identity = Depends(require_teacher)):
        return service.statistics(identity.internal_id, classroom_id, assignment_id)

    return router
