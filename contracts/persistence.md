# Contrato de persistencia - sin esquema SQL

Repository en app/repositories.py define exercises(), progress(user_id), create_session(user_id, exercise_id), hint(user_id, exercise_id, index, session_id=None), attempt(user_id, payload). MemoryRepository implementa las operaciones con RLock reentrante. Lecturas devuelven copias/entidades inmutables. No SQL, tablas, migraciones ni instancias de BD.

## Entidades y operaciones

Identidad interna string proviene solo del autenticador. IDs de ejercicios/nodos/habilidades strings estables; no confundir nodo lector con habilidad. Exercise privado: id, subject, skill_id, node_id, difficulty, prompt, answer, hints, answer_type, options. Catalogo demo inmutable por proceso; versionado de contenido pendiente de coordinar. Public serializer excluye answer y hints.

exercises devuelve tupla de ejercicios; filtros actuales en API. progress devuelve copia de xp, attempts, correct, skills (contadores por habilidad), history. Inicializacion logica a cero sin insertar. No calcula dominio.

create_session verifica ejercicio y genera UUID unico. Guarda owner, exercise_id, hints (indices distintos en orden), attempts (IDs), status active/completed. Devuelve copia sin owner. No hereda pistas. Cada llamada crea otra sesion. No hay expiracion o cierre manual implementado.

hint verifica propietario y ejercicio antes de revelar nada, exige active, permite repetir indice entregado o pedir siguiente. Una pista repetida no cambia contador. Nunca confiar solo en hints_used del cliente. Sesion ajena/no existente produce NotFound; estado completado Conflict; indice invalido InvalidHint.

attempt valida tipo/respuesta antes de registrar aprendizaje. Clave unica (user_id, attempt_id). Guarda cuerpo validado completo y respuesta original independiente. Misma clave/cuerpo devuelve instantanea original, diferente cuerpo Conflict (incluye diferencias int/float de answer). Debe comprobar duplicado antes del estado actual de la sesion o contador de pistas. Una solicitud invalida no cuenta como intento de aprendizaje.

## Atomicidad y concurrencia

Evaluacion, historial, contadores, cierre de sesion, marca de recompensa y registro idempotente son una unidad atomica. No puede existir recompensa sin resultado idempotente ni actualizacion parcial del progreso. Unicidad de recompensa principal: (user_id, exercise_id), independiente de attempt_id y session_id. Primer acierto consume recompensa; RewardPolicy calcula max(5,10-2*pistas). Reintentos educativos validos cuentan aun cuando otorgan cero XP. Fechas ISO UTC; duration_ms entero informativo. Historial conserva cada intento valido sin limitarlo en esta demo.

Un RLock global serializa operaciones en un solo proceso. No protege entre workers/procesos, no persiste reinicios, no ofrece recuperacion ni limita crecimiento de memoria. Ejecutar un solo worker. Adaptador futuro debe garantizar las mismas propiedades con transacciones/restricciones acordadas por responsable BD, sin imponer aqui su esquema.

## Compatibilidad y errores

Sin session_id se resuelve sesion implicita por (usuario, ejercicio); tras acierto siguiente operacion abre otra, tras fallo sigue misma. Idempotencia conserva session_id omitido en cuerpo original, sin reescribirlo. Sesiones explicitas recomendadas. NotFound ->404, Conflict ->409, InvalidHint ->400, ValueError de respuesta ->422.

## Coordinacion pendiente

Equipo BD: tipos y limites, versionado del catalogo, transacciones, retencion, unicidad de intento/recompensa, sesiones y vinculo de identidad externa/interna. Equipo contenido: opciones ordenadas, tipos, claves privadas, tolerancia numerica y normalizacion textual. Gamificacion: aprobar politica provisional. Frontend: IDs de sesion, errores, local/remoto, importacion consensuada de progreso. No confiar en progreso local como autoridad para XP remoto. Produccion esta bloqueada hasta disponer de adaptadores verificados; no basta cambiar una variable.


## Identidad - fase 3

IdentityMapper.resolve(issuer: str, audience: str, subject: str) -> Identity | None. Solo se llama tras verificacion de token. Correspondencia unica por (issuer,audience,subject); internal_id estable y no reutilizable, sin depender de email. No vincular cuentas por correo sin autorizacion. Devuelve rol Axo student/teacher y permisos del servidor, verified y external_id; None deniega. LocalStudentMapper es sintetico, determinista y solo student, permitido exclusivamente para desarrollo/test. El rol nativo del proveedor no se mapea automaticamente. El adaptador BD futuro debe impedir autoasignacion de teacher, soportar revocacion/cambios de permisos y mantener lectura consistente con la autorizacion. Se requiere asignacion administrativa auditada, con proceso por acordar, sin crear aqui tablas o migraciones. Usuarios sin permiso practice pueden consultar /me pero no progreso/ejercicios. Produccion permanece bloqueada.


