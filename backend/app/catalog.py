"""Validated versioned source content, independent of repositories."""
import json
from pathlib import Path
from .content_validation import read_json, validate
from .education import Exercise, MATH, READING_SKILLS

DATA_ROOT = Path(__file__).resolve().parents[1] / "content"
SOURCE_ROOT = Path(__file__).resolve().parents[2] / "database_files"


def content_path(name):
    return (DATA_ROOT if (DATA_ROOT / name).exists() else SOURCE_ROOT) / name


SUBJECTS = {"math": "matematicas", "reading": "lectura", "spelling": "ortografia"}
SPELLING = {"accent", "bv", "csz", "gj", "h", "homophones", "other"}
READING_NODES = {"datos": "lectura-1a", "secuencia": "lectura-2a", "inferencia": "lectura-1j",
                 "idea": "lectura-2j", "opinion": "lectura-3a", "vocab": "lectura-2b"}


def adapt(item):
    kind = item["type"]
    key = item["answer_key"]
    options = item.get("options", [])
    expected = {"multiple_choice": {"choice_id"}, "numeric": {"value", "tolerance"},
                "short_text": {"accepted", "case_sensitive", "strip_accents"}}[kind]
    if not expected <= key.keys(): raise ValueError("Answer key does not match interaction type")
    skills = {"math": set(MATH), "reading": set(READING_SKILLS), "spelling": SPELLING}
    if item["skill_id"] not in skills[item["subject"]]: raise ValueError("Skill/subject mismatch")
    option_ids = tuple(o["id"] for o in options)
    if len(set(option_ids)) != len(option_ids): raise ValueError("Duplicate option ID")
    if len({o["text"] for o in options}) != len(options): raise ValueError("Duplicate option text")
    if kind == "multiple_choice" and key["choice_id"] not in option_ids: raise ValueError("Unknown answer choice")
    if kind == "short_text" and item["subject"] == "spelling" and key["strip_accents"]: raise ValueError("Spelling must preserve accents")
    passage = item.get("passage")
    if passage:
        ids = [p["id"] for p in passage["paragraphs"]]
        if len(ids) != len(set(ids)) or not set(item.get("evidence_paragraphs", [])) <= set(ids): raise ValueError("Invalid passage references")
    if item["subject"] == "reading" and not item.get("evidence_paragraphs"): raise ValueError("Missing reading evidence")
    answer = option_ids.index(key["choice_id"]) if kind == "multiple_choice" else (key["value"] if kind == "numeric" else key["accepted"][0])
    return Exercise(id=item["id"], subject=SUBJECTS[item["subject"]], skill_id=item["skill_id"],
                    node_id=item["skill_id"] if item["subject"] == "math" else READING_NODES.get(item["skill_id"]),
                    difficulty={"easy": 1, "medium": 2, "hard": 3}[item["difficulty"]], prompt=item["prompt"],
                    answer=answer, hints=tuple(item["hints"]), answer_type={"multiple_choice": "choice", "numeric": "number", "short_text": "text"}[kind],
                    options=tuple(o["text"] for o in options), choice_ids=option_ids,
                    tolerance=key.get("tolerance", 0), accepted=tuple(key.get("accepted", [])),
                    case_sensitive=key.get("case_sensitive", False), strip_accents=key.get("strip_accents", False),
                    passage_json=json.dumps(passage, ensure_ascii=False) if passage else None,
                    synthetic=False, source=item["source"])


def load_catalog(path=None, schema_path=None):
    items = read_json(path or content_path("exercises.json"))
    schema = read_json(schema_path or content_path("exercise.schema.json"))
    if not isinstance(items, list) or not items: raise ValueError("Empty/invalid catalog")
    result, seen = [], set()
    for item in items:
        validate(item, schema)
        if item["id"] in seen: raise ValueError("Duplicate exercise ID")
        seen.add(item["id"])
        result.append(adapt(item))
    return tuple(result)
