# Aprende con Axo

Entrega mínima para GitHub: frontend React conectado a FastAPI, catálogo de 60 ejercicios,
diagnóstico, microlecciones, comprensión, pistas, progreso, aulas, estadísticas y asignaciones.
La demostración funciona con memoria y cuentas ficticias; no requiere PostgreSQL o Accounts.

## Requisitos

- Python **3.13** y Node.js **24**, con pip y npm.
- Instalar dependencias requiere acceso a sus registros. No se incluyen `node_modules` o `.venv`.
- `frontend/package-lock.json` fija dependencias frontend; `backend/requirements-tested.txt`
  contiene las versiones Python comprobadas. PostgreSQL es opcional y sigue bloqueado por el esquema pendiente.

## Backend — terminal 1, desde la raíz de esta carpeta

PowerShell:

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:AXO_MODE="development"
$env:AXO_AUTH_MODE="mock"
$env:AXO_STORAGE_MODE="memory"
$env:AXO_DEMO_SEED="true"
$env:AXO_CORS_ORIGINS="http://127.0.0.1:5173,http://localhost:5173"
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

En Linux/macOS: crear el mismo entorno y usar `backend/.venv/bin/python`;
definir variables con `export NOMBRE=valor` antes de ejecutar Uvicorn.

API: <http://127.0.0.1:8000/docs>. Salud: `/health`; disponibilidad local: `/ready`.
Los archivos `.env.example` documentan variables; el backend **no carga `.env` automáticamente**.

## Frontend — terminal 2

```powershell
cd frontend
npm ci
npm run dev
```

Abrir <http://127.0.0.1:5173/app.html>. La vista docente también se abre desde
<http://127.0.0.1:5173/teacher.html>. Las URLs antiguas se redirigen a las vistas conectadas.
La API predeterminada es `http://127.0.0.1:8000`; para cambiarla, copiar
`frontend/.env.example` a `frontend/.env.local`, ajustar `VITE_API_URL` y reiniciar Vite.
Nunca poner claves privadas en variables `VITE_*`.

En el formulario elegir **Demostración local**:

| Cuenta | Token ficticio del servidor | Contraseña |
|---|---|---|
| Estudiante demo, aula de 45 | `dev-seed-student-01` | No requiere |
| Profesor demo, aula de 45 | `dev-seed-teacher` | No requiere |
| Estudiante sin aula | `dev-student-a` | No requiere |
| Profesor para aula nueva | `dev-teacher-a` | No requiere |

Los tokens son identificadores públicos de prueba, no credenciales reales. Roles y permisos
proceden del backend. La sesión permanece en memoria de la pestaña; recargar requiere entrar otra vez.
`localStorage` se usa para preferencias de mascota, no como autoridad de progreso.

## Verificación

Desde la raíz:

```powershell
.\backend\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -c backend/pytest.ini -q -rs
cd frontend
npm run build
npm run preview
```

`dist/` se genera localmente y no se sube a GitHub. Las pruebas PostgreSQL reales necesitan
una instancia aislada autorizada; no se crean tablas ni se ejecuta el SQL de referencia.
El frontend no tenía suite unitaria independiente: se comprueba el build y las vistas en navegador.
Los resultados de esta entrega están en [docs/PACKAGING.md](docs/PACKAGING.md).

## Datos y límites

- Una única copia de los cuatro JSON de contenido/contratos está en `backend/content/`.
  El catálogo de diagnóstico está en `backend/app/diagnostic_catalog.json`.
- Aula de 45 alumnos ficticios: 42 diagnósticos históricos completos y 3 sin datos.
  Sus 84 calificaciones y 84 intentos resumidos se muestran como `historical_synthetic`;
  no generan respuestas inventadas, recompensas ni dominio nuevos.
- El aprendizaje nuevo se guarda en el backend y desaparece al reiniciar el proceso.
- Accounts real y persistencia PostgreSQL **no están verificados para producción**.
  El modo PostgreSQL falla explícitamente: no sustituye datos por memoria silenciosamente.
- La tienda, monedas/logros locales del prototipo y el botón diagnóstico «no sé» no tienen
  contrato completo en el servidor y no se presentan como sincronizados. No hay reproducción TTS añadida.
- Se conserva el diseño, estilos y mascotas recibidos. El React compilado se reutiliza como runtime;
  las entradas conectadas no incluyen el antiguo banco privado de respuestas ni estadísticas aleatorias.

## Estructura

```text
README.md
.gitignore
frontend/       entradas, vistas, cliente API, estilos, mascotas, generador y lock npm
backend/        API, repositorios, contenido, pruebas, requisitos y Dockerfile
contracts/      API, persistencia, Accounts y compatibilidad de BD
docs/           informe de empaquetado y propuesta SQL original (solo referencia)
scripts/        validador original del equipo (no es el evaluador público)
```

Más detalle: [backend/README.md](backend/README.md),
[frontend/README.md](frontend/README.md) y [contracts/database-integration.md](contracts/database-integration.md).
