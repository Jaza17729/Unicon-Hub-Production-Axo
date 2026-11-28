"""Compose existing diagnostic, route, lesson, check and practice evidence."""
from .skills import recommend, tree


def recommend_learning(result, progress, exercises, lessons, questions, checks):
    base = recommend(result, progress, exercises)
    if not result or not result["complete"]:
        return base
    nodes = {n["id"]: n for n in tree(result, progress)}
    accessible = {key for key, n in nodes.items() if n["status"] not in {"locked", "not_evaluated", "mastered"}}
    catalog = {e.id: e for e in exercises}
    lesson = None
    # Resume the latest conceptual check only within the user's accessible route.
    if checks:
        candidate = lessons.get(checks[-1]["lesson_id"])
        if candidate and candidate.node_id in accessible:
            lesson = candidate
    if lesson is None:
        lesson = next((l for l in lessons.list(base.get("skill_id"))
                       if l.node_id == base.get("node_id") and l.node_id in accessible), None)
    if lesson is None:
        return base
    lesson_checks = [c for c in checks if c["lesson_id"] == lesson.id]
    latest = lesson_checks[-1] if lesson_checks else None
    practice = [r for r in progress.get("history", []) if r["exercise_id"] in lesson.exercise_ids]
    last_practice = practice[-1] if practice else None
    evidence = [{"source": "diagnostic", "items": nodes[lesson.node_id]["evidence"]}]
    response = {"skill_id": lesson.skill_id, "node_id": lesson.node_id, "lesson_id": lesson.id,
                "evidence": evidence, "mastery_awarded": False}
    if latest:
        evidence.append({"source": "comprehension", "attempt_id": latest["attempt_id"], "correct": latest["correct"]})
    if last_practice:
        evidence.append({"source": "practice", "attempt_id": last_practice["attempt_id"],
                         "correct": last_practice["correct"], "hints_used": last_practice["hints_used"]})
    if latest and not latest["correct"]:
        return {**response, **latest["recommendation"], "reason": "La última comprobación requiere refuerzo conceptual."}
    if last_practice and (latest is None or last_practice["created_at"] >= latest["created_at"]):
        if not last_practice["correct"] or last_practice["hints_used"]:
            return {**response, "action": "review_alternative_explanation" if lesson.alternative_explanations else "review_worked_example",
                    "alternative_index": 0 if lesson.alternative_explanations else None,
                    "example_index": 0 if lesson.worked_examples else None,
                    "reason": "La práctica tuvo errores o necesitó pistas; revisa el concepto antes de continuar."}
    required = {q.id for q in questions.list(lesson.id)}
    latest_by_question = {c["question_id"]: c for c in lesson_checks}
    understood = bool(required) and all(latest_by_question.get(q, {}).get("correct") for q in required)
    if not understood:
        return {**response, "action": "view_lesson", "reason": "Consulta explicación y ejemplo; después comprueba la comprensión.",
                "sequence": ["explanation", "worked_example", "comprehension"],
                "question_ids": sorted(required)}
    available = [eid for eid in lesson.exercise_ids if eid in catalog and catalog[eid].skill_id == lesson.skill_id]
    if not available:
        return {**response, "action": "await_exercise_content", "exercise_id": None, "reason": "No hay un ejercicio compatible disponible."}
    attempted = {r["exercise_id"] for r in practice}
    exercise_id = next((eid for eid in available if eid not in attempted), available[0])
    return {**response, "action": "practice_exercise", "exercise_id": exercise_id,
            "reason": "Comprensión comprobada; practica sin confundir un acierto con dominio. La recompensa principal no se repite."}
