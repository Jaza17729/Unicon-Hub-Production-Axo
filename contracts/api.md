# API local v0.1 - contrato implementado, pendiente de aprobacion del equipo

Fuente ejecutable: GET /openapi.json y Swagger /docs. JSON. Excepto health y documentacion, todas las operaciones requieren Authorization: Bearer <token>. Solo development/test; autenticacion mock o adaptador externo configurado (ver foundathyon.md). dev-student-a y dev-student-b tienen permiso practice; dev-no-access devuelve 403. El cliente nunca elige propietario ni rol. Datos y contenido son sinteticos; reiniciar pierde todo.

## Errores y validaciones comunes

Formato: {"error":{"code":"http_401","message":"..."}}. Validacion Pydantic: codigo validation_error, HTTP 422. Validacion educativa: http_422. HTTP 401 sin token valido (WWW-Authenticate: Bearer), 403 sin permiso, 404 ejercicio/sesion inexistente o ajena, 409 conflicto de ID o sesion completada, 400 pistas fuera de secuencia o contador incorrecto. Cuerpos no permiten campos extra. No se devuelve informacion de sesiones ajenas. CORS solo permite origenes configurados.

## GET /health

Publico; sin parametros/cuerpo. 200:
```json
{"status":"ok","mode":"development","persistence":"memory","authentication":"mock"}
```
No tiene efectos ni idempotency key. No certifica disponibilidad de servicios futuros.

## GET /api/v1/exercises

Autenticado con practice. Filtros opcionales skill_id/node_id (maximo 100 caracteres), subject (30), difficulty entero 1..3, limit entero 1..100 (20 por defecto). Filtros combinados con AND; sin coincidencias devuelve lista vacia. 200 o 401/403/422. Lectura sin efectos.
```json
{"exercises":[{"id":"demo-suma-001","subject":"matematicas","skill_id":"suma","node_id":"suma","difficulty":1,"prompt":"Cuanto es 3 + 4?","answer_type":"choice","options":["6","7","8"],"synthetic":true}]}
```
Sin answer, hints ni reglas de evaluacion. options conserva el orden que define el indice. Los textos del ejemplo son abreviados. Catalogo demo: demo-suma-001 (choice), demo-resta-001 (number), demo-lectura-datos-001 (text). Seleccion multiple disponible en evaluador y pruebas, sin nuevo contenido publico.

## POST /api/v1/practice-sessions

Nuevo contrato propuesto e implementado para pruebas; pendiente de aprobacion UI/contenido. Autenticado con practice.
```json
{"exercise_id":"demo-suma-001"}
```
201:
```json
{"session_id":"<uuid>","exercise_id":"demo-suma-001","hints":[],"attempts":[],"status":"active"}
```
exercise_id texto 1..100. Cada llamada crea una sesion independiente, NO es idempotente. UUID generado en servidor y asociado al propietario. No existe endpoint de consulta/cierre todavia. Acierto cambia estado a completed; fallo conserva active. Errores 401/403/404/422.

## POST /api/v1/exercises/{exercise_id}/hint

Autenticado con practice. exercise_id debe existir. Cuerpo:
```json
{"hint_index":0,"session_id":"<uuid>"}
```
200:
```json
{"hint":"Empieza con tres objetos.","has_more":true,"session_id":"<uuid>"}
```
hint_index entero estricto 0..19 y menor que numero de pistas. Solo siguiente indice o repeticion de uno servido. Repetir no duplica pistas. Sesion debe ser propia, activa y del mismo ejercicio. Errores 400/401/403/404/409/422. No envia respuesta final.

## POST /api/v1/attempts

Autenticado con practice. Cuerpo:
```json
{"attempt_id":"demo-1","exercise_id":"demo-suma-001","session_id":"<uuid>","answer":1,"hints_used":0,"duration_ms":1000}
```
attempt_id: 1..100 caracteres [A-Za-z0-9._:-]; exercise_id/session_id texto 1..100. hints_used entero estricto 0..20; duration_ms entero estricto 0..86400000. Tiempo es informativo, no criterio de dominio. answer: choice indice entero (no bool ni float) entre 0 y numero de opciones menos 1; number entero/float finito sin cadenas ni booleanos; text cadena 1..500 no vacia tras trim; multi_choice lista no vacia de hasta 100 indices enteros distintos y validos, orden indiferente al evaluar. Sin conversion entre formatos. El texto se evalua con trim y casefold; numero por igualdad exacta (sin tolerancia). Claves exclusivamente privadas.

200:
```json
{"correct":true,"feedback":"Bien hecho","xp_awarded":10,"progress":{"xp":10,"attempts":1,"correct":1,"skills":{"suma":{"attempts":1,"correct":1}},"history":[{"attempt_id":"demo-1","exercise_id":"demo-suma-001","session_id":"<uuid>","correct":true,"hints_used":0,"duration_ms":1000,"xp_awarded":10,"created_at":"<ISO UTC>"}]}}
```
Errores 400/401/403/404/409/422. hints_used debe coincidir con pistas realmente servidas. Todas las mutaciones son atomicas dentro del proceso. Solicitud duplicada con mismo usuario/attempt_id y cuerpo validado identico devuelve resultado original incluso con sesion ya completada. Contenido distinto devuelve 409. No se actualiza ni historial ni recompensa al repetir. attempt_id es independiente entre usuarios. 7 y 7.0 se consideran cuerpos diferentes para idempotencia aunque evaluen igual.

