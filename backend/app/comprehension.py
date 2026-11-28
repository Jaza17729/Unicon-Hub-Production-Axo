"""Conceptual checks: independent from exercise attempts, XP and skill mastery."""
from copy import deepcopy
from datetime import datetime, timezone
from threading import RLock
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator

from .auth import Identity, require_identity
from .lessons import LessonRepository, Text
from .repositories import Conflict, NotFound


class QuestionPublic(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    lesson_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    prompt: Text
    options: Annotated[tuple[Text, ...], Field(min_length=2, max_length=20)]
    synthetic: bool = True


class QuestionPrivate(QuestionPublic):
    answer: StrictInt
    correct_feedback: Text
    incorrect_feedback: Text

    @model_validator(mode="after")
    def valid_answer(self):
        if not 0 <= self.answer < len(self.options):
            raise ValueError("Invalid private answer index")
        return self

    def public(self):
        return QuestionPublic(**{key: getattr(self, key) for key in QuestionPublic.model_fields})


QUESTIONS = (
    QuestionPrivate(id="demo-check-suma-001", lesson_id="demo-lesson-suma-001",
        prompt="¿Por qué se cuenta cada objeto una sola vez al sumar dos grupos?",
        options=("Para contar cuántos objetos hay en total sin repetirlos.", "Porque sumar siempre hace que haya menos objetos.", "Porque solo importa el grupo más grande."),
        answer=0, correct_feedback="Contar sin repetir permite obtener el total de ambos grupos.",
        incorrect_feedback="El total debe incluir ambos grupos. Repetir u omitir objetos cambia la cantidad que calculas."),
    QuestionPrivate(id="demo-check-fracciones-001", lesson_id="demo-lesson-fracciones-001",
        prompt="Si una tortilla se divide en cuatro partes de tamaños distintos, ¿cada parte representa un cuarto?",
        options=("Sí, basta con que sean cuatro.", "No, deben ser cuatro partes iguales del mismo entero.", "Sí, pero solo la parte más grande."),
        answer=1, correct_feedback="Un cuarto requiere cuatro partes iguales del entero.",
        incorrect_feedback="El número de partes no basta: una fracción como un cuarto exige partes del mismo tamaño."),
    QuestionPrivate(id="demo-check-inferencia-001", lesson_id="demo-lesson-inferencia-001",
        prompt="¿Qué hace que una inferencia sea razonable?",
        options=("Que agregue muchos detalles imaginados.", "Que repita siempre una oración literalmente.", "Que explique una conclusión usando pistas del texto."),
        answer=2, correct_feedback="Las pistas del texto permiten justificar una conclusión sin inventar detalles.",
        incorrect_feedback="Distingue los detalles imaginados de las pistas que sí aparecen en el texto."),
)


class CheckAttempt(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attempt_id: Annotated[StrictStr, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._:-]+$")]
    question_id: Annotated[StrictStr, Field(min_length=1, max_length=100)]
    answer: Annotated[StrictInt, Field(ge=0)]


class QuestionRepository(Protocol):
    def list(self, lesson_id: str) -> tuple[QuestionPrivate, ...]: ...
    def get(self, question_id: str) -> QuestionPrivate | None: ...


class MemoryQuestionRepository:
    def __init__(self, questions=QUESTIONS):
        self._questions = {q.id: q for q in questions}
        if len(self._questions) != len(questions):
            raise ValueError("Duplicate comprehension question ID")

    def list(self, lesson_id):
        return tuple(q for q in self._questions.values() if q.lesson_id == lesson_id)

    def get(self, question_id):
        return self._questions.get(question_id)


class CheckAttemptRepository(Protocol):
    def record(self, user_id: str, payload: dict, result: dict) -> dict: ...
    def list(self, user_id: str) -> list[dict]: ...


class MemoryCheckAttemptRepository:
    def __init__(self):
        self._lock = RLock()
        self._attempts = {}

    def record(self, user_id, payload, result):
        with self._lock:
            key = (user_id, payload["attempt_id"])
            previous = self._attempts.get(key)
            if previous is not None:
                if previous[0] != payload:
                    raise Conflict()
                return deepcopy(previous[1])
            self._attempts[key] = (deepcopy(payload), deepcopy(result))
            return deepcopy(result)

    def list(self, user_id):
        with self._lock:
            return [deepcopy(result) for (owner, _), (_, result) in self._attempts.items() if owner == user_id]


class ComprehensionService:
    def __init__(self, lessons: LessonRepository, questions: QuestionRepository, attempts: CheckAttemptRepository):
        self.lessons, self.questions, self.attempts = lessons, questions, attempts

    def submit(self, user_id, body: CheckAttempt):
        question = self.questions.get(body.question_id)
        if question is None:
            raise NotFound()
        lesson = self.lessons.get(question.lesson_id)
        if lesson is None:
            raise NotFound()
        if body.answer >= len(question.options):
            raise ValueError("Invalid option index")
        correct = body.answer == question.answer
        if correct:
            recommendation = {"action": "practice_exercise" if lesson.exercise_ids else "await_exercise_content",
                              "exercise_id": lesson.exercise_ids[0] if lesson.exercise_ids else None}
        elif lesson.alternative_explanations:
            recommendation = {"action": "review_alternative_explanation", "alternative_index": 0,
                              "text": lesson.alternative_explanations[0]}
        elif lesson.worked_examples:
            recommendation = {"action": "review_worked_example", "example_index": 0,
                              "example": lesson.worked_examples[0].model_dump(mode="json")}
        else:
            recommendation = {"action": "review_explanation", "text": lesson.explanation}
        result = {"attempt_id": body.attempt_id, "question_id": question.id, "lesson_id": lesson.id,
                  "correct": correct, "feedback": question.correct_feedback if correct else question.incorrect_feedback,
                  "recommendation": {"lesson_id": lesson.id, **recommendation}, "mastery_awarded": False,
                  "created_at": datetime.now(timezone.utc).isoformat()}
        return self.attempts.record(user_id, body.model_dump(), result)


def comprehension_router(service: ComprehensionService):
    router = APIRouter(prefix="/api/v1", tags=["Comprehension"])

    @router.get("/lessons/{lesson_id}/comprehension", response_model=dict[str, list[QuestionPublic]])
    def questions(lesson_id: Annotated[str, Field(min_length=1, max_length=100)], identity: Identity = Depends(require_identity)):
        if service.lessons.get(lesson_id) is None:
            raise HTTPException(404, "Microlección no encontrada")
        return {"questions": [q.public() for q in service.questions.list(lesson_id)]}

    @router.post("/comprehension-attempts")
    def submit(body: CheckAttempt, identity: Identity = Depends(require_identity)):
        try:
            return service.submit(identity.internal_id, body)
        except NotFound:
            raise HTTPException(404, "Pregunta o microlección no encontrada")
        except Conflict:
            raise HTTPException(409, "Identificador de intento reutilizado con otro contenido")
        except ValueError:
            raise HTTPException(422, "Índice de opción inválido")

    @router.get("/me/comprehension-attempts")
    def history(identity: Identity = Depends(require_identity)):
        return {"attempts": service.attempts.list(identity.internal_id)}

    return router
