from dataclasses import dataclass, replace

MATH = ("suma", "resta", "comparacion", "multiplicacion", "division", "fracciones", "decimales", "cambio", "varios-pasos")
READING_NODES = tuple(f"lectura-{level}{suffix}" for level in (1, 2, 3) for suffix in ("a", "b", "j"))
READING_SKILLS = ("datos", "secuencia", "inferencia", "idea", "opinion", "vocab")

@dataclass(frozen=True)
class Exercise:
    id: str
    subject: str
    skill_id: str
    node_id: str | None
    difficulty: int
    prompt: str
    answer: str | int | float | tuple[int, ...]
    hints: tuple[str, ...]
    answer_type: str = "text"
    options: tuple[str, ...] = ()
    choice_ids: tuple[str, ...] = ()
    tolerance: float = 0
    accepted: tuple[str, ...] = ()
    case_sensitive: bool = False
    strip_accents: bool = False
    passage_json: str | None = None
    synthetic: bool = True
    source: str = "synthetic-demo"

# Synthetic examples; IDs and educational content require content-owner approval.
EXERCISES = (
    Exercise("demo-suma-001", "matematicas", "suma", "suma", 1, "¿Cuánto es 3 + 4?", "7", ("Empieza con tres objetos.", "Añade cuatro objetos y cuenta el total.")),
    Exercise("demo-resta-001", "matematicas", "resta", "resta", 1, "¿Cuánto es 9 - 2?", "7", ("Empieza en nueve.", "Cuenta dos pasos hacia atrás.")),
    Exercise("demo-lectura-datos-001", "lectura", "datos", "lectura-1a", 1, "Luna riega el huerto. ¿Qué cuida Luna?", "huerto", ("Busca el lugar que recibe agua.", "Relee la oración después de la palabra riega.")),
)

EXERCISES = (replace(EXERCISES[0], answer=1, answer_type="choice", options=("6", "7", "8")), replace(EXERCISES[1], answer=7, answer_type="number"), EXERCISES[2])

# Additional synthetic demo content; not the team's definitive exercise bank.
EXERCISES += (
    Exercise("demo-fracciones-001", "matematicas", "fracciones", "fracciones", 2,
             "Una hoja se divide en cuatro partes iguales y se colorea una. ¿Qué fracción se coloreó?",
             1, ("Cuenta cuántas partes iguales forman la hoja.", "El numerador cuenta las partes coloreadas."),
             "choice", ("Cuatro enteros", "Un cuarto", "Un medio")),
    Exercise("demo-inferencia-001", "lectura", "inferencia", "lectura-1j", 1,
             "Luis entra con botas mojadas y un paraguas abierto. ¿Qué conclusión apoyan esas pistas?",
             0, ("Relaciona las botas mojadas con el paraguas.", "Busca una conclusión apoyada por ambas pistas, sin inventar detalles."),
             "choice", ("Es probable que esté lloviendo afuera.", "Luis perdió sus llaves.", "Luis acaba de nadar en el mar.")),
)

def public(ex):
    import json
    payload = {"id": ex.id, "subject": ex.subject, "skill_id": ex.skill_id, "node_id": ex.node_id, "difficulty": ex.difficulty, "prompt": ex.prompt, "answer_type": ex.answer_type, "options": list(ex.options), "choice_ids": list(ex.choice_ids), "synthetic": ex.synthetic, "hint_count": len(ex.hints), "source": ex.source}
    if ex.passage_json: payload["passage"] = json.loads(ex.passage_json)
    return payload


def validate_answer(ex, answer):
    from math import isfinite
    if ex.answer_type == "text":
        valid = type(answer) is str and bool(answer.strip())
    elif ex.answer_type == "number":
        valid = type(answer) is int or (type(answer) is float and isfinite(answer))
    elif ex.answer_type == "choice":
        valid = (type(answer) is int and 0 <= answer < len(ex.options)) or (type(answer) is str and answer in ex.choice_ids)
    elif ex.answer_type == "multi_choice":
        valid = type(answer) is list and bool(answer) and all(type(i) is int and 0 <= i < len(ex.options) for i in answer) and len(set(answer)) == len(answer)
    else:
        valid = False
    if not valid:
        raise ValueError("Respuesta incompatible con el ejercicio")


def grade(ex, answer):
    validate_answer(ex, answer)
    if ex.answer_type == "text":
        import unicodedata
        def normalize(value):
            value = " ".join(value.strip().split()) if ex.accepted else value.strip()
            if not ex.case_sensitive: value = value.casefold()
            if ex.strip_accents:
                value = "".join(c for c in unicodedata.normalize("NFD", value) if unicodedata.category(c) != "Mn")
            return value
        return normalize(answer) in {normalize(v) for v in (ex.accepted or (ex.answer,))}
    if ex.answer_type == "multi_choice":
        return set(answer) == set(ex.answer)
    if ex.answer_type == "number":
        from decimal import Decimal
        return abs(Decimal(str(answer)) - Decimal(str(ex.answer))) <= Decimal(str(ex.tolerance))
    if ex.answer_type == "choice" and type(answer) is str:
        answer = ex.choice_ids.index(answer)
    return answer == ex.answer