## GET /api/v1/me/progress

Autenticado con practice; sin parametros/cuerpo, solo progreso del propietario. 200 con estructura progress anterior. Inicial: {"xp":0,"attempts":0,"correct":0,"skills":{},"history":[]}. Errores 401/403. Lectura sin efectos; instantanea independiente. Historial registra todos los intentos validos, incluso fallidos, con fecha UTC. No declara dominio por un acierto.

## Compatibilidad y politica provisional

Se preservan cinco rutas originales. Se amplia answer a tipos estrictos y se agregan answer_type/options/synthetic, history y session_id. Se mantiene session_id opcional en pistas/intentos como puente: el servidor mantiene sesion implicita por usuario/ejercicio, reutilizada tras fallos y sustituida despues de un acierto. Para reiniciar pistas despues de fallar, crear sesion explicita; no mezclar ambos mecanismos. Concurrencia de sesiones explicitas es la integracion recomendada. No se migra localStorage ni se modifica frontend.

Recompensa principal una sola vez por usuario/ejercicio, al primer acierto: max(5,10-2*pistas). Intentos posteriores se registran sin XP aunque cambie attempt_id o sesion. RewardPolicy es sustituible; la unicidad la garantiza el repositorio. Politica provisional pendiente de gamificacion. No hay monedas ni equivalencia asegurada con recompensas del frontend.

## Futuro - no implementado

Integracion real Accounts pendiente; edicion de perfiles, microlecciones, comprobacion conceptual separada del dominio, aulas con pertenencia autorizada y asignaciones. Diagnostico y recomendaciones iniciales ya implementados abajo. Rutas definitivas deben acordarse antes de implementar. Persistencia real requiere contrato con responsable BD. TTS pertenece a frontend; sin servicio de audio obligatorio. IDs demo no constituyen banco aprobado.


## Fase 3: identidad

GET /api/v1/me implementado: Bearer requerido; 200 {"external_id":"<sub>","internal_id":"<id-interno>","role":"student","authenticated":true,"permissions":["practice"]}. Sin cuerpo ni parametros, sin efectos, 401 si token invalido. No exige permiso practice para consultar perfil; endpoints educativos si lo exigen (403 sin permiso). Swagger publica HTTPBearer. require_student y require_teacher son dependencias reutilizables, sin rutas de aulas nuevas. Rol del token no asigna rol Axo; asignacion server-side. En external se verifica firma y validate-access; sin fallback. Configuracion, limitaciones y flujos Accounts en foundathyon.md. Los endpoints futuros de perfiles se refieren a edicion/ampliacion: lectura minima /me ya existe. Sin cambios a XP, evaluacion o sesiones.


## Diagnostico y ruta - fase 4.1

Las siete rutas siguientes estan implementadas. Todas requieren Bearer valido y permiso practice (401/403); operan exclusivamente con internal_id autenticado. No aceptan owner/user_id del cliente. Lecturas no tienen efectos. Errores conservan {error:{code,message}}. Swagger/OpenAPI deriva parametros/cuerpos de learning_api.py y schemas.py. No hay nuevo endpoint GET de preguntas: se incluyen en las vistas de diagnostico.

| Metodo y ruta | Entrada | Salida y codigos especificos |
|---|---|---|
| GET /api/v1/skills | Sin cuerpo ni filtros | 200 {nodes:[nodo]}; 18 nodos, estado propio calculado. |
| GET /api/v1/skills/{node_id} | ID de nodo existente; no ID conceptual lector | 200 nodo; 404 desconocido. |
| GET /api/v1/diagnostics | Sin cuerpo ni filtros | 200 {diagnostics:[vista]}; solo propios, orden de creacion; sin paginacion. |
| POST /api/v1/diagnostics | {request_id:string} | 201 vista, tambien al repetir; mismo usuario/request_id reutiliza sesion. |
| POST /api/v1/diagnostics/{diagnostic_id}/answers | {question_id:string,answer:integer} | 200 vista actual; 404 diagnostico ajeno/inexistente o pregunta desconocida; 409 cambio de respuesta o fuera de orden; 422 indice/tipo invalido. |
| GET /api/v1/diagnostics/{diagnostic_id}/result | ID de diagnostico propio | 200 resultado aun incompleto, marcado complete:false; 404 ajeno/inexistente. |
| GET /api/v1/me/recommendations | Sin cuerpo ni filtros | 200 recomendacion determinista; usa ultimo diagnostico completo por orden de creacion. |

request_id: string estricto 1..100, patron [A-Za-z0-9._:-]+. question_id: string estricto 1..100. answer: entero estricto >=0 y menor que numero de opciones; no bool, float ni cadena. Cuerpos rechazan campos extra (422). Respuestas siguen orden fijo de las 17 preguntas, una por pregunta. Repeticion de respuesta identica no altera registros y devuelve la vista ACTUAL, no necesariamente la instantanea original; distinta da 409. Iniciar repetidamente tambien devuelve vista actual. Los IDs de diagnostico son UUID generados por servidor. request_id independiente entre usuarios. Sin XP por diagnostico.

Vista (ejemplo abreviado; questions contiene las 17 preguntas):
```json
{"id":"<uuid>","version":"prototype-17-v1-provisional","created_at":"<ISO UTC>","status":"in_progress","answered":0,"total":17,"questions":[{"id":"provisional-diagnostic-01","area":"lectura","skill":"datos","answer_type":"choice","title":"La milpa de Lupita","text":["<texto>"],"prompt":"<pregunta>","options":["<opcion 0>","<opcion 1>","<opcion 2>"]}],"answered_question_ids":[]}
```
No incluye answer ni pistas ni clave de evaluacion. Los IDs de pregunta son provisionales, asociados a posicion original; no IDs aprobados por contenido.

