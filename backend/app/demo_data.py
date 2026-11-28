"""Explicit development-only historical demo, never authentic attempt evidence."""
from collections import Counter
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import json
from threading import RLock

from .auth import Identity, MockAuthenticator
from .catalog import content_path
from .classrooms import Classroom, ClassroomMembership, MemoryClassroomRepository
from .content_validation import read_json, validate
from .skills import QUESTIONS, NODES, evaluate


def validate_demo(data, schema, exercise_ids):
    validate(data, schema)
    teacher, classroom, students = data["teacher"], data["classroom"], data["students"]
    if teacher["role"] != "teacher" or classroom["teacher_user_id"] != teacher["user_id"]: raise ValueError("Owner mismatch")
    if len(students) > classroom["student_capacity"]: raise ValueError("Capacity exceeded")
    users = [teacher["user_id"]] + [s["user_id"] for s in students]
    if len(users) != len(set(users)) or len({s["roster_code"] for s in students}) != len(students): raise ValueError("Duplicate user/roster")
    nodes = {n["id"] for n in NODES}
    grades, attempts = set(), set()
    differences = []
    for student in students:
        if student["role"] != "student": raise ValueError("Invalid student role")
        d = student["diagnostic"]
        answers = d["raw_answers"]
        if len(answers) > len(QUESTIONS) or (d["completed"] and len(answers) != len(QUESTIONS)): raise ValueError("Invalid diagnostic length")
        if any(type(a) is not int or not 0 <= a < len(q["options"]) for q, a in zip(QUESTIONS, answers)): raise ValueError("Invalid diagnostic index")
        if not set(student["progress"]["mastered_nodes"] + student["progress"]["placed_nodes"]) <= nodes: raise ValueError("Unknown node")
        if d["completed"]:
            if not d["submitted_at"] or not d["valuation"]: raise ValueError("Missing diagnostic result")
            if datetime.fromisoformat(d["submitted_at"].replace("Z", "+00:00")).tzinfo is None: raise ValueError("Timezone required")
            result = evaluate({q["id"]: a for q, a in zip(QUESTIONS, answers)})
            v = d["valuation"]
            if result["initial_levels"] != v["initial_levels"] or set(result["reinforcement"]) != set(v["weak_skills"]): raise ValueError("Diagnostic valuation mismatch")
            for area in ("lectura", "matematicas"):
                correct = sum(a == q["answer"] for q, a in zip(QUESTIONS, answers) if q["area"] == area)
                score = v[area + "_score"]
                if correct != score["correct"] or abs(score["percentage"] - round(100*correct/score["total"], 1)) > 0.11: raise ValueError("Diagnostic score mismatch")
            reported = {s["skill_id"]: s for s in v["skill_breakdown"]}
            if set(reported) != {s["skill_id"] for s in result["skills"]}: raise ValueError("Skill coverage mismatch")
            for skill in result["skills"]:
                row = reported[skill["skill_id"]]
                if (row["correct"], row["total"]) != (skill["correct"], skill["total"]): raise ValueError("Skill result mismatch")
        elif d["valuation"] is not None or d["submitted_at"] is not None: raise ValueError("Incomplete diagnostic has final result")
        for grade in student["activity_grades"]:
            if grade["grade_id"] in grades: raise ValueError("Duplicate grade")
            grades.add(grade["grade_id"])
            if grade["score"] > grade["max_score"] or abs(grade["percentage"] - 100*grade["score"]/grade["max_score"]) > 0.11: raise ValueError("Invalid grade")
            if datetime.fromisoformat(grade["completed_at"].replace("Z", "+00:00")).tzinfo is None: raise ValueError("Timezone required")
        for attempt in student["recent_attempts"]:
            key = (student["user_id"], attempt["attempt_id"])
            if key in attempts or attempt["exercise_id"] not in exercise_ids: raise ValueError("Duplicate/unknown historical attempt")
            attempts.add(key)
            if datetime.fromisoformat(attempt["created_at"].replace("Z", "+00:00")).tzinfo is None: raise ValueError("Timezone required")
    return differences


