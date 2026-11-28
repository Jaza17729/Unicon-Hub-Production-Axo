"""Read-only classroom analytics. Missing observations never imply weakness."""
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException

from .auth import Identity, require_teacher
from .skills import evaluate, route_progress, tree, NODES


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def practice_summary(history):
    correct = sum(bool(r["correct"]) for r in history)
    # A served hint can appear on several attempts within the same session.
    hints = {}
    for r in history:
        key = (r.get("session_id"), r["exercise_id"])
        hints[key] = max(hints.get(key, 0), r["hints_used"])
    return {"attempts": len(history), "correct": correct, "accuracy": ratio(correct, len(history)),
            "distinct_exercises": len({r["exercise_id"] for r in history}),
            "hints_used": sum(hints.values()), "data_status": "observed" if history else "no_data"}


def comprehension_summary(records):
    latest = {r["question_id"]: r for r in records}
    successes = sum(bool(r["correct"]) for r in records)
    latest_correct = sum(bool(r["correct"]) for r in latest.values())
    return {"attempts": len(records), "correct": successes, "accuracy": ratio(successes, len(records)),
            "questions_attempted": len(latest), "latest_correct": latest_correct,
            "latest_accuracy": ratio(latest_correct, len(latest)),
            "data_status": "observed" if records else "no_data", "evidence_type": "immediate_comprehension"}


def evolution(history, checks):
    days = defaultdict(lambda: {"exercise_attempts": 0, "exercise_correct": 0,
                                "comprehension_attempts": 0, "comprehension_correct": 0})
    for records, prefix in ((history, "exercise"), (checks, "comprehension")):
        for r in records:
            day = days[r["created_at"][:10]]
            day[prefix + "_attempts"] += 1
            day[prefix + "_correct"] += int(r["correct"])
    total, correct = 0, 0
    output = []
    for date, counts in sorted(days.items()):
        total += counts["exercise_attempts"]
        correct += counts["exercise_correct"]
        output.append({"date": date, **counts, "cumulative_exercise_attempts": total,
                       "cumulative_exercise_accuracy": ratio(correct, total)})
    return output