Resultado (ejemplo parcial):
```json
{"diagnostic_id":"<uuid>","version":"prototype-17-v1-provisional","complete":false,"answered":0,"total":17,"initial_levels":{"lectura":1,"matematicas":1},"skills":[{"area":"lectura","skill_id":"datos","status":"not_evaluated","correct":0,"total":0,"question_ids":[],"signal":"unknown"}],"strengths":[],"reinforcement":[],"mastery_inferred":false}
```
Cada resultado incluye todas las habilidades; initial_levels=1 es provisional hasta complete:true. Una habilidad con parte de sus preguntas respondidas permanece not_evaluated, conservando contadores parciales. strength es senal diagnostica, nunca dominio.

Nodo: id/title/name, area, tier/level, requires, skills/conceptual_skills, checkpoint, related_nodes (sucesores), status, frontend_status, placement, unlocks, evidence, practice_evidence, mastery. La ruta /skills devuelve nodos, no una lista plana de habilidades conceptuales. Ver criterios abajo.

Recomendacion (ejemplo previo al diagnostico):
```json
{"action":"take_diagnostic","skill_id":null,"node_id":null,"reason":"Complete the 17-question diagnostic before route placement.","evidence":[]}
```
Despues: action=practice_exercise o review_skill; incluye exercise_id (o null), evidence, practice_attempts y content_available. La respuesta alternativa sin candidato no incluye esos tres ultimos campos. review_skill no implica que exista una microleccion. No llama IA externa.

## Criterios educativos y compatibilidad provisionales

Original conservado: 8 preguntas lectoras seguidas de 9 matematicas, indice desde cero, igualdad con clave privada. Nivel inicial por area: primer nivel 1 o 2 donde alguna habilidad asociada a sus nodos no tiene todas sus respuestas diagnosticas correctas; si ninguno falla, nivel 3. No aplica ubicacion hasta completar las 17. Nodos inferiores al nivel quedan placed y pueden satisfacer prerrequisitos, sin mastery. Reglas del prototipo de practica: dos tercios de aciertos iniciales en nodos ordinarios; todos en checkpoints.

Adaptacion provisional del servidor: se consideran primeros intentos historicos de al menos TRES ejercicios distintos por nodo, sin pistas. Exige ceil(2*N/3) aciertos ordinarios o N en checkpoint; tambien diagnostico completo y acceso por prerrequisitos/ubicacion. No agrupa rondas como el prototipo, no permite que reintentos del mismo ejercicio sustituyan su primer intento y anade condicion sin pistas. Estas diferencias requieren aprobacion educativa. No es evaluacion psicometrica ni dominio definitivo de cada habilidad conceptual de un nodo. Catalogo demo actual insuficiente para completar la ruta.

status: not_evaluated sin diagnostico completo; locked si no accesible; available si ubicado/desbloqueado; in_progress con registros en nodo desbloqueado; needs_review si hay debilidad diagnostica en nodo desbloqueado (prevalece sobre in_progress); mastered solo con evidencia de practica anterior. mastery es booleano del nodo, no de cada habilidad conceptual. placement=inferred_by_prerequisites identifica ubicacion diagnostica, conserva trazabilidad aun si luego se demuestra dominio. evidence contiene senales directas de preguntas; placement no se presenta como evidencia directa.

frontend_status es adaptacion a vocabulario original: mastered si mastery; en otro caso placed si ubicado; available si desbloqueado; locked en otro caso (incluye not_evaluated). No representa needs_review/in_progress. unlocks significa que el nodo puede satisfacer prerrequisitos de sucesores por ubicacion O dominio, NO que este dominado ni simplemente disponible. Acceder a un nodo no basta para desbloquear el siguiente. Esta API informativa no agrega bloqueos a las practicas libres existentes.

Recomendacion: sin diagnostico completo solicita hacerlo; en otro caso excluye nodos colocados y dominados, prioriza needs_review, despues nivel/area/ID. Selecciona habilidad debil o primera habilidad del nodo; primer ejercicio compatible por ID, o review_skill si falta contenido. El historial afecta estados y dominio, pero practice_attempts se informa sin puntuacion adaptativa adicional. La regla no garantiza cubrir todas las debilidades en una sola recomendacion. Sin microlecciones implementadas.


## Microlecciones - fase 5.1

Implementado en app/lessons.py con modelos de respuesta Lesson/WorkedExample publicados en OpenAPI. Todas las rutas requieren Bearer y permiso practice: 401 sin autenticacion, 403 sin permiso. Catalogo compartido de contenido, sin datos de usuarios ni efectos sobre progreso/XP/diagnostico. Consultas repetibles sin clave de idempotencia.

### GET /api/v1/lessons

Filtros opcionales skill_id (string no vacio, maximo 100) y difficulty (entero 1..3). Combinacion AND; habilidad desconocida o sin coincidencias devuelve lista vacia. 200 {"lessons":[Lesson]}; 422 para filtro invalido. Sin cuerpo, paginacion o filtros por nodo en esta fase.

Ejemplo: GET /api/v1/lessons?skill_id=suma&difficulty=1. Respuesta contiene demo-lesson-suma-001.

