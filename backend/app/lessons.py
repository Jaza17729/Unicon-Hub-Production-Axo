"""Read-only demonstration lessons, independent of grading and learning progress."""
from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .auth import Identity, require_identity


Text = Annotated[str, Field(min_length=1, max_length=5000)]


class WorkedExample(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    title: Text
    steps: Annotated[tuple[Text, ...], Field(min_length=1)]
    accessible_text: Text


class Lesson(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Annotated[str, Field(min_length=1, max_length=100)]
    skill_id: Annotated[str, Field(min_length=1, max_length=100)]
    node_id: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    title: Text
    objective: Text
    difficulty: Annotated[StrictInt, Field(ge=1, le=3)]
    explanation: Text
    alternative_explanations: tuple[Text, ...] = ()
    worked_examples: tuple[WorkedExample, ...]
    accessible_text: Text
    exercise_ids: tuple[str, ...] = ()
    synthetic: bool = True


DEMO_LESSONS = (
    Lesson(
        id="demo-lesson-suma-001", skill_id="suma", node_id="suma",
        title="Juntar cantidades", objective="Explicar cómo una suma reúne dos cantidades.",
        difficulty=1,
        explanation="Sumar es reunir cantidades. El resultado cuenta todos los objetos de los dos grupos.",
        alternative_explanations=("Imagina dos montones de semillas. Al juntarlos, cuenta cada semilla una sola vez.",),
        worked_examples=(WorkedExample(title="Dos y tres semillas", steps=(
            "Coloca dos semillas en un grupo.", "Agrega tres semillas del segundo grupo.",
            "Cuenta las cinco semillas: dos más tres es igual a cinco."),
            accessible_text="Dos semillas más tres semillas forman cinco semillas."),),
        accessible_text="Sumar significa juntar. Dos más tres es igual a cinco. Cuenta cada objeto una sola vez.",
        exercise_ids=("demo-suma-001",),
    ),
    Lesson(
        id="demo-lesson-fracciones-001", skill_id="fracciones", node_id="fracciones",
        exercise_ids=("demo-fracciones-001",),
        title="Partes iguales de un entero", objective="Reconocer que una fracción requiere partes del mismo tamaño.",
        difficulty=2,
        explanation="Una fracción describe partes iguales de un entero. El denominador indica en cuántas partes iguales se divide; el numerador, cuántas se toman.",
        alternative_explanations=("Dobla una hoja en cuatro partes iguales. Si coloreas una, has coloreado un cuarto de la hoja.",),
        worked_examples=(WorkedExample(title="Una tortilla en cuatro partes", steps=(
            "Divide una tortilla en cuatro partes iguales.", "Toma una de esas partes.",
            "Tomaste un cuarto: una parte de cuatro partes iguales."),
            accessible_text="Una tortilla dividida en cuatro partes iguales. Una de esas partes es un cuarto."),),
        accessible_text="Un cuarto significa una de cuatro partes iguales de un entero. Las partes deben tener el mismo tamaño.",
    ),
    Lesson(
        id="demo-lesson-inferencia-001", skill_id="inferencia", node_id="lectura-1j",
        exercise_ids=("demo-inferencia-001",),
        title="Concluir con pistas del texto", objective="Justificar una inferencia usando evidencia del texto.",
        difficulty=1,
        explanation="Inferir es obtener una conclusión apoyada en pistas del texto. Distingue lo que el texto dice de lo que puedes concluir; no agregues detalles sin evidencia.",
        alternative_explanations=("Piensa como detective: señala la pista y explica cómo apoya tu conclusión.",),
        worked_examples=(WorkedExample(title="El paraguas de Ana", steps=(
            "Lee: Ana cerró su paraguas mojado al entrar.",
            "Identifica la pista: el paraguas está mojado.",
            "Es razonable pensar que estuvo lloviendo, aunque el texto no lo afirma directamente."),
            accessible_text="Ana cerró un paraguas mojado. El agua en el paraguas es una pista de que pudo estar lloviendo."),),
        accessible_text="Una inferencia es una conclusión apoyada en pistas. Un paraguas mojado permite pensar que pudo llover; no permite saber a qué hora empezó.",
    ),
)


class LessonRepository(Protocol):
    def list(self, skill_id: str | None = None, difficulty: int | None = None) -> tuple[Lesson, ...]: ...
    def get(self, lesson_id: str) -> Lesson | None: ...


class MemoryLessonRepository:
    def __init__(self, lessons=DEMO_LESSONS):
        self._lessons = {lesson.id: lesson for lesson in lessons}
        if len(self._lessons) != len(lessons):
            raise ValueError("Duplicate lesson ID")

    def list(self, skill_id=None, difficulty=None):
        return tuple(lesson for lesson in self._lessons.values()
                     if (skill_id is None or lesson.skill_id == skill_id)
                     and (difficulty is None or lesson.difficulty == difficulty))

    def get(self, lesson_id):
        return self._lessons.get(lesson_id)


def lesson_router(repository: LessonRepository):
    router = APIRouter(prefix="/api/v1/lessons", tags=["Lessons"])

    @router.get("", response_model=dict[str, list[Lesson]])
    def lessons(skill_id: str | None = Query(None, min_length=1, max_length=100),
                difficulty: int | None = Query(None, ge=1, le=3),
                identity: Identity = Depends(require_identity)):
        return {"lessons": repository.list(skill_id, difficulty)}

    @router.get("/{lesson_id}", response_model=Lesson)
    def lesson(lesson_id: Annotated[str, Field(min_length=1, max_length=100)],
               identity: Identity = Depends(require_identity)):
        result = repository.get(lesson_id)
        if result is None:
            raise HTTPException(404, "Microlección no encontrada")
        return result

    return router