class ClassroomAnalytics:
    def __init__(self, classrooms, diagnostics, practice, comprehension):
        self.classrooms, self.diagnostics = classrooms, diagnostics
        self.practice, self.comprehension = practice, comprehension
        self.demo_history = None

    def _student(self, student_id):
        sessions = self.diagnostics.repository.list(student_id)
        completed = [s for s in sessions if evaluate(s["answers"])["complete"]]
        selected = completed[-1] if completed else (sessions[-1] if sessions else None)
        diagnostic = evaluate(selected["answers"]) if selected else evaluate({})
        result = diagnostic if completed else None
        progress = route_progress(self.practice.progress(student_id), self.practice.exercises())
        history = progress.get("history", [])
        checks = self.comprehension.attempts.list(student_id)
        nodes = tree(result, progress)
        by_exercise = {e.id: e for e in self.practice.exercises()}
        skills = []
        for item in diagnostic["skills"]:
            records = [r for r in history if r["exercise_id"] in by_exercise
                       and by_exercise[r["exercise_id"]].skill_id == item["skill_id"]
                       and by_exercise[r["exercise_id"]].subject == item["area"]]
            skills.append({**item, "practice": practice_summary(records)})
        lessons = []
        for lesson_id in sorted({r["lesson_id"] for r in checks}):
            lessons.append({"lesson_id": lesson_id,
                            **comprehension_summary([r for r in checks if r["lesson_id"] == lesson_id])})
        return {"student_id": student_id,
                "diagnostics": {"started": len(sessions), "completed": len(completed),
                                "data_status": "completed" if completed else ("partial" if sessions else "no_data"),
                                "selected_id": selected["id"] if selected else None,
                                "result": diagnostic},
                "skills": skills,
                "needs_reinforcement": [s["skill_id"] for s in skills if s["signal"] == "needs_review"],
                "practice": practice_summary(history), "xp": progress["xp"],
                "comprehension": {**comprehension_summary(checks), "lessons": lessons},
                "nodes": [{"id": n["id"], "area": n["area"], "status": n["status"],
                           "placement": n["placement"], "mastery": n["mastery"]} for n in nodes],
                "evolution": evolution(history, checks)}

    def student(self, owner_id, classroom_id, student_id):
        members = self.classrooms.students(owner_id, classroom_id)
        if not any(m.student_id == student_id for m in members):
            raise HTTPException(404, "Estudiante no inscrito en el aula")
        result = {"classroom_id": classroom_id, **self._student(student_id)}
        if self.demo_history:
            result["historical_synthetic"] = self.demo_history.student(student_id)
        return result

    def statistics(self, owner_id, classroom_id):
        members = self.classrooms.students(owner_id, classroom_id)
        students = [self._student(m.student_id) for m in members]
        skills = []
        for area, skill in sorted({(n["area"], s) for n in NODES for s in n["skills"]}):
            observations = [next(s for s in student["skills"] if s["area"] == area and s["skill_id"] == skill) for student in students]
            evaluated = [s for s in observations if s["status"] == "evaluated"]
            correct = sum(s["correct"] for s in evaluated)
            total = sum(s["total"] for s in evaluated)
            attempts = sum(s["practice"]["attempts"] for s in observations)
            practice_correct = sum(s["practice"]["correct"] for s in observations)
            skills.append({"area": area, "skill_id": skill, "evaluated_students": len(evaluated),
                           "not_evaluated_students": len(observations) - len(evaluated),
                           "needs_review_students": sum(s["signal"] == "needs_review" for s in evaluated),
                           "diagnostic_correct": correct, "diagnostic_answers": total,
                           "diagnostic_accuracy": ratio(correct, total), "practice_attempts": attempts,
                           "practice_correct": practice_correct, "practice_accuracy": ratio(practice_correct, attempts)})
        attempts = sum(s["practice"]["attempts"] for s in students)
        correct = sum(s["practice"]["correct"] for s in students)
        check_attempts = sum(s["comprehension"]["attempts"] for s in students)
        check_correct = sum(s["comprehension"]["correct"] for s in students)
        lessons = []
        lesson_ids = sorted({l["lesson_id"] for s in students for l in s["comprehension"]["lessons"]})
        for lesson_id in lesson_ids:
            rows = [l for s in students for l in s["comprehension"]["lessons"] if l["lesson_id"] == lesson_id]
            total = sum(l["attempts"] for l in rows)
            successes = sum(l["correct"] for l in rows)
            lessons.append({"lesson_id": lesson_id, "students_with_data": len(rows), "attempts": total,
                            "correct": successes, "accuracy": ratio(successes, total)})
        timeline = defaultdict(lambda: {"exercise_attempts": 0, "exercise_correct": 0,
                                       "comprehension_attempts": 0, "comprehension_correct": 0})
        for student in students:
            for day in student["evolution"]:
                for key in timeline[day["date"]]:
                    timeline[day["date"]][key] += day[key]
        return {"classroom_id": classroom_id, "enrolled_students": len(students),
                "students_without_diagnostic": sum(s["diagnostics"]["started"] == 0 for s in students),
                "diagnostics_started": sum(s["diagnostics"]["started"] for s in students),
                "diagnostics_completed": sum(s["diagnostics"]["completed"] for s in students),
                "students_with_completed_diagnostic": sum(s["diagnostics"]["completed"] > 0 for s in students),
                "skills": skills, "skills_needing_reinforcement": [s for s in skills if s["needs_review_students"] > 0],
                "practice": {"attempts": attempts, "correct": correct, "accuracy": ratio(correct, attempts),
                             "hints_used": sum(s["practice"]["hints_used"] for s in students),
                             "student_exercise_pairs": sum(s["practice"]["distinct_exercises"] for s in students),
                             "students_with_data": sum(s["practice"]["attempts"] > 0 for s in students)},
                "comprehension": {"attempts": check_attempts, "correct": check_correct,
                                  "accuracy": ratio(check_correct, check_attempts), "lessons": lessons,
                                  "evidence_type": "immediate_comprehension"},
                "demonstrated_mastery": {"student_node_pairs": sum(n["mastery"] for s in students for n in s["nodes"]),
                                         "evidence_type": "provisional_distinct_exercise_first_attempts"},
                "evolution": [{"date": day, **counts} for day, counts in sorted(timeline.items())],
                "scope": "current_members_lifetime_learning", "snapshot_atomic": False,
                **({"historical_synthetic": self.demo_history.statistics([m.student_id for m in members])} if self.demo_history else {})}


def analytics_router(service: ClassroomAnalytics):
    router = APIRouter(prefix="/api/v1/classrooms", tags=["Teacher analytics"])

    @router.get("/{classroom_id}/statistics")
    def statistics(classroom_id: str, identity: Identity = Depends(require_teacher)):
        return service.statistics(identity.internal_id, classroom_id)

    @router.get("/{classroom_id}/students/{student_id}/progress")
    def student(classroom_id: str, student_id: str, identity: Identity = Depends(require_teacher)):
        return service.student(identity.internal_id, classroom_id, student_id)

    return router