### GET /api/v1/lessons/{lesson_id}

ID string 1..100. 200 Lesson; 404 desconocido; 422 longitud invalida. Sin cuerpo ni datos del alumno. Ejemplo abreviado de Lesson (la respuesta incluye los textos completos):
```json
{"id":"demo-lesson-suma-001","skill_id":"suma","node_id":"suma","title":"Juntar cantidades","objective":"Explicar como una suma reune dos cantidades.","difficulty":1,"explanation":"Sumar es reunir cantidades.","alternative_explanations":["Imagina dos montones de semillas."],"worked_examples":[{"title":"Dos y tres semillas","steps":["Reune dos semillas y tres semillas.","Cuenta cinco semillas."],"accessible_text":"Dos mas tres es igual a cinco."}],"accessible_text":"Sumar significa juntar.","exercise_ids":["demo-suma-001"],"synthetic":true}
```
Campos: id estable en este demo (pendiente de contenido), skill_id, node_id opcional/null, title, objective, difficulty 1..3, explanation, alternative_explanations (lista), worked_examples (lista de titulo/pasos/texto accesible), accessible_text y exercise_ids (lista). Contenido tipado, inmutable en memoria, sin campos de claves de evaluacion, tokens o identidades. Los ejemplos resueltos son contenido pedagogico publico, no respuestas del banco de ejercicios. Textos planos en espanol preparados para lectura; no hay reproduccion TTS ni promesa de equivalencia automatica entre todas las representaciones.

Demo: demo-lesson-suma-001 -> suma/suma, nivel 1; demo-lesson-fracciones-001 -> fracciones/fracciones, nivel 2; demo-lesson-inferencia-001 -> inferencia/lectura-1j, nivel 1. Son muestras sinteticas, no catalogo definitivo. Solo suma tiene ejercicio asociado disponible. exercise_ids vacio significa contenido pendiente; no inventar IDs ni asociar el ejercicio lector de datos a inferencia. Consultar una leccion no demuestra comprension o dominio. No hay preguntas conceptuales, TTS, aulas ni nuevas reglas adaptativas en esta fase.


## Comprension conceptual - fase 5.2

Tres preguntas sinteticas estables en el demo: demo-check-suma-001, demo-check-fracciones-001, demo-check-inferencia-001, asociadas a las tres microlecciones correspondientes. Contenido provisional pendiente de revision educativa. Todas las rutas requieren Bearer y permiso practice; 401 sin identidad valida, 403 sin permiso. Sin acceso a historiales ajenos ni parametro user_id. OpenAPI publica solo QuestionPublic, no QuestionPrivate.

### GET /api/v1/lessons/{lesson_id}/comprehension

lesson_id texto 1..100. 200 {"questions":[{"id":"demo-check-suma-001","lesson_id":"demo-lesson-suma-001","prompt":"<enunciado conceptual>","options":["<opcion 0>","<opcion 1>","<opcion 2>"],"synthetic":true}]}. No devuelve answer ni feedback de evaluacion anticipado. 404 microleccion inexistente; 422 longitud invalida. Microleccion sin preguntas devuelve lista vacia. Consulta sin efectos.

### POST /api/v1/comprehension-attempts

Cuerpo estricto (sin campos adicionales):
```json
{"attempt_id":"comprension-1","question_id":"demo-check-suma-001","answer":0}
```
attempt_id string 1..100 [A-Za-z0-9._:-]+, question_id string 1..100, answer entero estricto >=0 y menor que numero de opciones. Rechaza bool, floats, cadenas y listas. 200 (ejemplo de acierto):
```json
{"attempt_id":"comprension-1","question_id":"demo-check-suma-001","lesson_id":"demo-lesson-suma-001","correct":true,"feedback":"<retroalimentacion>","recommendation":{"lesson_id":"demo-lesson-suma-001","action":"practice_exercise","exercise_id":"demo-suma-001"},"mastery_awarded":false,"created_at":"<ISO UTC>"}
```
404 pregunta/leccion inexistente; 422 cuerpo/indice invalido; 409 mismo attempt_id propio con otro contenido valido. Clave idempotente (usuario,attempt_id), separada del espacio de IDs de ejercicios. Repeticion identica valida devuelve resultado original, incluida fecha, sin nuevo registro. Nuevos IDs representan nuevos intentos de aprendizaje. No otorga XP ni dominio. Catalogo actual inmutable; se valida pregunta/rango antes de consultar registro idempotente, por lo que contenido invalido puede responder 404/422 en vez de 409. No se soporta cambiar catalogo durante la vida del proceso.

Al acertar: practice_exercise si lesson.exercise_ids tiene contenido; exercise_id es el primero. En fracciones/inferencia aun no hay ejercicios asociados: await_exercise_content y exercise_id:null, sin inventar referencias. Al fallar: review_alternative_explanation con alternative_index/text si existe; si no, review_worked_example con example_index/example; finalmente review_explanation con text. Siempre usa contenido de la misma leccion. Un nuevo intento permite volver a responder. La recomendacion orienta al cliente, no agrega bloqueo de acceso al endpoint de ejercicios ni modifica el motor general de recomendaciones.

### GET /api/v1/me/comprehension-attempts

200 {"attempts":[<resultados propios>]}; inicialmente lista vacia. Sin parametros/cuerpo ni paginacion. Historial por orden de registro, solo del internal_id autenticado. No devuelve claves ni opciones correctas; la retroalimentacion tras evaluacion puede explicar el concepto. Lectura sin efectos. No hay ruta para consultar otro usuario.

