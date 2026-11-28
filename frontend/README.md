# Frontend conectado

React 19.2.8/React DOM del artefacto recibido, reutilizado en `ui/react-runtime.js`.
Vite 8.4.0 con lock npm. No se descargan React ni librerías adicionales para ejecutar las vistas.
`app.html` y `teacher.html` conservan los estilos/mascotas entregados; `ui/connected-app.js`
implementa la conexión a los contratos FastAPI mediante `ui/api.js`.

Desde esta carpeta: `npm ci`, `npm run dev`. URL: <http://127.0.0.1:5173/app.html>.
Build: `npm run build`. Revisión del build: `npm run preview`.
Se necesita el backend en `http://127.0.0.1:8000` con CORS autorizado para este origen.
Variables frontend en `.env.example`; Vite carga `.env.local`, no subirlo a GitHub.

Los tokens se mantienen únicamente en memoria; permisos, respuestas, diagnóstico y XP
provienen de la API. Los datos históricos sintéticos nunca se suman al progreso nuevo.
Los errores de red se muestran y pueden reintentarse; no se reemplazan por cifras inventadas.

Modo demo: elegir estudiante/profesor del aula de 45. El backend debe arrancar con
`AXO_DEMO_SEED=true`. Instrucciones completas y tokens ficticios en el README raíz.
Accounts queda configurable mediante clave **publicable**; su integración real no se ha validado.

No hay fuentes React originales del prototipo. Su runtime, CSS, fuentes incrustadas y
mascotas se conservan; `ui/hero-scene.js`, `ui/feedback.js` y `ui/teacher-link.js` son fuentes
auxiliares anteriores conservadas, pero no se cargan como autoridad del avance conectado.
La versión HTML antigua con respuestas privadas y el panel aleatorio no se distribuyen.
Las URLs `Axo.html`/`maestro.html` redirigen en desarrollo y se generan como alias seguros al compilar.

`mascots/` contiene SVG, manifiesto, selector y vista previa. Regenerar con
`node tools/build-mascots.mjs`; no se incluyen PNG de presentación derivados.
No existe suite frontend heredada; verificar build y flujos contra la API.
