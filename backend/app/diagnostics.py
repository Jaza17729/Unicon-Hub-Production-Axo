from copy import deepcopy
from threading import RLock
from typing import Protocol
from uuid import uuid4
from datetime import datetime, timezone
from .skills import QUESTIONS, VERSION, evaluate
from .repositories import NotFound, Conflict


class DiagnosticRepository(Protocol):
    def start(self, user_id: str, request_id: str) -> dict: ...
    def list(self, user_id: str) -> list[dict]: ...
    def get(self, user_id: str, diagnostic_id: str) -> dict: ...
    def answer(self, user_id: str, diagnostic_id: str, question_id: str, answer: int) -> dict: ...


class MemoryDiagnosticRepository:
    def __init__(self):
        self.lock=RLock()
        self.sessions={}
        self.starts={}

    def start(self,user_id,request_id):
        with self.lock:
            key=(user_id,request_id)
            if key not in self.starts:
                sid=str(uuid4())
                self.starts[key]=sid
                self.sessions[sid]={"id":sid,"owner":user_id,"version":VERSION,"created_at":datetime.now(timezone.utc).isoformat(),"answers":{}}
            return self.get(user_id,self.starts[key])

    def get(self,user_id,diagnostic_id):
        with self.lock:
            s=self.sessions.get(diagnostic_id)
            if s is None or s["owner"]!=user_id: raise NotFound()
            return deepcopy({k:v for k,v in s.items() if k!="owner"})

    def list(self,user_id):
        with self.lock:
            return [self.get(user_id,k) for k,s in self.sessions.items() if s["owner"]==user_id]

    def answer(self,user_id,diagnostic_id,question_id,answer):
        with self.lock:
            s=self.get(user_id,diagnostic_id)
            q=next((q for q in QUESTIONS if q["id"]==question_id),None)
            if q is None: raise NotFound()
            if type(answer) is not int or not 0<=answer<len(q["options"]): raise ValueError("Invalid option index")
            if question_id in s["answers"]:
                if s["answers"][question_id]!=answer: raise Conflict()
                return s
            expected=next((q["id"] for q in QUESTIONS if q["id"] not in s["answers"]),None)
            if question_id!=expected: raise Conflict()
            self.sessions[diagnostic_id]["answers"][question_id]=answer
            return self.get(user_id,diagnostic_id)


class DiagnosticService:
    def __init__(self,repository): self.repository=repository

    def view(self,session):
        result=evaluate(session["answers"])
        return {"id":session["id"],"version":session["version"],"created_at":session["created_at"],"status":"completed" if result["complete"] else "in_progress","answered":result["answered"],"total":result["total"],"questions":[{k:v for k,v in q.items() if k!="answer"} for q in QUESTIONS],"answered_question_ids":list(session["answers"])}

    def latest_result(self,user_id):
        sessions=self.repository.list(user_id)
        completed=[s for s in sessions if len(s["answers"])==len(QUESTIONS)]
        return evaluate(completed[-1]["answers"]) if completed else None