Comprension de una explicacion es evidencia conceptual separada de dominio de habilidad/nodo. Consultas de microlecciones existentes no cambian. No se implementan TTS, aulas ni persistencia real. Modelos y repositorios en app/comprehension.py, sin dependencias nuevas.


## Motor adaptativo integrado - fase 6.1 (sustituye limites de fases 4 y 5)

GET /api/v1/me/recommendations mantiene autenticacion/propiedad y no agrega parametros. Ahora compone diagnostico, arbol/prerrequisitos, microlecciones, ultimas comprobaciones por pregunta, historial de ejercicios y pistas registradas. Implementacion app/adaptive.py, integrada mediante learning_router. No modifica XP o reglas de dominio.

Prioridades deterministas:
1. Sin diagnostico completo: take_diagnostic.
2. Calcular nodos accesibles mediante el arbol; nunca desbloquear un nodo por acertar comprension.
3. Reanudar la leccion de la ultima comprobacion propia si su nodo es accesible y no dominado; si no, buscar leccion compatible con el candidato del motor anterior. Si falta leccion, conservar respuesta anterior y su limitacion de contenido.
4. Ultima comprobacion incorrecta: devolver su recomendacion de refuerzo (alternativa/ejemplo/explicacion).
5. Practica posterior a la ultima comprobacion, con errores o pistas: recomendar revisar alternativa o ejemplo.
6. Sin acierto mas reciente en cada pregunta de esa leccion: view_lesson con sequence=[explanation,worked_example,comprehension] y question_ids. Es orden pedagogico recomendado, no telemetria ni prueba de que se leyo el contenido.
7. Comprension comprobada: practice_exercise con ejercicio asociado existente de la misma habilidad; preferir no intentado. Si todos fueron intentados, repetir sin recompensa principal nueva. Falta de contenido: await_exercise_content.

Respuesta integrada incluye lesson_id, skill_id, node_id, reason, evidence y mastery_awarded:false; campos action/exercise_id o indices de refuerzo segun accion. evidence identifica source diagnostic/comprehension/practice y registra intentos, acierto y pistas usadas, sin claves privadas. Las respuestas sin leccion conservan el contrato anterior. Un nuevo acierto conceptual posterior al refuerzo permite volver a practica. No hay incremento de dominio por leccion/comprension.

Se agregan ejercicios demo-fracciones-001 (fracciones/fracciones, dificultad 2) y demo-inferencia-001 (inferencia/lectura-1j, dificultad 1), ambos choice y synthetic:true. Las microlecciones respectivas ya enlazan esos IDs; queda sustituida la ausencia documentada en fases anteriores. Son contenido sintetico de demostracion, no banco definitivo. Comprobaciones correctas en las tres lecciones pueden recomendar un ejercicio disponible.

Limites: el motor no acredita lectura de explicacion/ejemplo, no bloquea practica libre, no persiste recomendaciones ni crea microlecciones adicionales. La ruta completa aun no dispone de tres ejercicios distintos por nodo para demostrar dominio: puede recomendar repetir o mostrar refuerzo por contenido faltante. Reanuda una leccion accesible aunque este ubicada por diagnostico, sin confundir ubicacion con dominio. No promete siguiente habilidad si faltan evidencias/prerrequisitos. Politica determinista provisional pendiente de contenido/gamificacion.


## Aulas virtuales - fase 7.1

Autenticacion Bearer requerida (401), roles educativos autorizados por servidor (403 si rol incompatible), sin equivalencia automatica con roles del proveedor. Profesor solo propietario; estudiante solo miembro. Aula ajena/inexistente devuelve 404 sin revelar propiedad. Entidades sinteticas del hackathon; solo memoria. No se publica progreso de alumnos en estas rutas.

| Metodo/ruta | Rol y entrada | Resultado |
|---|---|---|
| POST /api/v1/classrooms | teacher; {name,description?} | 201 aula; owner interno del token |
| GET /api/v1/classrooms | teacher/student; sin cuerpo | 200 {classrooms:[aula]}; propias/inscritas |
| GET /api/v1/classrooms/{id} | propietario o estudiante miembro | 200 aula; 404 sin acceso |
| PATCH /api/v1/classrooms/{id} | teacher propietario; name/description | 200 aula; 404 ajena |
| POST /api/v1/classrooms/{id}/invitations | teacher propietario; {expires_in_seconds?} | 201 {id,classroom_id,code,expires_at,revoked:false} |
| POST /api/v1/classrooms/join | student; {code} | 200 {classroom_id,student_id,joined_at} propio |
| GET /api/v1/classrooms/{id}/students | teacher propietario | 200 {students:[{classroom_id,student_id,joined_at}]} |
| DELETE /api/v1/classrooms/{id}/membership | student; sin cuerpo | 204; sale solo el propio usuario |
| DELETE /api/v1/classrooms/{id}/invitations/{invitation_id} | teacher propietario; sin cuerpo | 204; revocacion repetible; 404 invitacion ajena/inexistente |

Aula publica: {"id":"<uuid>","name":"Matematicas demo","description":"Grupo ficticio","created_at":"<ISO UTC>"}. No incluye owner_id, codigos, participantes, correos ni resultados. Estudiantes no pueden listar participantes (403), editar/generar codigos (403), ni acceder por conocer ID sin pertenencia (404). El profesor no puede incorporarse como alumno ni abandonar via membership (403).