## Diagnosticos, habilidades y recomendaciones - fase 4.1

DiagnosticRepository (app/diagnostics.py):
- start(user_id, request_id)->sesion: crear/reutilizar atomicamente por clave unica (user_id,request_id); UUID servidor, owner, version, created_at UTC, answers diccionario question_id->indice entero. Repeticion devuelve sesion actual, no instantanea original.
- list(user_id)->sesiones propias por orden de creacion; copias independientes; excluye propietario en resultado de servicio.
- get(user_id,diagnostic_id)->sesion propia o NotFound; mismo error para ajena/inexistente.
- answer(user_id,diagnostic_id,question_id,answer)->sesion actual: verificar propietario, pregunta del catalogo, rango y orden; guardar una sola respuesta por (diagnostic_id,question_id). Identica no duplica; distinta/fuera de orden Conflict; tipo/rango ValueError; desconocida NotFound.

MemoryDiagnosticRepository usa RLock para inicio y respuestas concurrentes. No hay persistencia ni coordinacion entre workers. Ninguna operacion modifica XP. El adaptador futuro debe preservar unicidad, atomicidad, orden estable, aislamiento y version de catalogo. No crear SQL aqui.

Catalogo privado diagnostic_catalog.json: version prototype-17-v1-provisional, 17 preguntas con claves privadas y 18 nodos con IDs originales. IDs provisional-diagnostic-01..17 pendientes de contenido. El catalogo actual es estatico y solo soporta esa version; evaluate usa catalogo cargado, no versiones historicas arbitrarias. Antes de cambiar contenido se necesita estrategia de versionado/reproduccion de resultados con BD. No sobrescribir historicos bajo la misma version.

No hay un repositorio mutable adicional para habilidades/recomendaciones: skills.tree(result,progress) y skills.recommend(result,progress,exercises) son calculos deterministas sobre catalogo y lecturas aisladas. Se requieren catalogo de nodos/habilidades con referencias validas y sin ciclos, historial ordenado de intentos, ejercicio->nodo estable y acceso a diagnosticos propios. route_progress enriquece copia del historial con node_id desde catalogo; omite ejercicios desconocidos. El adaptador definitivo debera preservar version y correspondencia historica, sin depender del catalogo actual para reinterpretar intentos viejos.

DiagnosticService.latest_result toma el ultimo diagnostico COMPLETO por orden de creacion (no por fecha de finalizacion); un nuevo diagnostico incompleto no sustituye ese resultado. Resultados se calculan al leer, no se almacenan como dominio. Las siete rutas nuevas no insertan evidencia de dominio ni recomendaciones en BD. Si posteriormente se persisten recomendaciones, guardar version de reglas y evidencias de origen, previa coordinacion.

La ubicacion inferida solo satisface prerrequisitos; mastery requiere evidencias de practica distintas segun criterios provisionales en api.md. No guardar unlocks, available o placed como sinonomos de dominio. El mapeo frontend_status es presentacion derivada, no autoridad de persistencia. Requisitos para BD: unicidad de inicio/respuesta, identidad autentica, orden de sesiones/intentos, snapshots consistentes y versionado educativo. Retencion, paginacion y transacciones entre repositorios siguen pendientes de acuerdo; el demo no garantiza snapshot global de lecturas concurrentes entre repositorios.


## Microlecciones - fase 5.1

LessonRepository en app/lessons.py, independiente del repositorio de intentos y del diagnostico:
- list(skill_id: str | None, difficulty: int | None) -> tuple[Lesson,...]: filtros AND opcionales, orden de insercion estable; sin coincidencias tupla vacia.
- get(lesson_id: str) -> Lesson | None: lectura por ID unico, sin efectos; None se traduce a 404.

MemoryLessonRepository recibe modelos Lesson validados, rechaza IDs duplicados y mantiene catalogo de solo lectura. Modelos congelados y colecciones tuple evitan modificaciones compartidas; API serializa listas JSON. No hay escrituras, sesiones o estado por usuario; autenticacion/permiso practice se aplica antes de lectura. Se inyecta con create_app(..., lesson_repository=...). Sin nuevas dependencias.

