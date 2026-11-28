from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from .auth import Identity, MockAuthenticator, UnconfiguredAuthenticator, require_identity, authenticated_user
from .config import load_settings
from .education import public
from .repositories import MemoryRepository, NotFound, Conflict, InvalidHint
from .schemas import AttemptIn, HintIn, SessionIn

def create_app(settings=None, repository=None, authenticator=None, diagnostic_repository=None, lesson_repository=None, comprehension_questions=None, comprehension_attempts=None, classroom_repository=None, assignment_repository=None):
    settings = settings or load_settings()
    if settings.storage_mode == "postgresql":
        from .postgres import require_complete_runtime
        require_complete_runtime()
    if settings.mode == "production" and (settings.auth_mode == "mock" or isinstance(authenticator, MockAuthenticator)):
        raise ValueError("Mock authentication is forbidden in production")
    if settings.mode == "production" and (repository is None or isinstance(repository, MemoryRepository)):
        raise ValueError("Memory persistence is forbidden in production")
    if settings.auth_mode == "external":
        if isinstance(authenticator, (MockAuthenticator, UnconfiguredAuthenticator)):
            raise ValueError("External mode requires a verified external adapter")
        if authenticator is None:
            from .foundathyon_auth import FoundathyonAuthenticator
            authenticator = FoundathyonAuthenticator(settings)
    if settings.mode == "production":
        raise ValueError("Production adapters are not implemented; memory and demo identities are forbidden")
    app = FastAPI(title="Aprende con Axo API", version="0.1.0")
    if repository is None and settings.mode != "test":
        from .catalog import load_catalog
        repository = MemoryRepository(load_catalog())
    app.state.repository = repository or MemoryRepository()
    app.state.authenticator = authenticator or (MockAuthenticator() if settings.auth_mode == "mock" else UnconfiguredAuthenticator())
    if settings.cors_origins:
        app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(status_code=exc.status_code, content={"error": {"code": f"http_{exc.status_code}", "message": exc.detail}}, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": "Solicitud inválida"}})

    @app.get("/health")
    def health():
        return {"status": "ok", "mode": settings.mode, "persistence": "memory", "authentication": settings.auth_mode}

    @app.get("/ready")
    def ready():
        return {"status": "ready", "storage": settings.storage_mode, "production_ready": False}

    @app.get("/api/v1/me")
    def me(identity: Identity = Depends(authenticated_user)):
        return {"external_id": identity.external_id, "internal_id": identity.internal_id, "role": identity.role, "authenticated": identity.verified, "permissions": sorted(identity.permissions)}

    @app.get("/api/v1/exercises")
    def exercises(skill_id: str | None = Query(None, max_length=100), node_id: str | None = Query(None, max_length=100), subject: str | None = Query(None, max_length=30), difficulty: int | None = Query(None, ge=1, le=3), limit: int = Query(20, ge=1, le=100), identity: Identity = Depends(require_identity)):
        return {"exercises": [public(e) for e in app.state.repository.exercises() if (skill_id is None or e.skill_id == skill_id) and (node_id is None or e.node_id == node_id) and (subject is None or e.subject == {"math":"matematicas","reading":"lectura","spelling":"ortografia"}.get(subject, subject)) and (difficulty is None or e.difficulty == difficulty)][:limit]}

    @app.get("/api/v1/me/progress")
    def progress(identity: Identity = Depends(require_identity)):
        return app.state.repository.progress(identity.internal_id)

    @app.post("/api/v1/practice-sessions", status_code=201)
    def create_session(body: SessionIn, identity: Identity = Depends(require_identity)):
        try: return app.state.repository.create_session(identity.internal_id, body.exercise_id)
        except NotFound: raise HTTPException(404, "Ejercicio no encontrado")

    @app.post("/api/v1/exercises/{exercise_id}/hint")
    def hint(exercise_id: str, body: HintIn, identity: Identity = Depends(require_identity)):
        try: return app.state.repository.hint(identity.internal_id, exercise_id, body.hint_index, body.session_id)
        except NotFound: raise HTTPException(404, "Ejercicio no encontrado")
        except InvalidHint: raise HTTPException(400, "Pista no disponible o fuera de secuencia")
        except Conflict: raise HTTPException(409, "Sesion completada")

    @app.post("/api/v1/attempts")
    def attempt(body: AttemptIn, identity: Identity = Depends(require_identity)):
        try: return app.state.repository.attempt(identity.internal_id, body.model_dump())
        except NotFound: raise HTTPException(404, "Ejercicio no encontrado")
        except Conflict: raise HTTPException(409, "Conflicto de intento o sesion completada")
        except ValueError: raise HTTPException(422, "Respuesta incompatible con el ejercicio")
        except InvalidHint: raise HTTPException(400, "Las pistas declaradas no coinciden con las servidas")
    from .diagnostics import DiagnosticService, MemoryDiagnosticRepository
    from .learning_api import learning_router
    app.state.diagnostics = DiagnosticService(diagnostic_repository or MemoryDiagnosticRepository())
    from .lessons import MemoryLessonRepository, lesson_router
    if lesson_repository is None and settings.mode != "test":
        from .lessons import DEMO_LESSONS
        ids = {e.id for e in app.state.repository.exercises()}
        lesson_repository = MemoryLessonRepository(tuple(l.model_copy(update={"exercise_ids": tuple(e.id for e in sorted(app.state.repository.exercises(), key=lambda e:e.id) if e.skill_id == l.skill_id and e.node_id == l.node_id)}) for l in DEMO_LESSONS))
    app.state.lessons = lesson_repository or MemoryLessonRepository()
    app.include_router(lesson_router(app.state.lessons))
    from .comprehension import (ComprehensionService, MemoryQuestionRepository,
                                MemoryCheckAttemptRepository, comprehension_router)
    app.state.comprehension = ComprehensionService(
        app.state.lessons, comprehension_questions or MemoryQuestionRepository(),
        comprehension_attempts or MemoryCheckAttemptRepository())
    app.include_router(comprehension_router(app.state.comprehension))
    app.include_router(learning_router(app.state.diagnostics, app.state.repository, app.state.lessons, app.state.comprehension))
    from .classrooms import MemoryClassroomRepository, classroom_router, ClassroomError
    app.state.classrooms = classroom_repository or MemoryClassroomRepository()
    app.include_router(classroom_router(app.state.classrooms))
    @app.exception_handler(ClassroomError)
    async def classroom_error(request: Request, exc: ClassroomError):
        return await http_error(request, HTTPException(exc.status_code, exc.detail))
    from .analytics import ClassroomAnalytics, analytics_router
    app.state.analytics = ClassroomAnalytics(app.state.classrooms, app.state.diagnostics,
                                            app.state.repository, app.state.comprehension)
    app.include_router(analytics_router(app.state.analytics))
    from .assignments import MemoryAssignmentRepository, AssignmentService, assignment_router
    app.state.assignments = AssignmentService(assignment_repository or MemoryAssignmentRepository(),
        app.state.classrooms, app.state.diagnostics, app.state.lessons, app.state.repository, app.state.comprehension)
    app.include_router(assignment_router(app.state.assignments))
    if settings.demo_seed:
        from .demo_data import load_demo
        app.state.demo_report = load_demo(app, settings)
    return app

app = create_app()