Validaciones: name texto estricto tras trim 1..120, description texto hasta 1000 (vacio por defecto). PATCH requiere al menos un campo permitido no nulo. expires_in_seconds entero estricto 60..604800, por defecto 86400; rechaza booleanos/cadenas. code texto base64url 32..100 sin espacios; generador produce 43 caracteres de 256 bits aleatorios. Cuerpos rechazan owner_id, student_id, roles y otros campos extra (422). Codigo desconocido, expirado (ahora >= expires_at) o revocado devuelve el mismo 400 generico. Formato invalido devuelve 422. Invitacion puede usarse por multiples estudiantes hasta expirar/revocarse; no expulsa miembros existentes al revocarse.

Idempotencia: incorporacion valida repetida conserva una sola membresia y fecha original, aun concurrente. Si el codigo ya expiro/fue revocado no permite reintento de incorporacion (400), aunque exista membresia; la membresia no se elimina. Salida repetida/no miembro/ID desconocido devuelve 204 sin revelar existencia ni cambiar a otros miembros. Editar mismos datos es seguro. Crear aula/invitacion NO tiene clave de idempotencia: cada POST genera un recurso nuevo. Codigos se entregan solo al profesor creador una vez; nunca se incluyen en GET aulas o students. No hay listado de invitaciones o recuperacion de plaintext. No registrar cuerpos con codigos.

Modo mock agrega dev-teacher-a y dev-teacher-b, solo desarrollo/test. No aceptan roles enviados por cliente. Mapeo educativo del proveedor sigue pendiente de BD. Se amplia CORS a PATCH/DELETE ademas de GET/POST. No se implementan asignaciones, reportes o autorizacion delegada en esta fase.


## Analitica docente - fase 7.2

GET /api/v1/classrooms/{id}/statistics: 200 agregado de miembros actuales. GET /api/v1/classrooms/{id}/students/{student_id}/progress: 200 progreso del estudiante actualmente inscrito. Sin cuerpo/filtros ni efectos. Bearer y rol teacher obligatorios: 401 sin autenticacion, 403 estudiante (incluso inscrito), 404 profesor no propietario/aula inexistente o alumno no inscrito. El estudiante conserva /me/progress; no obtiene resultados ajenos mediante estas rutas. IDs internos del roster, nunca email o secretos. No se incorpora autorizacion delegada.

Agregado: classroom_id, enrolled_students, students_without_diagnostic, diagnostics_started/completed (SESIONES), students_with_completed_diagnostic (PERSONAS), skills, skills_needing_reinforcement, practice, comprehension, demonstrated_mastery, evolution, scope y snapshot_atomic:false. Aula vacia devuelve conteos cero, listas vacias y tasas null, nunca clasificacion deficiente.

Individual: student_id, diagnostics (started/completed/data_status/selected_id/result), skills (senal diagnostica y practica), needs_reinforcement, practice, xp, comprehension con lessons, nodes (estado/ubicacion/mastery) y evolution. No devuelve claves privadas, respuestas seleccionadas, tokens ni datos de otros estudiantes. Ausencia de diagnostico: data_status=no_data; iniciado incompleto: partial; al menos uno completo: completed. Si existe completo se selecciona ultimo COMPLETO por orden de creacion; si no, ultimo parcial. No se mezclan respuestas de multiples diagnosticos para inflar aciertos.

### Formulas y denominadores

- enrolled_students: miembros actuales, no historicos. Datos educativos abarcan su historial completo disponible, incluso previo a incorporacion (scope=current_members_lifetime_learning). No atribuir estos resultados a una asignacion o aula concreta. Al salir se excluye de ambas consultas. Este alcance provisional requiere coordinacion de privacidad antes de produccion.
- Habilidad evaluada: todas las preguntas diagnosticas de esa habilidad respondidas en la sesion seleccionada. not_evaluated incluye ausencia o cobertura parcial, sin senal negativa. Individual conserva contadores parciales; agregado excluye esos contadores del denominador diagnostico.
- diagnostic_accuracy por habilidad = suma de aciertos / suma de respuestas SOLO de alumnos con habilidad evaluada. evaluated_students y not_evaluated_students explicitan cobertura. needs_review_students cuenta alumnos evaluados con al menos un fallo; skills_needing_reinforcement solo esas habilidades. Estas senales son de refuerzo, no etiquetas de deficiencia ni diagnostico psicometrico. needs_reinforcement individual procede del diagnostico; errores de practica se muestran aparte, no se mezclan automaticamente con esa senal.
- practice.attempts cuenta intentos validos distintos; correct cuenta aciertos; accuracy=correct/attempts. Reintentos idempotentes no incrementan. Individual distinct_exercises cuenta IDs diferentes; agregado student_exercise_pairs suma esos distintos por alumno, no ejercicios globalmente unicos. Tasas agrupadas ponderadas por intentos, NO promedio de porcentajes de alumnos.
- hints_used: suma del MAXIMO contador de pistas por (sesion de practica, ejercicio), evitando contar la misma pista en varios intentos. Agregado suma por alumno. Solo cubre pistas reflejadas en intentos enviados; una pista solicitada sin intento aun no se incluye. Cero no implica que nunca se haya escuchado/leido ayuda fuera de este registro.
- Comprension inmediata: attempts/correct/accuracy cuentan intentos conceptuales. Individual questions_attempted cuenta preguntas distintas, latest_correct cuenta ultimas respuestas correctas por pregunta, latest_accuracy=latest_correct/questions_attempted. Agregado por leccion suma intentos/aciertos, con students_with_data; no representa porcentaje de alumnos que dominaron habilidad. No hay inferencia de dominio por comprension ni por XP.
- demonstrated_mastery.student_node_pairs suma nodos con mastery=true segun regla provisional de practica (primeros intentos de >=3 ejercicios distintos, sin pistas, dos tercios o todos en checkpoint, y prerrequisitos). Ubicacion diagnostica no se cuenta como dominio. No asigna dominio conceptual individual a partir de un nodo.
- Denominador cero: tasa JSON null, no 0. Conteos sin datos son 0. No penalizar alumnos sin observaciones.
- evolution: series por dia UTC de intentos/aciertos de ejercicios y comprension. Individual agrega intentos y precision acumulada de ejercicios; agregado suma conteos diarios, sin promediar porcentajes. Describe registros observados, NO mejora causal, nivel validado o tendencia estimada. No se inventan fechas de respuesta/finalizacion diagnostica, que no estan registradas.

