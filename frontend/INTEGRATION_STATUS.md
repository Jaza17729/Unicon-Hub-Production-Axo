# Fase 11 - estado de la entrega compacta

Implementados: cliente API Bearer configurable, login demo validado por /me, diagnostico,
ruta/recomendaciones, microlecciones y ejemplos, comprobacion, ejercicios/pistas/progreso,
aulas/invitaciones, estadisticas con historico sintetico separado y asignaciones.
Framework React/DOM conservado; CSS/mascotas recibidos, sin estadisticas generadas localmente.

Verificado en navegador local: pantalla de login, login estudiante, login profesor y aula
con 45 inscritos/42 diagnosticos historicos. Los flujos completos del backend tienen pruebas;
no se declara verificacion visual exhaustiva de cada pantalla o de todo el flujo movil.
Build del original conectado paso. Build y suite de la copia compacta: ver docs/PACKAGING.md.

Originales frontend read-only conservados fuera de esta entrega; no se distribuye el bundle
con claves privadas ni el antiguo panel simulado. app.html/teacher.html son entradas conectadas.
No se carga .offline-archive ni caches. No tokens/passwords/progreso autoritativo en localStorage.

Pendientes: Accounts real, PostgreSQL completo y persistencia tras reinicio; tienda/logros/monedas
y "no se" de diagnostico requieren contratos adicionales. No hay TTS original identificado.
Configuracion y comandos en README raiz; repositorios memory/mock con demo explicita.