Lesson contiene id string estable, skill_id, node_id opcional, titulo, objetivo, dificultad entero 1..3, explicacion, alternativas, ejemplos con pasos/texto accesible, texto accesible general, IDs de ejercicios y marca synthetic. No incorpora claves privadas de evaluacion ni datos personales. Los IDs de habilidades/nodos actuales se conservan; el catalogo demo prueba esas referencias contra el existente. Las referencias definitivas, versionado y aprobacion corresponden a contenido/BD. No se implementan claves foraneas o esquema SQL. Listas de ejercicios vacias explicitan ausencia de contenido compatible.

Adaptador futuro debe garantizar unicidad de ID, orden estable, validacion de contenido y referencias autorizadas. Versionado/idioma/paginacion son decisiones pendientes, no capacidades actuales. No almacenar lecturas de lecciones como evidencia de comprension o dominio. El texto accesible es contenido, no un servicio de audio. Memoria temporal exclusivamente local; no habilita produccion.


## Comprension - fase 5.2

QuestionRepository.list(lesson_id)->tuple[QuestionPrivate,...] y get(question_id)->QuestionPrivate|None. Catalogo inmutable en MemoryQuestionRepository; unicidad de question_id; cada pregunta referencia lesson_id estable. Modelo privado contiene enunciado, opciones, indice answer validado y retroalimentacion correcta/incorrecta. QuestionPublic se proyecta por lista explicita de campos: id, lesson_id, prompt, options, synthetic; nunca serializar el modelo privado directamente. Catalogo sintetico, requiere aprobacion de contenido.

CheckAttemptRepository.record(user_id,payload,result)->resultado original y list(user_id)->resultados propios. Unicidad (user_id,attempt_id) independiente de intentos de ejercicios. payload guarda pregunta/opcion enviada; result guarda evaluacion, feedback, recomendacion, mastery_awarded:false y fecha UTC. Comparacion estricta del cuerpo validado: mismo contenido devuelve instantanea original, otro contenido Conflict. MemoryCheckAttemptRepository usa RLock y copias profundas; intentos concurrentes identicos insertan una sola vez. Nuevos IDs permiten reintentar sin XP ni cambios al progreso. No existe transaccion compartida con ejercicios porque comprension no escribe ese repositorio.

ComprehensionService valida pregunta, microleccion y rango, evalua con clave privada y construye recomendacion; despues registra atomicamente. Repositorio sustituible por create_app(comprehension_questions=..., comprehension_attempts=...). Solo recibe identidad interna del autenticador. Historial sin paginacion/retencion en este demo. Memoria no persiste ni coordina multiples procesos; produccion continua bloqueada.

Responsable BD/contenido: acordar versionado de preguntas y microlecciones, relacion pregunta-leccion, referencias a ejercicios disponibles, preservacion de respuesta original, unicidad de intentos y acceso por propietario. No interpretar un acierto como dominio. Un futuro cambio de catalogo requiere reglas de versionado para no invalidar reintentos idempotentes; ahora el catalogo es fijo por proceso. No se crean tablas ni migraciones.


## Composicion adaptativa - fase 6.1

Sin nuevas operaciones de escritura: recommend_learning recibe resultado diagnostico propio, historial de practica enriquecido con nodo, catalogo de ejercicios, LessonRepository, QuestionRepository e historial propio CheckAttemptRepository.list(user_id). Usa orden de insercion del historial y fechas UTC del servidor para distinguir practica posterior de nueva comprobacion. Repositorios futuros deben preservar orden y fechas, propiedad y relaciones leccion-pregunta-ejercicio. Lecturas no forman snapshot atomico global; recomendacion informativa, sin efecto en recompensas. No confundir mastery_awarded:false en recomendacion/comprension con ausencia de evidencia de practica en el arbol.

Catalogo incorpora dos ejercicios sinteticos choice de fracciones/inferencia y asociaciones a sus lecciones. IDs estables de demo, claves privadas, referencias existentes. No hay tablas, migraciones ni dependencias nuevas. Evidencias de pistas proceden de intentos de ejercicio ya evaluados y registrados; solicitar una pista sin enviar intento aun no cambia esta recomendacion. La consulta no modifica estado.


## Aulas - fase 7.1

Entidades inmutables Classroom(id,owner_id,name,description,created_at), ClassroomMembership(classroom_id,student_id,joined_at), ClassroomInvitation(id,classroom_id,code_hash,expires_at,revoked). IDs UUID servidor, identidad interna autorizada y fechas UTC. Codigo plano solo resultado de creacion; persistir SHA-256 del codigo criptografico aleatorio (256 bits), nunca codigo plano. Sin SQL/migraciones.