Servicio app/analytics.py, lecturas sobre repositorios actuales. No es snapshot transaccional entre repositorios y membresias; concurrencia puede cambiar datos durante consulta. Sin paginacion, filtros de fechas, reportes, exportacion ni persistencia nueva.


## Asignaciones educativas - fase 7.3

POST /api/v1/classrooms/{id}/assignments: teacher propietario; cuerpo {"request_id":"assign-1","resource_type":"exercise","resource_id":"demo-suma-001","instructions":"Practica con calma.","due_at":null}. 201 asignacion; repetir mismo propietario/aula/request_id y cuerpo valido devuelve original sin duplicar, incluso tras vencer plazo; cuerpo distinto 409. Propiedad se verifica antes de consultar recursos (404 aula ajena/inexistente); recurso inexistente 404; validacion 422.

GET /api/v1/classrooms/{id}/assignments: teacher propietario, 200 {assignments:[asignacion]}. GET /api/v1/me/assignments: student, 200 {assignments:[asignacion con progress]}; solo aulas con pertenencia actual. GET /api/v1/classrooms/{id}/assignments/{assignment_id}/statistics: teacher propietario, 200 {assignment,enrolled_students,completed_students,completion_rate,students:[{student_id,...progress}]}; 404 si asignacion no pertenece a esa aula. Sin autenticacion 401, rol incompatible 403. No hay consulta de progreso ajeno para estudiantes. Lecturas sin efectos.

Asignacion publica: id UUID, classroom_id, teacher_id interno, resource_type, resource_id, instructions, created_at UTC, due_at opcional y status=active. Sin cambios de estado/edicion/cancelacion en esta fase. request_id string 1..100 [A-Za-z0-9._:-]+; resource_id string 1..100; instructions texto estricto hasta 2000. Campos extra prohibidos. due_at ISO con zona horaria, no numero/bool ni fecha sin zona; debe ser futuro al crear. Plazo orientativo: no bloquea entrega posterior. POST valida recurso antes de repositorio; entrada invalida puede devolver 404/422 antes de conflicto idempotente. Catalogos inmutables por proceso.

Recursos validos: diagnostic refiere VERSION del catalogo (prototype-17-v1-provisional), nunca ID de diagnostico privado de alumno; skill refiere ID conceptual existente (suma, fracciones, inferencia, etc.; nodos lectores no equivalen a habilidad); lesson/exercise/comprehension refieren IDs existentes en respectivos catalogos. No expone claves.

progress: status not_started/in_progress/completed, attempts, criterion, evidence (IDs y resultados sin claves), mastery_awarded:false, xp_awarded:0, overdue. Solo evidencias con fecha >= created_at de asignacion; usuarios actuales incluidos aunque entren despues. No exige evidencia exclusiva del aula: una practica compatible puede satisfacer varias asignaciones sin copiar intentos/recompensas.
- diagnostic: sesion de version asignada, INICIADA despues de asignacion y completada; intentos=sesiones. Sesion anterior completada despues no cuenta porque falta fecha de finalizacion original.
- exercise: al menos un acierto posterior del ejercicio; intentos=registros compatibles.
- skill: al menos un acierto posterior de ejercicio asociado a la habilidad; cumplimiento de actividad, NO dominio. Se conserva criterio mas exigente del arbol para dominio.
- comprehension: ultima respuesta posterior a la pregunta debe ser correcta.
- lesson: ultima respuesta posterior de CADA pregunta conceptual de la leccion debe ser correcta. Es cumplimiento por evidencia conceptual, no certificacion de lectura de explicacion/ejemplo. Sin preguntas compatibles: criterion=no_completion_evidence_available, no se completa automaticamente. Consultar GET leccion nunca cuenta como evidencia.

Errores posteriores pueden cambiar cumplimiento conceptual al recalcular; no es certificado inmutable. overdue es pendiente despues del plazo, no indica entrega puntual/tardia si ya completo. completion_rate=completados/miembros actuales; null con aula vacia. Alumnos sin datos no son deficientes. Al abandonar aula desaparecen asignaciones de /me y se excluyen de estadisticas, sin borrar aprendizaje.

Idempotencia de creacion bajo RLock; aislamiento por propietario/aula, pertenencia actual y alumno autenticado. No incrementa XP ni dominio y no escribe repositorios educativos. No hay filtros, paginacion, entregas manuales, nuevas recompensas ni snapshot global entre repositorios.


