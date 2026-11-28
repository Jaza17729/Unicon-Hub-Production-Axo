> Ubicacion en la entrega compacta: los cuatro JSON estan en backend/content/; el SQL
> original en docs/docs_postgresql_schema_proposal.sql y el validador en scripts/validate_exercises.py.
> Las referencias a database_files/ del informe describen la ubicacion original recibida.

# Integración de datos y PostgreSQL — revisión del esquema recibido

Fuentes leídas en `database_files/`: `docs_postgresql_schema_proposal.sql`,
`contracts_classroom_analytics.schema.json`, `data_demo_teacher_classroom_seed.json`,
`validate_exercises.py`, `exercises.json` y `exercise.schema.json`.
El SQL se declara propuesta de referencia; no consta aprobación de un esquema ampliado.
No se ejecuta ni modifica. Cambios físicos pertenecen al responsable de BD.

## Matriz de compatibilidad

| Entidad/operación existente | Soporte recibido | Compatibilidad y coordinación necesaria |
|---|---|---|
| IdentityMapper.resolve(issuer,audience,sub) | axo_users(user_id,role) | Parcial: user_id puede ser interno, pero faltan vínculo externo compuesto, verificación, permisos y control de asignación teacher. No usar email ni asumir user_id=sub. display_name obligatorio no viene del JWT. |
| Repository.exercises() | axo_exercises | Lectura/importación posibles con traducción de formatos. Falta node_id, versión y reglas de selección múltiple; passage/opciones son JSONB. |
| DiagnosticRepository.start/list/get/answer | axo_diagnostic_submissions | Incompatible con historial: UNIQUE(student_id) solo admite una entrega; exige resultados finales, no sesión parcial/request_id/version/preguntas estables. |
| Repository.create_session | Ninguna | Faltan propietario, ejercicio, estado, IDs y orden de intentos. |
| Repository.hint | Solo hints_used en intentos | No registra pistas entregadas por sesión ni secuencia, ni permite recuperar contador autoritativo. |
| Repository.attempt | axo_exercise_attempts | Parcial: PK global attempt_id contradice clave (student_id,attempt_id); faltan sesión, payload y respuesta original para replay. Resumen no basta para idempotencia. |
| Recompensa única | xp_awarded; axo_student_progress.xp | No hay unicidad usuario/ejercicio ni registro de concesión. Sumar XP por reintento sería inseguro. |
| Repository.progress | axo_student_progress + intentos | Parcial: XP e historial básicos; faltan sesiones, claves idempotentes, evidencias versionadas. level/coins no son calculados por backend actual. |
| LessonRepository | Ninguna | Catálogo puede seguir JSON versionado; acordar IDs/referencias y versiones. |
| QuestionRepository / CheckAttemptRepository | Ninguna | Faltan comprobaciones, respuestas privadas, intentos separados e idempotencia propia. |
| Grafo/dominio/adaptación | mastered_nodes/placed_nodes JSONB | Snapshot no prueba dominio. Faltan trazabilidad de ejercicios distintos, primeros intentos, pistas y versiones. Ubicación nunca equivale a dominio. |
| ClassroomRepository.create/update/list/get | axo_classrooms | Parcial: name/teacher_user_id mapeables; falta description; grade_band y join_code obligatorios no existen en cuerpo actual. |
| ClassroomRepository.students/join/leave | axo_classroom_members | PK compuesta compatible; roster_code nuevo obligatorio. student_capacity existe pero CHECK>0 no impide sobrecupo. Backend previo no imponía capacidad. |
| invite/revoke | join_code único en aula | Incompatible: solo código plano permanente; faltan múltiples invitaciones/hash/expiración/revocación. No sustituir seguridad actual por join_code. |
| AssignmentRepository | Ninguna | Faltan asignaciones, request_id único por profesor/aula, plazos y referencias versionadas. Cumplimiento puede seguir derivado si persiste evidencia completa. |
| Analítica docente | v_teacher_classroom_report, grades | Parcial: roster y promedios simples; sin comprensión, sesiones/pistas, evolución completa o asignaciones. Vista no autoriza acceso por sí misma. |

## Correspondencia de campos y contenido

- interno Identity.internal_id -> axo_users.user_id; Classroom.id/owner_id -> classroom_id/teacher_user_id;
  Membership.student_id/joined_at -> student_id/joined_at. No inventar roster_code ni grade_band definitivos.
- Exercise.id -> id, skill_id -> skill_id, prompt -> prompt, opciones -> options JSONB.
  `math` -> `matematicas`, `reading` -> `lectura`, `spelling` -> `ortografia`.
  Ortografía se consulta/practica separadamente: no agregar sus siete habilidades al diagnóstico de 17 preguntas.
- difficulty easy/medium/hard -> 1/2/3; multiple_choice/numeric/short_text -> choice/number/text.
  Los IDs originales del catálogo no cambian. Falta contrato ejercicio-nodo, especialmente lectura:
  habilidad conceptual `inferencia` no es ID de nodo `lectura-1j`.
- Opciones recibidas `{id,text}`; backend previo usaba texto ordenado e índice entero.
  Admitir índice estricto o choice_id existente mediante orden versionado; rechazar bool, floats e IDs desconocidos.
  Guardar representación original para idempotencia; no confundir equivalencia educativa con igualdad del request.
- Números: value/tolerance/unit son privados; tolerancia absoluta. No copiar float(answer): acepta cadenas/bools.
  Texto: accepted/case_sensitive/strip_accents, sin quitar tildes en ortografía.
- La serialización pública de validate_exercises.py elimina answer_key/explanation PERO conserva todas las pistas
  y evidence_paragraphs. No es segura para la API actual: usar allowlist, hint_count y pistas secuenciales.