ClassroomRepository desacoplado, inyectable por create_app(classroom_repository=...): create(owner_id,name,description); list(identity); get(identity,classroom_id); update(owner_id,classroom_id,changes); invite(owner_id,classroom_id,ttl)->(invitation,plaintext); revoke(owner_id,classroom_id,invitation_id); join(student_id,code); students(owner_id,classroom_id); leave(student_id,classroom_id). Clase de error de dominio ClassroomError se traduce al formato HTTP en app factory. Permisos de rol en dependencias API; propiedad/pertenencia tambien verificadas en repositorio. No aceptar identidad del cuerpo HTTP.

MemoryClassroomRepository protege todas las operaciones con RLock y reloj UTC inyectable. Unicidad (classroom_id,student_id), codigo_hash e invitacion.id. Validacion de vigencia, revocacion y alta de membresia atomicas; carreras join/revoke se serializan. No hay dos altas por concurrencia. Clases congeladas/tuplas impiden mutacion de lecturas. Un profesor solo recibe sus aulas y roster propio; estudiante solo sus aulas y membresia propia. Public serializer excluye owner/codigo/roster de vistas compartidas.

Invitaciones multiuso con TTL limitado, revocacion permanente por propietario y expiracion en limite exacto. Revocar no borra membresias. Leave es idempotente incluso si aula no existe, solo elimina propia membresia. Profesor no se registra como alumno a traves API. Creacion de aula/invitacion no idempotente. No se publican listados de invitaciones, ni datos de progreso. Usuarios son sinteticos; no menores reales.

Adaptador futuro debe garantizar aislamiento, unicidad y atomicidad equivalentes por transaccion, indices de busqueda de hash, reloj fiable y trazabilidad administrativa. Paginar roster/listas y acordar retencion/limites y proteccion de abuso antes de produccion. No hay rate limiting en demo. Bloqueo solo por proceso, datos/codigos se pierden al reiniciar; no habilitar produccion. Diseno definitivo es del responsable BD.


## Analitica - fase 7.2

ClassroomAnalytics compone lecturas existentes: ClassroomRepository.students(owner_id,classroom_id) autoriza propietario y devuelve membresias actuales; DiagnosticRepository.list(student_id); Repository.progress(student_id)/exercises(); CheckAttemptRepository.list(student_id). Reutiliza evaluate, route_progress y tree. No hay nuevas escrituras, tablas o repositorio global de alumnos.

student(owner_id,classroom_id,student_id) verifica pertenencia antes de leer historial educativo; statistics(owner_id,classroom_id) solo recorre inscritos autorizados. Roles en dependencia require_teacher. La pertenencia no autoriza alumnos a ver otros alumnos. Salida de aula excluye historiales en proximas consultas; no borra aprendizaje propio. Repositorios devuelven copias y mantienen orden para seleccion de ultimo diagnostico/ultima respuesta.

Adaptador definitivo: consultas por conjunto de alumnos autorizados, agrupacion eficiente, orden y versiones historicas estables, fechas UTC, contadores de pistas por sesion y garantia de aislamiento. Agregados actuales son lifetime de miembros actuales, no datos exclusivos del aula. Acordar alcance y consentimiento con equipo antes de produccion. Se requiere snapshot consistente/gestion de cambios de membresia durante lectura en adaptador futuro; memoria actual no garantiza transaccion multirrepositorio. Formula, cobertura y denominadores en api.md. Nunca persistir falta de datos/ubicacion/comprension como dominio o deficiencia. No se modifica politica XP ni evidencia educativa original.


## Asignaciones - fase 7.3

Assignment inmutable: id,classroom_id,teacher_id,resource_type,resource_id,instructions,created_at,due_at,status(active). AssignmentRepository.create(teacher_id,classroom_id,AssignmentInput)->Assignment; list(classroom_id)->tuple; get(classroom_id,assignment_id)->Assignment|None. Memoria inyectable via create_app(assignment_repository=...), bloqueo RLock, reloj UTC inyectable. Clave unica de creacion (teacher_id,classroom_id,request_id), guardar payload normalizado y ID original; igual retorna original, diferente Conflict. Plazo valida al crear nuevo, no al reproducir idempotente. Lecturas congeladas. Servicio verifica propiedad antes de repositorio y recurso contra catalogos.

