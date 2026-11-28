"""Deterministic prototype-compatible placement; no diagnostic mastery claims."""
import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name("diagnostic_catalog.json").read_text(encoding="utf-8"))
QUESTIONS = CATALOG["questions"]
NODES = CATALOG["nodes"]
VERSION = "prototype-17-v1-provisional"


def validate_graph(nodes):
    by_id = {n["id"]: n for n in nodes}
    if len(by_id) != len(nodes): raise ValueError("Duplicate node")
    visiting, done = set(), set()
    def visit(key):
        if key not in by_id: raise ValueError("Unknown prerequisite")
        if key in visiting: raise ValueError("Cyclic prerequisites")
        if key in done: return
        visiting.add(key)
        for dep in by_id[key]["requires"]: visit(dep)
        visiting.remove(key)
        done.add(key)
    for key in by_id: visit(key)


validate_graph(NODES)


def evaluate(answers):
    scores = {}
    for q in QUESTIONS:
        key = q["area"] + ":" + q["skill"]
        score = scores.setdefault(key, {"area": q["area"], "skill_id": q["skill"], "correct": 0, "total": 0, "question_ids": []})
        if q["id"] in answers:
            score["total"] += 1
            score["correct"] += answers[q["id"]] == q["answer"]
            score["question_ids"].append(q["id"])
    complete = len(answers) == len(QUESTIONS)
    levels = {"lectura": 1, "matematicas": 1}
    if complete:
        for area in levels:
            levels[area] = 3
            for tier in (1, 2):
                skills = {s for n in NODES if n["area"] == area and n["tier"] == tier for s in n["skills"]}
                if any(not scores.get(area+":"+s, {}).get("total") or scores[area+":"+s]["correct"] != scores[area+":"+s]["total"] for s in skills):
                    levels[area] = tier
                    break
    evidence = []
    all_skills = {(n["area"],s) for n in NODES for s in n["skills"]}
    for area, skill in sorted(all_skills):
        score = scores.get(area+":"+skill, {"correct":0,"total":0,"question_ids":[]})
        expected = sum(q["area"]==area and q["skill"]==skill for q in QUESTIONS)
        evaluated = expected > 0 and score["total"] == expected
        evidence.append({"area":area,"skill_id":skill,"status":"evaluated" if evaluated else "not_evaluated", "correct":score["correct"],"total":score["total"],"question_ids":score["question_ids"],"signal":("strength" if score["correct"]==score["total"] else "needs_review") if evaluated else "unknown"})
    return {"complete":complete,"answered":len(answers),"total":len(QUESTIONS),"initial_levels":levels,"skills":evidence,"strengths":[e["skill_id"] for e in evidence if e["signal"]=="strength"],"reinforcement":[e["skill_id"] for e in evidence if e["signal"]=="needs_review"],"mastery_inferred":False}


def tree(result=None, progress=None):
    progress = progress or {"history":[]}
    complete = bool(result and result["complete"])
    levels = result["initial_levels"] if complete else {"lectura":1,"matematicas":1}
    states = {}
    # Graph order is explicitly topological, independent of incoming catalog order.
    pending = list(NODES)
    while pending:
        for node in list(pending):
            if not all(dep in states for dep in node["requires"]): continue
            records = [e for e in progress.get("history",[]) if e.get("node_id")==node["id"]]
            # Existing free-practice counts alone are not proof of route mastery.
            first_by_exercise = {}
            for record in records:
                first_by_exercise.setdefault(record["exercise_id"], record)
            firsts=list(first_by_exercise.values())
            successes=sum(bool(r["correct"]) and r.get("hints_used",0)==0 for r in firsts)
            demonstrated=len(firsts)>=3 and successes >= (len(firsts) if node["checkpoint"] else __import__("math").ceil(len(firsts)*2/3))
            status = "not_evaluated" if not complete else "locked"
            placed = complete and node["tier"] < levels[node["area"]]
            unlocked = complete and all(states[d]["unlocks"] for d in node["requires"])
            if placed or unlocked: status = "available"
            if records and unlocked: status = "in_progress"
            signals = [e for e in (result or {}).get("skills",[]) if e["area"]==node["area"] and e["skill_id"] in node["skills"]]
            if unlocked and any(e["signal"]=="needs_review" for e in signals): status = "needs_review"
            demonstrated = demonstrated and (unlocked or placed)
            if demonstrated: status = "mastered"
            states[node["id"]] = {**node,"name":node["title"],"level":node["tier"],"conceptual_skills":node["skills"],"related_nodes":[n["id"] for n in NODES if node["id"] in n["requires"]],"status":status,"frontend_status":"mastered" if demonstrated else ("placed" if placed else ("available" if unlocked else "locked")),"placement":"inferred_by_prerequisites" if placed else "not_placed","unlocks":placed or demonstrated,"evidence":signals,"practice_evidence":records,"mastery":demonstrated}
            pending.remove(node)
    return [states[n["id"]] for n in NODES]


def recommend(result, progress, exercises):
    if not result or not result["complete"]:
        return {"action":"take_diagnostic","skill_id":None,"node_id":None,"reason":"Complete the 17-question diagnostic before route placement.","evidence":[]}
    nodes=tree(result,progress)
    candidates=[n for n in nodes if n["status"] in {"available","needs_review","in_progress"} and n["placement"]=="not_placed"]
    candidates.sort(key=lambda n:(n["status"]!="needs_review",n["level"],n["area"],n["id"]))
    for node in candidates:
        skill=next((e["skill_id"] for e in node["evidence"] if e["signal"]=="needs_review"),node["skills"][0])
        exercise=next((e for e in sorted(exercises,key=lambda e:e.id) if e.node_id==node["id"] and e.skill_id==skill),None)
        return {"action":"practice_exercise" if exercise else "review_skill","skill_id":skill,"node_id":node["id"],"exercise_id":exercise.id if exercise else None,"reason":"Available prerequisite path; prioritize diagnostic gaps. No mastery inferred from a single answer.","evidence":node["evidence"],"practice_attempts":progress.get("skills",{}).get(skill,{}).get("attempts",0),"content_available":exercise is not None}
    return {"action":"review_skill","skill_id":None,"node_id":None,"reason":"No validated route-practice mastery evidence available.","evidence":[]}


def route_progress(progress, exercises):
    by_id={e.id:e for e in exercises}
    return {**progress,"history":[{**r,"node_id":by_id[r["exercise_id"]].node_id} for r in progress.get("history",[]) if r["exercise_id"] in by_id]}
