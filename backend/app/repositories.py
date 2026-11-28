from copy import deepcopy
from threading import RLock
from typing import Protocol
from .education import EXERCISES, grade, validate_answer
from uuid import uuid4
from datetime import datetime, timezone
from dataclasses import dataclass

@dataclass(frozen=True)
class RewardPolicy:
    def award(self, hints):
        return max(5, 10 - 2 * hints)

class Repository(Protocol):
    def exercises(self): ...
    def progress(self, user_id: str) -> dict: ...
    def create_session(self, user_id: str, exercise_id: str) -> dict: ...
    def hint(self, user_id: str, exercise_id: str, index: int, session_id: str | None = None) -> dict: ...
    def attempt(self, user_id: str, payload: dict) -> dict: ...

class NotFound(Exception): pass
class Conflict(Exception): pass
class InvalidHint(Exception): pass

class MemoryRepository:
    persistence_mode = "memory"

    def __init__(self, exercises=EXERCISES, reward_policy=None):
        self.lock = RLock()
        self.catalog = {e.id: e for e in exercises}
        self.progress_by_user = {}
        self.attempts = {}
        self.sessions = {}
        self.legacy_sessions = {}
        self.rewarded = set()
        self.reward_policy = reward_policy or RewardPolicy()

    def exercises(self):
        return tuple(self.catalog.values())

    def progress(self, user_id):
        with self.lock:
            return deepcopy(self.progress_by_user.get(user_id, {"xp": 0, "attempts": 0, "correct": 0, "skills": {}, "history": []}))

    def create_session(self, user_id, exercise_id):
        with self.lock:
            if exercise_id not in self.catalog: raise NotFound()
            sid = str(uuid4())
            self.sessions[sid] = {"session_id": sid, "owner": user_id, "exercise_id": exercise_id, "hints": [], "attempts": [], "status": "active"}
            return self.session_public(self.sessions[sid])

    @staticmethod
    def session_public(session):
        return deepcopy({k: v for k, v in session.items() if k != "owner"})

    def resolve_session(self, user_id, exercise_id, session_id):
        if session_id is None:
            key = (user_id, exercise_id)
            session_id = self.legacy_sessions.get(key)
            if session_id is None or self.sessions[session_id]["status"] != "active":
                session_id = self.create_session(user_id, exercise_id)["session_id"]
                self.legacy_sessions[key] = session_id
        session = self.sessions.get(session_id)
        if session is None or session["owner"] != user_id or session["exercise_id"] != exercise_id:
            raise NotFound()
        return session

    def hint(self, user_id, exercise_id, index, session_id=None):
        with self.lock:
            e = self.catalog.get(exercise_id)
            if e is None: raise NotFound()
            session = self.resolve_session(user_id, exercise_id, session_id)
            if session["status"] != "active": raise Conflict()
            served = session["hints"]
            if index < 0 or index >= len(e.hints) or index > len(served): raise InvalidHint()
            if index == len(served): served.append(index)
            return {"hint": e.hints[index], "has_more": index + 1 < len(e.hints), "session_id": session["session_id"]}

    def attempt(self, user_id, payload):
        with self.lock:
            key = (user_id, payload["attempt_id"])
            previous = self.attempts.get(key)
            if previous:
                if previous[0] != payload or type(previous[0]["answer"]) is not type(payload["answer"]): raise Conflict()
                return deepcopy(previous[1])
            e = self.catalog.get(payload["exercise_id"])
            if e is None: raise NotFound()
            validate_answer(e, payload["answer"])
            session = self.resolve_session(user_id, e.id, payload.get("session_id"))
            if session["status"] != "active": raise Conflict()
            served = len(session["hints"])
            if payload["hints_used"] != served: raise InvalidHint()
            correct = grade(e, payload["answer"])
            reward_key = (user_id, e.id)
            xp = self.reward_policy.award(served) if correct and reward_key not in self.rewarded else 0
            progress = self.progress(user_id)
            progress["attempts"] += 1
            progress["correct"] += int(correct)
            progress["xp"] += xp
            skill = progress["skills"].setdefault(e.skill_id, {"attempts": 0, "correct": 0})
            skill["attempts"] += 1
            skill["correct"] += int(correct)
            result = {"correct": correct, "feedback": "¡Bien hecho!" if correct else "Todavía no. Revisa tu razonamiento e inténtalo de nuevo.", "xp_awarded": xp, "progress": progress}
            progress["history"].append({"attempt_id": payload["attempt_id"], "exercise_id": e.id, "session_id": session["session_id"], "correct": correct, "hints_used": served, "duration_ms": payload["duration_ms"], "xp_awarded": xp, "created_at": datetime.now(timezone.utc).isoformat()})
            session["attempts"].append(payload["attempt_id"])
            if correct:
                session["status"] = "completed"
                self.rewarded.add(reward_key)
            self.progress_by_user[user_id] = progress
            self.attempts[key] = (deepcopy(payload), deepcopy(result))
            return deepcopy(result)
