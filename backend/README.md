# Backend FastAPI

Desde la raiz: seguir README.md para crear backend/.venv, instalar requirements.txt y ejecutar Uvicorn.
Python 3.13. Requisitos de demo/pruebas fijados con requirements-tested.txt. PostgreSQL opcional en
requirements-postgresql.txt; no instalarlo para la demo en memoria.

## Arquitectura

- main.py: app factory, rutas, errores, CORS y estado de servicios.
- auth.py / foundathyon_auth.py: identidad verificada, permisos y adaptador RS256.
- config.py: variables de entorno, produccion deshabilitada y modo de almacenamiento.
- catalog.py / content_validation.py / education.py: catalogo validado, proyeccion publica y evaluacion.
- repositories.py: sesiones, pistas, intentos idempotentes, progreso y recompensa unica.
- diagnostics.py / skills.py / adaptive.py: diagnostico, grafo y recomendaciones explicables.
- lessons.py / comprehension.py: microlecciones y evidencia conceptual separada del dominio.
- classrooms.py / analytics.py / assignments.py: autorizacion docente y actividades.
- demo_data.py: historicos sinteticos separados de evidencia autentica.
- postgres.py: pool y lectores parciales; runtime PostgreSQL bloqueado por esquema incompleto.

## Variables y ejecucion

.env.example es documentacion: no se carga automaticamente. Desarrollo: AXO_MODE=development,
AXO_AUTH_MODE=mock, AXO_STORAGE_MODE=memory, AXO_DEMO_SEED=true y CORS explicito para
http://127.0.0.1:5173,http://localhost:5173. Sin demo, las aulas empiezan vacias.

Swagger http://127.0.0.1:8000/docs, /health y /ready publicos. Tokens ficticios de aula:
dev-seed-teacher y dev-seed-student-01..45. Roles/propietarios proceden del autenticador.
Sin secretos predeterminados ni datos reales de menores. No registrar codigos de invitacion o tokens.

## Pruebas

Desde raiz: backend/.venv/Scripts/python.exe -B -m pytest -p no:cacheprovider -c backend/pytest.ini -q -rs
En Linux/macOS cambiar Scripts/python.exe por bin/python. PostgreSQL solo contra TEST_DATABASE_URL
autorizada, distinta de DATABASE_URL y con AXO_ALLOW_TEST_DATABASE=true. No se ejecuta DDL.

## Contenido y limites

content/ contiene la unica copia de los cuatro JSON de equipo, con formato compacto y mismos datos.
app/diagnostic_catalog.json conserva las 17 preguntas originales y 18 nodos. Ortografia no se incorpora
al diagnostico. Nunca se publican claves, explicaciones de evaluacion o pistas completas en consultas.
El validador original en ../scripts/validate_exercises.py no es el evaluador seguro de la API.
SQL original en ../docs/docs_postgresql_schema_proposal.sql es solo referencia y no se ejecuta.

La memoria se pierde al reiniciar y usa un worker. Historicos no generan intentos, XP o dominio autenticos.
Accounts real, persistencia completa, migraciones y produccion requieren coordinacion con responsables.
Los contratos detallados estan en ../contracts/ y el estado historico en INTEGRATION_STATUS.md.

Docker: Dockerfile copia app/content y requisitos; no se verifico la imagen en esta entrega.
Ver ../docs/PACKAGING.md para resultados de la copia preparada para GitHub.
