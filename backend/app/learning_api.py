from fastapi import APIRouter, Depends, HTTPException
from .auth import Identity, require_identity
from .schemas import DiagnosticStart, DiagnosticAnswer
from .repositories import NotFound, Conflict
from .skills import evaluate, tree, recommend, route_progress


def learning_router(service, practice_repository, lessons=None, comprehension=None):
    router=APIRouter(prefix="/api/v1",tags=["Learning"])
    def progress(user):
        return route_progress(practice_repository.progress(user),practice_repository.exercises())

    @router.get("/skills")
    def skills(identity:Identity=Depends(require_identity)):
        return {"nodes":tree(service.latest_result(identity.internal_id),progress(identity.internal_id))}

    @router.get("/skills/{node_id}")
    def skill(node_id:str,identity:Identity=Depends(require_identity)):
        node=next((n for n in tree(service.latest_result(identity.internal_id),progress(identity.internal_id)) if n["id"]==node_id),None)
        if node is None: raise HTTPException(404,"Node not found")
        return node

    @router.get("/diagnostics")
    def diagnostics(identity:Identity=Depends(require_identity)):
        return {"diagnostics":[service.view(s) for s in service.repository.list(identity.internal_id)]}

    @router.post("/diagnostics",status_code=201)
    def start(body:DiagnosticStart,identity:Identity=Depends(require_identity)):
        return service.view(service.repository.start(identity.internal_id,body.request_id))

    @router.post("/diagnostics/{diagnostic_id}/answers")
    def answer(diagnostic_id:str,body:DiagnosticAnswer,identity:Identity=Depends(require_identity)):
        try: return service.view(service.repository.answer(identity.internal_id,diagnostic_id,body.question_id,body.answer))
        except NotFound: raise HTTPException(404,"Diagnostic or question not found")
        except Conflict: raise HTTPException(409,"Answer conflicts or question out of order")
        except ValueError: raise HTTPException(422,"Invalid option index")

    @router.get("/diagnostics/{diagnostic_id}/result")
    def result(diagnostic_id:str,identity:Identity=Depends(require_identity)):
        try: session=service.repository.get(identity.internal_id,diagnostic_id)
        except NotFound: raise HTTPException(404,"Diagnostic not found")
        return {"diagnostic_id":diagnostic_id,"version":session["version"],**evaluate(session["answers"])}

    @router.get("/me/recommendations")
    def recommendations(identity:Identity=Depends(require_identity)):
        if lessons is not None and comprehension is not None:
            from .adaptive import recommend_learning
            return recommend_learning(service.latest_result(identity.internal_id), progress(identity.internal_id),
                practice_repository.exercises(), lessons, comprehension.questions,
                comprehension.attempts.list(identity.internal_id))
        return recommend(service.latest_result(identity.internal_id),progress(identity.internal_id),practice_repository.exercises())

    return router