class DemoHistory:
    def __init__(self):
        self._lock = RLock()
        self._imports = {}
        self._students = {}

    def student(self, student_id):
        with self._lock:
            row = self._students.get(student_id)
            return {**deepcopy(row), "provenance": "historical_synthetic", "mastery_verified": False} if row else None

    def statistics(self, student_ids):
        rows = [self.student(s) for s in student_ids]
        rows = [s for s in rows if s is not None]
        completed = [s for s in rows if s["diagnostic"]["completed"]]
        grades = [g for s in rows for g in s["activity_grades"]]
        attempts = [a for s in rows for a in s["recent_attempts"]]
        summary = {"total_students": len(rows), "diagnostics_completed": len(completed),
                   "diagnostics_pending": len(rows)-len(completed)}
        for area in ("lectura", "matematicas"):
            values = [s["diagnostic"]["valuation"][area+"_score"]["percentage"] for s in completed]
            summary["average_"+area+"_pct"] = round(sum(values)/len(values), 1) if values else None
        summary["level_distribution"] = {area: {"nivel_"+str(level): sum(
            evaluate({q["id"]: a for q,a in zip(QUESTIONS,s["diagnostic"]["raw_answers"])})["initial_levels"][area] == level
            for s in completed) for level in (1,2,3)} for area in ("lectura","matematicas")}
        weak = Counter((r["area"], r["skill_id"]) for s in completed for r in evaluate({q["id"]: a for q,a in zip(QUESTIONS,s["diagnostic"]["raw_answers"])})["skills"] if r["signal"] == "needs_review")
        return {"provenance": "historical_synthetic", "summary": summary,
                "activity_grades": len(grades), "summarized_attempts": len(attempts),
                "correct_summarized_attempts": sum(a["correct"] for a in attempts),
                "accuracy": sum(a["correct"] for a in attempts)/len(attempts) if attempts else None,
                "weak_skills": [{"area": a, "skill_id": s, "students": n, "assessed": len(completed)} for (a,s),n in sorted(weak.items())],
                "authentic_attempts_created": 0, "mastery_verified": False,
                "limitations": ["No original answers or practice sessions", "Reported XP/mastered_nodes are synthetic snapshots, not verified evidence"]}


def load_demo(app, settings, path=None, schema_path=None):
    if settings.mode not in {"development", "test"} or settings.storage_mode != "memory" or settings.auth_mode != "mock":
        raise ValueError("Synthetic import requires local mock authentication and memory")
    if not isinstance(app.state.authenticator, MockAuthenticator) or not isinstance(app.state.classrooms, MemoryClassroomRepository):
        raise ValueError("Synthetic import requires demo adapters")
    data = read_json(path or content_path("data_demo_teacher_classroom_seed.json"))
    schema = read_json(schema_path or content_path("contracts_classroom_analytics.schema.json"))
    exercises = {e.id: e for e in app.state.repository.exercises()}
    validate_demo(data, schema, set(exercises))
    for student in data["students"]:
        for row in student["recent_attempts"]:
            ex = exercises[row["exercise_id"]]
            subject = {"math":"matematicas", "reading":"lectura", "spelling":"ortografia"}[row["subject"]]
            if row["skill_id"] != ex.skill_id or subject != ex.subject: raise ValueError("Historical exercise metadata mismatch")
    history = getattr(app.state, "demo_history", None) or DemoHistory()
    fingerprint = sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
    cid, teacher = data["classroom"]["classroom_id"], data["teacher"]["user_id"]
    with history._lock:
        if cid in history._imports:
            if history._imports[cid] != fingerprint: raise ValueError("Changed seed conflicts with imported data")
            return deepcopy(history._imports[cid+":report"])
        existing = set(app.state.authenticator.users)
        users = {"dev-seed-teacher": Identity("synthetic:"+teacher, teacher, "teacher", True, frozenset({"practice"}))}
        for i, student in enumerate(data["students"], 1):
            sid = student["user_id"]
            users[f"dev-seed-student-{i:02d}"] = Identity("synthetic:"+sid, sid, "student", True, frozenset({"practice"}))
        if existing & users.keys(): raise ValueError("Demo token collision")
        if {u.internal_id for u in app.state.authenticator.users.values()} & {u.internal_id for u in users.values()}:
            raise ValueError("Demo internal identity collision")
        created = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00"))
        c = data["classroom"]
        classroom = Classroom(cid, teacher, c["name"], "Synthetic classroom import; no join code imported", created, c["student_capacity"])
        memberships = tuple(ClassroomMembership(cid,s["user_id"],created) for s in data["students"])
        app.state.classrooms.import_synthetic(classroom, memberships)
        app.state.authenticator.users = {**app.state.authenticator.users, **users}
        history._students.update({s["user_id"]: deepcopy(s) for s in data["students"]})
        app.state.demo_history = history
        app.state.analytics.demo_history = history
        recomputed = history.statistics([s["user_id"] for s in data["students"]])
        differences = {k: {"reported":data["teacher_dashboard_summary"].get(k), "recomputed":v} for k,v in recomputed["summary"].items() if data["teacher_dashboard_summary"].get(k) != v}
        report = {"classroom_id":cid,"provenance":"historical_synthetic", "statistics":recomputed,
                  "summary_differences": differences, "warnings":["Historical XP includes 15-point awards; current policy max 10", "Do not treat declared mastery as demonstrated"]}
        report["reported_priority_counts"] = dict(Counter(s["diagnostic"]["valuation"]["priority_alert"]
            if s["diagnostic"]["completed"] else "pendiente" for s in data["students"]))
        report["priority_policy_verified"] = False
        history._imports[cid] = fingerprint
        history._imports[cid+":report"] = deepcopy(report)
        return report