- El JSON Schema de ejercicios necesita validación semántica adicional: relacionar type con answer_key,
  IDs únicos de opciones/ejercicios, referencias de párrafos y correspondencia skill/subject.
  El script permite omitir jsonschema si no está instalado; no declarar validación Draft completa por ello.

## Históricos y estadísticas recibidos

Catálogo: 60 IDs únicos (30 math, 20 reading, 10 spelling), 51 multiple_choice,
7 numeric y 2 short_text. Aula sintética: 45 estudiantes, 42 diagnósticos completos,
3 sin datos, 84 calificaciones y 84 intentos resumidos con referencias existentes.
La recomputación de niveles y weak_skills de los 42 diagnósticos coincide con el backend.
Los resúmenes no incluyen respuesta original, sesión ni payload: NO importar como intentos auténticos
o registros idempotentes. Hay premios de 15 XP, distintos de max(5,10-2*pistas) actual (máximo 10).
XP/monedas/nodos dominados declarados no se reconstruyen con solo los 84 resúmenes.
Mantener procedencia sintética separada y no convertir mastered_nodes en evidencia real.

Contrato docente recibido difiere del API: exige >=1 alumno y medias numéricas, mientras el API admite
aulas vacías y tasas null sin denominador; no representa cobertura parcial/not_evaluated.
priority_alert alta/media/en_ruta no es clasificación aprobada del backend.
Promedio simple de calificaciones en la vista SQL no equivale a aciertos/total ponderado por intentos.
Respetar denominadores, cobertura y separación de comprensión inmediata/dominio.
La vista requiere WHERE autorizado y validación de pertenencia; no exponerla directamente al cliente.
No confiar en roles o promedios suministrados por JSON al cargar datos reales.

## Unidades transaccionales requeridas (no implementables por completo con este SQL)

1. Intento: bloquear progreso/sesión del usuario, comprobar (usuario,attempt_id), validar pistas,
   evaluar, conceder una sola recompensa (usuario,ejercicio), actualizar contadores/historial,
   guardar payload y respuesta original, cerrar sesión, commit único. Cualquier fallo hace rollback.
2. Pista: bloquear sesión, verificar propietario/ejercicio/estado, entregar siguiente o repetir,
   registrar índice único atómicamente. No inferir contador de la petición.
3. Diagnóstico: inicio idempotente, inserción única por sesión/pregunta y evaluación/finalización
   consistente. Preservar parciales, versiones y todos los intentos históricos.
4. Aula: bloquear fila del aula, verificar invitación vigente/no revocada y miembro existente,
   contar capacidad dentro de la misma transacción e insertar. Revocar y join deben serializarse.
5. Comprensión: unicidad propia por usuario/attempt_id y snapshot original; jamás cambia XP/dominio.
6. Asignación: autorizar propietario y validar recurso, crear con clave única
   (profesor,aula,request_id); evidencia posterior derivada, sin recompensas adicionales.
7. Estadísticas: definir snapshot consistente de membresías y evidencia, excluir alumnos ajenos.
   Locks Python no garantizan ninguna de estas propiedades entre procesos.

## Pendientes prioritarios para BD

- Confirmar versión aprobada; acordar identidad compuesta, permisos y origen confiable de teacher.
- Resolver todas las filas incompatibles de la matriz: sesiones/pistas/recompensas/idempotencia,
  historial diagnóstico, comprensión, invitaciones y asignaciones, sin sobrecargar JSONB arbitrariamente.
- Acordar correspondencia de nodos/versiones de contenido, roster/grade_band/capacidad y retención.
- Proveer instancia TEST_DATABASE_URL aislada autorizada, credenciales por entorno seguro,
  conectividad/TLS/permisos y migraciones ejecutadas por su responsable. No compartir credenciales por chat.
- Solo después verificar adapters y pruebas multiproceso/reinicio/rollback. No habilitar producción
  ni fallback en memoria ante esquema incompleto. La propuesta no habilita sincronización localStorage.


## Implementacion realizada y verificacion pendiente (fase 8)

- Se integran catalogos/cargador offline y demo separada sin alterar los seis originales.
- Se preparan lectores PostgreSQL de catalogo, usuario interno y aulas/membresias, pool parametrizado,
  READ ONLY, transacciones, rollback y cierre. No se implementan escrituras incompletas o campos ficticios.
- No hay tabla aprobada capaz de guardar replay usuario-intento, sesiones/pistas/recompensa unica,
  historico diagnostico ni comprension/invitaciones/asignaciones. Un JSON generico en progreso NO soluciona
  las restricciones/atomicidad. Se requieren cambios coordinados antes de adaptar los Protocols completos.
- AXO_STORAGE_MODE=postgresql falla de forma explicita antes de servir endpoints; DATABASE_URL no
  implica disponibilidad. Usuarios reales/sinteticos no se mezclan ni se usa memoria de fallback.
- Dependencias pendientes: psycopg[binary] y psycopg-pool. No hay TEST_DATABASE_URL autorizada disponible.
  Se preparan pruebas reales opt-in de lectores/reconexion/rollback/consultas concurrentes; escritura,
  idempotencia persistente y XP multiproceso siguen bloqueados, no verificados ni declarados completos.
- Capacidad en memoria ahora se comprueba bajo el mismo lock que inserta membresia. Eso solo demuestra
  consistencia por proceso; no reemplaza bloqueo de fila y transaccion en PostgreSQL.
- Validacion de los seis originales: JSON leidos y comparacion de contratos; el validador recibido dio
  exit 0 para 60 ejercicios, pero sin jsonschema instalado fue comprobacion semantica parcial. El nuevo
  cargador aplica tambien los keywords usados por los contratos y pruebas negativas sin instalar paquetes.