AssignmentService usa ClassroomRepository.students para autorizar profesor/roster y list(identity) para aulas del alumno. Reutiliza DiagnosticRepository.list, LessonRepository.get, Repository.exercises/progress y QuestionRepository.get/list y CheckAttemptRepository.list. Progreso se deriva al consultar; NO se guarda entrega ficticia ni se modifica aprendizaje/XP. Evidencias posteriores a created_at, versiones de diagnostico explicitas. Formula/criterios en api.md, incluida ausencia de telemetria de lectura/fecha de finalizacion diagnostica. No SQL, tablas o migraciones.

Adaptador futuro debe preservar unicidad, payload idempotente, relaciones aula-profesor y tipo/recurso versionado, orden/fechas UTC de evidencias y autorizacion de pertenencia. Acordar alumnos actuales vs roster al publicar, retencion, privacidad, entregas tardias, versionado y snapshot transaccional; demo usa miembros actuales y no garantiza snapshot global. Completion de actividad no es mastery; misma evidencia puede satisfacer multiples actividades sin recompensarse de nuevo. Codigo/claves privadas de recursos nunca entran en respuesta. Sin estados de cancelacion o endpoints de edicion en esta fase. Produccion sigue bloqueada por adaptadores pendientes.


## Fase 8: catalogos, demo y limites PostgreSQL

catalog.load_catalog(path,schema_path)->tuple[Exercise] independiente de persistencia. Valida JSON sin claves duplicadas/valores no finitos, keywords de contratos con content_validation.validate y reglas semanticas (tipo/clave, habilidad/materia, opciones y referencias). Validador offline deliberadamente limitado a keywords presentes, no reemplazo universal Draft202012; falla ante keywords no soportadas al recorrer esquema. No depende de jsonschema no instalado. Copias versionadas backend/content empaquetadas por Docker; originales en database_files intactos, test verifica igualdad de hashes.

Exercise extiende campos privados con choice_ids, tolerance, accepted, case_sensitive, strip_accents y passage_json inmutable. No se pierde respuesta enviada al registrar idempotencia. Lectura conserva index/text options y agrega IDs paralelos. Recompensa y sesiones mantienen invariantes previos. catalogos pueden permanecer JSON; falta versionado completo de cambios futuros para replays/historicos. No importar un banco distinto sobre sesiones activas.

DemoHistory separado de Repository y DiagnosticRepository autenticos. load_demo valida todo antes de insertar, importa aula/membresias bajo lock del adaptador y mantiene hash para repeticion. Sin endpoint publico de importacion. No habilitado en produccion ni auth externa. Historicos no contienen respuestas/payload/sesiones: nunca se guardan en MemoryRepository.attempts/sessions/rewarded. Sin snapshot atomicamente compartido entre todo el backend; importacion local durante bootstrap sin trafico concurrente. No hay importacion persistente de seed.

PostgresPool prepara pool bounded, timeout de adquisicion 5s, connect_timeout 5s, statement_timeout 5s y lock_timeout 2s, contexto transaction con rollback y cierre explicito/context manager. Lecturas usan transaccion READ ONLY. DSN y errores driver no se devuelven al cliente. Credenciales en variables, nunca en logs o archivos versionados. No instala driver ni crea tablas. Las consultas son parametrizadas, identificadores SQL fijos.

Lectores implementados: PostgresCatalogReader.exercises, PostgresUserReader.get(internal_id), PostgresClassroomReader.list/get/students. Son SUBCONJUNTOS DE LECTURA, no implementaciones completas de los Protocols de mutacion y no se inyectan en el runtime actual. No existe mapeo external-sub inferido ni fallback. No se certifica equivalencia completa memoria/BD con estos lectores.

AXO_STORAGE_MODE=postgresql requiere DATABASE_URL, pero require_complete_runtime rechaza esquema funcional no aprobado aun si se proporciona URL. Se evita un modo hibrido que simule persistencia de sesiones/XP/comprension/asignaciones. Produccion bloqueada. Requisitos fisicos y transaccionales en database-integration.md: solo su responsable crea/aplica cambios. TEST_DATABASE_URL aislada con AXO_ALLOW_TEST_DATABASE=true permite pruebas de lectura/reconexion/rollback; deben usar catalogo ya cargado por responsable. Las pruebas de escrituras estan explicitamente omitidas hasta aprobar esquema, no son mocks exitosos. No se garantiza persistencia tras reinicio o concurrencia multiproceso educativa hasta verificarlas realmente.
