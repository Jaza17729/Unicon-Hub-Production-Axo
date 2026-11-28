# Entrega compacta para GitHub

La raíz publicable es `githubcomp/`, no la carpeta de trabajo completa.
No se eliminaron archivos fuente del proyecto original ni se modificaron proyectos vecinos.

## Conservado

- Código backend, 14 archivos de pruebas y configuraciones.
- Entradas frontend conectadas, cliente API, runtime React recibido, estilos y fuentes incrustadas.
- Los tres personajes, sus estados/poses SVG, selector, manifiesto y generador.
- Catálogos, contratos JSON, diagnóstico y aula sintética; contratos API/persistencia/Accounts/BD.
- Propuesta SQL y validador originales del equipo, solo como referencia.
- Lock npm de Vite 8.4.0 y constraints de 27 paquetes Python ya comprobados.
  PostgreSQL se declara por separado como instalación opcional, sin habilitar producción.

## Redundantes o generados que no se publican

- `node_modules`, `.venv`, `dist`, cachés, perfiles/logs de navegador y temporales de pruebas.
- `.idea`, configuración local, `.env`, claves privadas y credenciales.
- Plantilla Vite de la raíz (`src/`, `public/`, `index.html`, package y lock de la plantilla).
- Copias del HTML antiguo/offline y su panel con estadísticas generadas localmente.
- PNG de presentación derivados de los SVG y copias duplicadas de los cuatro JSON.

Los SVG se conservan porque la aplicación los necesita al ejecutar; su generador también se conserva.
Los cuatro JSON se compactaron sin cambios semánticos: ahorro **171 506 bytes** incluyendo
el JSON diagnóstico y el manifiesto. Se comprobó igualdad de los objetos antes y después.
Los seis archivos proporcionados originalmente por el equipo permanecen intactos fuera de esta copia.

Ubicaciones finales:

| Fuente recibida | Entrega |
|---|---|
| exercises.json, exercise.schema.json | backend/content/ |
| data_demo_teacher_classroom_seed.json, contracts_classroom_analytics.schema.json | backend/content/ |
| docs_postgresql_schema_proposal.sql | docs/ |
| validate_exercises.py | scripts/ |

El validador original se puede ejecutar pasando explícitamente los archivos:

```powershell
.\backend\.venv\Scripts\python.exe scripts/validate_exercises.py backend/content/exercises.json backend/content/exercise.schema.json
```

No es el evaluador de producción y puede omitir validación JSON Schema completa si falta `jsonschema`.
La API utiliza su propio cargador y evaluación estricta, con pruebas de privacidad.

## Verificación real de esta copia

- `npm run build` ejecutado desde `githubcomp/frontend`: **aprobado**.
- Activos de mascotas y alias HTML presentes en el build. Los avisos de Vite sobre el script
  clásico de mascotas se cubren con la copia explícita de esos activos en `writeBundle`.
- Backend: **198 pruebas aprobadas, 8 omitidas, 0 fallidas**, usando el entorno existente.
  Las omitidas requieren una instancia PostgreSQL autorizada o contratos de escritura pendientes.
- Una advertencia existente de Starlette/HTTPX.
- Se comprobaron previamente las pantallas conectadas en navegador: login alumno,
  login profesor y aula con 45 inscritos/42 diagnósticos históricos.
  No se declara una prueba visual exhaustiva de todos los flujos o teléfonos.
- No se instalaron dependencias durante la preparación. No se afirma haber probado
  una descarga limpia desde npm/PyPI; los locks/constraints permiten reproducir las versiones.

El primer intento de ejecutar ambas copias de los tests desde el directorio padre causó
colisión de nombres de módulos. Se corrigió ejecutando desde `githubcomp/`, como indica
el README; la copia no depende de rutas a los tests originales.

## Revisión de secretos

Se revisaron los archivos destinados a publicación y se buscaron claves privadas PEM,
tokens GitHub/AWS, claves secretas del proveedor, JWT literales y URLs PostgreSQL con contraseña.
**No se encontraron coincidencias de credenciales reales.** Solo se incluyen `.env.example`
con configuración pública o vacía y tokens ficticios explícitos de demostración.
Las claves de evaluación educativas en `backend/content` son datos privados del servidor,
no secretos de autenticación; no aparecen en los payloads públicos ni en el bundle frontend.
La búsqueda estática no sustituye la revisión de secretos de GitHub al publicar.

## Tamaño

La entrega contiene aproximadamente **104 archivos y 1,36 MiB** de contenido publicable
(antes de compresión). El tamaño excluye dependencias instaladas y builds generados.
El ?nico ZIP conserva los dos HTML originales, sin duplicar toda la entrega ni dependencias.
Se comprob? igualdad byte por byte con los originales. Subir el contenido de esta carpeta con Git,
respetando `.gitignore`; no arrastrar dependencias o artefactos de otras carpetas.
