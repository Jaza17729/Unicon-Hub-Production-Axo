# Foundathyon Accounts - fase 3

## Evidencia oficial y limites

Consultado 2026-11-28: https://docs.foundathyon.com/en/accounts/quickstart
Documenta base https://foundathyon.com/services/accounts, registro POST /api/v1/emails/signup e inicio POST /api/v1/emails/signin con X-API-Key publicable y JSON email/password. Devuelve access_token y refresh_token. GET /api/v1/refresh-jwt usa Bearer refresh; GET /api/v1/validate-access usa Bearer access. JWT de acceso RS256 con sub, aud y role; duracion por defecto 15 minutos. La app asigna rol predeterminado. La renovacion rota refresh tokens.

No se pudieron recuperar https://foundathyon.com/, https://docs.foundathyon.com/en/accounts/token-validation, /accounts/jwt, /accounts/refresh-tokens ni /accounts/password-reset. El indice https://docs.foundathyon.com/en referencia esos modulos, pero no acredita sus contratos completos. NO se verificaron valor/presencia de issuer, mecanismo de entrega/rotacion de clave publica, JWKS, claim de tipo access/refresh, lista completa de claims obligatorios, cierre de sesion, revocacion o recuperacion. No se inventan esos endpoints. La comprobacion criptografica local NO demuestra revocacion inmediata.

## Arquitectura implementada

FoundathyonAuthenticator conserva authenticate(token)->Identity|None. PyJWT con cryptography valida RS256 exclusivamente con clave RSA publica configurada (minimo 2048 bits), exp, sub, aud, iss y role requeridos. El issuer explicito es una precondicion conservadora de Axo, pendiente de confirmar con el proveedor: si sus tokens no llevan iss, no debilitar silenciosamente esta regla; acordar contrato primero. Se verifican nbf/iat si aparecen. No se utilizan jku, jwk, x5u ni kid para descargar/elegir claves. No hay JWKS ni descubrimiento automatico implementado.

Despues de firma/claims, validate-access se consulta por HTTPS para confirmar finalidad de acceso hasta verificar claim diferenciador. Timeout 5 segundos, sin redirecciones, sin cache, fallo cerrado ante red o respuesta invalida. Una caida puede producir 401; no existe fallback mock. No se registran tokens ni respuestas de error del proveedor. Este control online NO prueba por si solo todas las garantias de revocacion.

LocalStudentMapper vincula (issuer,audience,subject) a UUID determinista local y siempre student/practice. role del proveedor no concede privilegios educativos. Identidades locales son temporales/sinteticas. IdentityMapper sustituible debe consultar asignaciones autorizadas en BD; una identidad no vinculada puede ser rechazada. No se usa correo ni cuerpos HTTP para asignar identidad.

## Configuracion interna (no nombres oficiales del proveedor)

AXO_MODE=development o test; AXO_AUTH_MODE=external activa el adaptador. AXO_CORS_ORIGINS contiene origenes explicitos. FOUNDATHYON_AUDIENCE es ID de app confirmado, FOUNDATHYON_ISSUER es issuer confirmado, FOUNDATHYON_PUBLIC_KEY es PEM publico RSA; las tres obligatorias en external. Se admite PEM con saltos reales o escapes literales \n. No se necesita secret API key para verificar JWT. No se carga .env automaticamente. No se implementan FOUNDATHYON_JWKS_URL ni URL configurable: base oficial fijada, sin URLs del token.

En PowerShell desde axoproject, despues de instalar manualmente requirements:
```powershell
$env:AXO_MODE="development"
$env:AXO_AUTH_MODE="external"
$env:FOUNDATHYON_AUDIENCE="<app-id-confirmado>"
$env:FOUNDATHYON_ISSUER="<issuer-confirmado>"
$env:FOUNDATHYON_PUBLIC_KEY=Get-Content -Raw "<ruta-a-clave-publica.pem>"
.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```
No usar claves de prueba fuera de tests. Produccion continua bloqueada mientras no existan persistencia y correspondencia autorizadas. No se aprovisionaron recursos.

## Panel: pasos confirmados y datos pendientes

El quickstart indica abrir el servicio Accounts, API keys, Initial API Keys y copiar publishable key. La secret key es exclusivamente servidor y no es necesaria para este adaptador. Para un servicio ya existente, comprobar app ID/audience, rol default, configuracion de verificacion email y permisos de la clave publicable. No crear recursos de pago.

Obtener manualmente del panel o soporte: PEM PUBLICO de firma y procedimiento de rotacion; issuer exacto y confirmacion de iss; contrato de claims obligatorio y diferenciacion access/refresh; instrucciones oficiales de logout, revocacion y recuperacion; restricciones/cuotas y configuracion de origenes/redirects. No se conoce la pantalla exacta de clave publica y no se inventa. Se puede compartir public key/app ID/issuer y documentacion; no enviar contrasenas, tokens de usuarios, refresh tokens, claves privadas o secret keys por chat.

## Frontend y solicitudes

Frontend registra/inicia sesion directamente con Accounts segun quickstart, conserva la sesion con mecanismo acordado por UI y envia SOLO access token a Axo mediante Authorization: Bearer <access-token>. Gestiona renovacion y 401; no envia refresh token a endpoints educativos. No mapea role del proveedor a teacher ni declara user_id. Los flujos login/registro no se duplicaron como endpoints Axo. Logout local no garantiza revocacion remota; implementacion completa pendiente del contrato oficial. Recuperacion pendiente de verificar.

GET /api/v1/me devuelve external_id, internal_id, role, authenticated y permissions, nunca tokens. Puede probarse con Invoke-RestMethod y encabezado Authorization almacenado solo en la sesion local de PowerShell. Swagger /docs admite Bearer. Las otras rutas educativas conservan permiso practice e identidad interna aislada.

## Pruebas y estado real

35 pruebas anteriores pasan sin cambios. Suite ampliada: 37 passed, 18 skipped, 1 warning en este entorno. Las 18 criptograficas se omiten explicitamente porque faltan PyJWT/cryptography; generan RSA temporal al disponer de dependencias y simulan validate-access con MockTransport. Ningun token real fue utilizado. Esto NO certifica integracion real con Foundathyon. Instalar manualmente:
```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe -m pytest -c backend/pytest.ini -q
```
Antes de fase 4: ejecutar criptografia, confirmar contrato real, probar con usuario ficticio de Accounts y coordinar identidad con BD. No habilitar produccion por cambiar variables.