## Fase 8: catalogo validado y demostracion separada

Desarrollo normal carga 60 ejercicios originales desde backend/content (copias verificadas de database_files): 30 matematicas, 20 lectura, 10 ortografia. Se conservan IDs. Los fixtures demo-* anteriores siguen disponibles exclusivamente para pruebas/inyeccion (Settings.mode=test por defecto usa esos fixtures); no se mezclan con el catalogo normal. Los filtros subject aceptan aliases math/reading/spelling ademas de matematicas/lectura/ortografia; respuesta conserva areas espanolas y difficulty entero 1..3. Limit por defecto 20, maximo 100: usar limit=100 para obtener los 60.

multiple_choice se adapta a answer_type=choice: options conserva lista ordenada de textos para clientes actuales y choice_ids agrega lista paralela de IDs estables. POST /attempts admite indice ENTERO estricto o choice_id EXACTO existente. Bool/float fuera de formato no son indices. Mismo intento con indice vs choice_id se considera distinto payload (409), aunque evalue igual. No convertir silenciosamente cadenas numericas a numeros/indices.

numeric se adapta a number: enteros/float finitos, comparacion decimal con tolerancia absoluta privada; no cadenas, bool, NaN o infinitos. short_text se adapta a text: accepted, case_sensitive y strip_accents segun contrato; se normaliza whitespace; ortografia exige strip_accents=false. No se agregan habilidades ortograficas al diagnostico ni al arbol de dos areas. node_id=null para ortografia. IDs matematicos se asocian al nodo homonimo; mapa lector provisional en catalog.py, por habilidad (no por ID del ejercicio), pendiente de contenido.

Payload publico allowlist: id,subject,skill_id,node_id,difficulty,prompt,answer_type,options,choice_ids,synthetic,source,hint_count y passage si existe. Passage contiene texto necesario para leer, NO resalta evidencia. Nunca answer_key, answer, explanation, hints, evidence_paragraphs, tolerancia, accepted o reglas. La explicacion del banco permanece privada/no utilizada como feedback previo; pistas solo por endpoint secuencial registrado en sesion. Los ejemplos resueltos de microlecciones siguen siendo contenido publico independiente. synthetic=false distingue catalogo suministrado de fixtures sinteticos, NO acredita calibracion educativa.

Las tres microlecciones siguen sinteticas; en desarrollo enlazan ejercicios originales de suma/fracciones/inferencia compatibles por habilidad/nodo. Comprension/adaptacion usan esas asociaciones sin reescribir IDs. Tests originales mantienen sus fixtures y asociaciones demo. Catalogo invalido falla explicitamente al arrancar, no recurre a fixtures.

GET /ready publico: {status:ready,storage:memory,production_ready:false} tras inicializacion correcta. /health conservado. AXO_STORAGE_MODE=postgresql no arranca este runtime completo: faltan contratos de escritura aprobados, ver database-integration.md. No existe fallback silencioso a memory ni respuesta ready ficticia de PostgreSQL.

### Aula historica sintetica (opt-in)

AXO_DEMO_SEED=true, AXO_MODE=development/test, AXO_AUTH_MODE=mock y storage=memory permiten carga explicita al iniciar. Requiere catalogo original (en tests puede inyectarse), no fixtures de cinco ejercicios. Identidades locales exclusivas: dev-seed-teacher y dev-seed-student-01..45. No son identidades verificadas por Foundathyon. La funcion load_demo tambien admite repeticion explicita del mismo archivo; usa hash del payload y rechaza cambios/conflictos, no duplica ni revierte acciones posteriores del usuario.

Se importa aula cls-1b-demo-2026 y 45 membresias; no se importa el join_code corto del archivo. Invitaciones nuevas siguen aleatorias/revocables y capacidad se verifica atomicamente dentro de memoria (45 por defecto). Aula llena devuelve 409; join duplicado valido no consume otra plaza.

Estadisticas/ruta de progreso individual existentes conservan datos AUTENTICOS generados por backend en sus campos normales. Agregan historical_synthetic por separado cuando corresponde: resumen recalculado, conteos de calificaciones/intentos resumidos y limitaciones. Individual muestra snapshot declarado con provenance y mastery_verified:false. No se crean intentos, sesiones, recompensas, dominios, respuestas idempotentes ni diagnosticos autenticos a partir de historicos. Un alumno importado puede iniciar aprendizaje nuevo con XP 0 separado de su snapshot historico. La carga no llena asignaciones automaticamente. Control de acceso: solo profesor propietario, miembros actuales; alumnos no pueden consultar analitica ajena.

Recomputacion: 45 alumnos, 42 completos, 3 sin diagnostico, 84 calificaciones, 84 intentos resumidos, 62 aciertos resumidos; precision historica 62/84. Medias de porcentajes diagnosticos 67.6 lectura y 62.2 matematicas; distribucion por nivel y debilidades coinciden con respuestas originales disponibles. No hay discrepancias en esos campos calculables. Prioridad alta/media/en_ruta se cuenta como declarada; formula no verificada. Snapshot 7807 XP total no reconstruible desde resumentes y premios historicos incluyen 15, superiores al maximo actual 10. No mezclar ni sumar premios historicos a progreso real. Nodos dominados declarados no se acreditan por estos resumenes. Ausencia de observaciones mantiene null en tasas, no deficiencia.
