# API de Proyecto Escala

Base local: `http://127.0.0.1:8000` · Documentación interactiva: `/docs` (Swagger)

Todas las respuestas son JSON. Los errores siempre tienen la forma `{"detail": "mensaje en español"}`;
los de validación (422) agregan `errores: [{campo, mensaje}]`.

Las rutas marcadas con 🔒 requieren el header `Authorization: Bearer <access_token>`.
En Swagger: botón **Authorize** → pegar el token que devuelve el login.

## Endpoints

| Estado | Método | Ruta | Entrada | Salida (éxito) | Errores | Req. |
|---|---|---|---|---|---|---|
| ✅ Listo | GET | `/api/salud` | — | `200` `{estado, base_datos, analizador, modelo_yolo_listo, modelos_yolo}` | — (siempre 200; el estado de la BD va en `base_datos`) | RNF-05 |
| ✅ Listo | POST | `/api/auth/registro` | JSON `RegistroEntrada` | `201` `UsuarioPublico` (y envía un correo de bienvenida) | `409` correo repetido · `422` datos inválidos | RF-01, RNF-06 |
| ✅ Listo | POST | `/api/auth/login` | JSON `LoginEntrada` | `200` `TokenSalida` | `401` credenciales incorrectas · `403` cuenta desactivada · `429` bloqueado por intentos · `422` | RF-02, RNF-12 |
| ✅ Listo | GET | `/api/auth/google/config` | — | `200` `{client_id}` (null si está apagado) | — | Acceso con Google |
| ✅ Listo | POST | `/api/auth/google` | JSON `{credencial}` (ID token de Google) | `200` `TokenSalida` | `401` token inválido · `403` correo sin verificar o cuenta desactivada · `503` sin configurar · `422` | Acceso con Google |
| ✅ Listo | GET | `/api/admin/resumen` | — (administrador) | `200` `{pendientes}` | `401` · `403` | Administración (contador) |
| ✅ Listo | GET | `/api/admin/solicitudes?estado=` | — (administrador) | `200` lista de cuentas (sin las dadas de baja) con `fecha_registro` y `estado_actualizado_en` (fecha de aprobación o rechazo; `null` si está pendiente o es anterior a CC-041) | `401` · `403` no es administrador · `422` | Solicitudes |
| ✅ Listo | POST | `/api/admin/usuarios/{id}/aprobar` | — (administrador) | `200` cuenta | `401` · `403` · `404` | Solicitudes |
| ✅ Listo | POST | `/api/admin/usuarios/{id}/rechazar` | — (administrador) | `200` cuenta | `401` · `403` · `404` · `409` administrador | Solicitudes |
| ✅ Listo | GET | `/api/admin/archivo?pagina=&por_pagina=` | — (administrador) | `200` `{total, pagina, elementos}`: análisis dejados al laboratorio y de cuentas dadas de baja (`cuenta_eliminada`); `grado` calculado desde el porcentaje | `401` · `403` | Archivo |
| ✅ Listo | GET | `/api/admin/archivo/excel` | — (administrador) | `200` .xlsx | `401` · `403` | Archivo |
| ✅ Listo | GET | `/api/auth/telegram/config` | — | `200` `{habilitado}`; indica si Telegram está configurado para mostrar u ocultar sus opciones en la interfaz | — | RF-02 |
| ✅ Listo | POST | `/api/auth/login-telegram/codigo` | JSON `{correo}` | `202` respuesta genérica; requiere correo confirmado y Telegram vinculado/verificado, y envía el código | `422` · `503` configuración | RF-02 |
| ✅ Listo | POST | `/api/auth/login-telegram` | JSON `{correo, codigo}` | `200` `TokenSalida`; requiere correo confirmado y Telegram vinculado/verificado; el código se consume una vez | `401` código inválido/vencido · `422` · `503` configuración | RF-02 |
| ✅ Listo | GET | `/api/auth/yo` 🔒 | — | `200` `UsuarioPublico` | `401` sin token, token inválido, expirado o emitido antes de cambiar la contraseña | RF-02 |
| ✅ Listo | POST | `/api/auth/recuperar` | JSON `{correo}` | `202` `{detail}` (misma respuesta exista o no la cuenta) | `422` correo inválido | RF-03 |
| ✅ Listo | POST | `/api/auth/restablecer` | JSON `{token, contrasena}` | `200` `{detail}` | `400` enlace inválido, usado o vencido · `422` contraseña inválida | RF-03 |
| ✅ Listo | POST | `/api/auth/recuperar-telegram/codigo` | JSON `{correo}` | `202` respuesta genérica; requiere correo confirmado y Telegram vinculado/verificado, y envía el código | `422` · `503` configuración | RF-03 |
| ✅ Listo | POST | `/api/auth/restablecer-telegram` | JSON `{correo, codigo, contrasena}` | `200` contraseña cambiada; requiere correo confirmado y Telegram vinculado/verificado; invalida sesiones y otros códigos/enlaces | `400` código inválido/vencido · `422` · `503` configuración | RF-03 |
| ⚠️ Compatibilidad | POST | `/api/auth/recuperar-celular` | JSON `{celular, canal: "telegram"}` | API heredada; no se ofrece en la interfaz | `422` · `502`/`503` Telegram/configuración | — |
| ⚠️ Compatibilidad | POST | `/api/auth/restablecer-celular` | JSON `{celular, codigo, contrasena}` | API heredada; no se ofrece en la interfaz | `400` código inválido/vencido · `422` datos inválidos · `503` configuración | — |
| ✅ Listo | POST | `/api/auth/verificar` | JSON `{token}` | `200` `{detail}` (repetirlo no hace daño) | `400` enlace inválido o vencido | RF-01 |
| ✅ Listo | POST | `/api/auth/reenviar-verificacion` | JSON `{correo}` | `202` `{detail}` (misma respuesta exista o no la cuenta) | `422` correo inválido | RF-01 |
| ✅ Listo | GET | `/api/tratamientos` 🔒 | — | `200` lista compartida `{id,nombre,usos}` (`usos` = análisis de todos los usuarios que lo tienen) | `401` | — |
| ✅ Listo | POST | `/api/tratamientos` 🔒 | JSON `{nombre}` | `201` tratamiento creado `{id,nombre,usos}` | `401` · `409` nombre duplicado · `422` nombre vacío o mayor a 100 caracteres | — |
| ✅ Listo | PATCH | `/api/tratamientos/{id}` 🔒 | JSON `{nombre}` | `200` `{id,nombre,usos}`; el nombre nuevo se ve en todos los análisis que lo usan | `401` · `404` · `409` nombre duplicado · `422` | — |
| ✅ Listo | DELETE | `/api/tratamientos/{id}` 🔒 | — | `204` | `401` · `404` · `409` se usa en uno o más análisis (no se borra) | — |
| ✅ Listo | POST | `/api/analizar` | multipart: `fruto`, `tipo_tejido`, 1 archivo `imagenes` para aguacate/pulpa o 2 para jitomate y aguacate/cáscara (JPG/PNG/WEBP, máx. 10 MB c/u); opcional `calibraciones_json` con `{cm,px}` por foto | `200` porcentaje, grado, áreas en píxeles y (si todas las vistas contadas están calibradas) cm², tamaño estimado, escala por vista, máscaras y método | `400` fruto/tejido/cantidad/calibración/formato inválidos · `413` archivo > 10 MB · `422` imagen oscura, borrosa o sin fruto · `503` modelo YOLO-seg no disponible | RF-06, RF-09, RF-12 |
| ✅ Listo | GET | `/api/analisis` 🔒 | query `pagina`, `por_pagina` | `200` `{elementos, total, pagina}` con resúmenes del usuario actual (sin firmar imágenes hasta abrir un análisis) | `401` | RF-17 |
| ✅ Listo | GET | `/api/analisis/{id}` 🔒 | — | `200` análisis y enlaces firmados temporales de su usuario | `401` · `404` no existe o es de otro usuario | RF-17 |
| ✅ Listo | GET | `/api/analisis/{id}/compartir` 🔒 | — | `200` imagen JPG `image/jpeg` de 900 × 1200 px, con las vistas resaltadas (contorno y daño) y datos del análisis | `401` · `404` no existe o es de otro usuario · `502` faltan imágenes privadas | — |
| ✅ Listo | POST | `/api/analisis` 🔒 | multipart `fruto`, `tipo_tejido`, `resultado_json`, `tratamiento_id`, `temperatura_c`, `dias_almacenamiento`, opcionales `etiqueta` (máx. 60) y `comentario_tratamiento` (máx. 1000), e `imagenes` (máx. 10 MiB c/u) | `201` análisis y metadatos guardados con imágenes privadas | `400`/`413`/`422` validación · `401` · `503` Storage no configurado | RF-15 |
| ✅ Listo | PATCH | `/api/analisis/{id}` 🔒 | multipart igual a POST | `200` análisis actualizado; sustituye de forma segura fotos y máscaras anteriores | `401` · `404` · `400`/`413`/`422` · `503` Storage | RF-16 |
| ✅ Listo | DELETE | `/api/analisis/{id}` 🔒 | — | `204`; elimina registro y objetos privados asociados | `401` · `404` · `503` Storage | RF-17 |
| ✅ Listo | PATCH | `/api/analisis/{id}/resultados` 🔒 | JSON `{resultados}` (máx. 5000; vacío los borra) | `200` `{resultados, resultadosActualizadosEn}`; no reenvía fotos | `401` · `404` no existe o es de otro usuario · `422` | — |
| ✅ Listo | POST | `/api/analisis/exportar` 🔒 | JSON `{filas: [{id, fruto, tipo_tejido, tratamiento, temperatura_c, dias_almacenamiento, porcentaje, grado, fecha_ms, fecha}]}` (máx. 10 000) | `200` archivo `.xlsx`: hoja Análisis (tabla con formato) y hoja Resumen (daño promedio por tratamiento y por grado con n, desviación estándar muestral, mínimo y máximo, y una gráfica de columnas con barras de ± 1 DE para cada uno) | `401` · `422` datos inválidos | — |
| ✅ Listo | PATCH | `/api/perfil` 🔒 | JSON `{nombre}` | `200` `UsuarioPublico` | `401` · `422` | — |
| ✅ Listo | GET | `/api/perfil/telegram` 🔒 | — | `200` `{vinculado, verificado}` | `401` | — |
| ✅ Listo | POST | `/api/perfil/telegram/vinculo` 🔒 | — | `200` `{detail, url, expira_en}`; crea enlace de un solo uso, válido 10 minutos | `401` · `502`/`503` Telegram/configuración | — |
| ✅ Listo | POST | `/api/perfil/telegram/verificaciones` 🔒 | — | `202` `{detail, challenge_id}`; envía un código para verificar la cuenta de Telegram | `401` · `409` ya verificada o Telegram no vinculado · `429` · `502`/`503` | — |
| ✅ Listo | POST | `/api/perfil/telegram/verificaciones/confirmar` 🔒 | JSON `{challenge_id, codigo}` | `200` `{vinculado, verificado}`; consume el código y marca Telegram verificado | `400` código inválido/vencido · `401` · `409` | — |
| ✅ Listo | POST | `/api/telegram/webhook` | JSON de actualización de Telegram + `X-Telegram-Bot-Api-Secret-Token` | `200` procesa `/start <token>` y vincula el chat en un solo uso | `403` webhook no autorizado · `502` Telegram · `503` configuración | — |
| ⚠️ Compatibilidad | POST | `/api/perfil/celular/verificaciones` 🔒 | JSON `{celular, canal: "telegram"}` (`celular` en E.164) | API heredada para perfiles con celular; ya no aparece en la interfaz | `400` · `401` · `409` · `422` · `429` · `502`/`503` | — |
| ⚠️ Compatibilidad | POST | `/api/perfil/celular/verificaciones/actual` 🔒 | JSON `{canal: "telegram"}` | API heredada; ya no aparece en la interfaz | `400` · `401` · `422` · `429` · `502`/`503` | — |
| ⚠️ Compatibilidad | POST | `/api/perfil/celular/verificaciones/confirmar` 🔒 | JSON `{challenge_id, codigo}` | API heredada; el código no verifica un número nuevo | `400` · `401` · `409` · `422` | — |
| ✅ Listo | POST | `/api/perfil/correo` 🔒 | JSON `{correo, contrasena}` (contraseña actual) | `200` `{detail, usuario, requiere_verificacion}`; con SMTP el correo nuevo debe verificarse antes del próximo login | `400` contraseña incorrecta o mismo correo · `409` correo en uso · `422` · `429` bloqueado | — |
| ✅ Listo | POST | `/api/perfil/contrasena` 🔒 | JSON `{actual, nueva}` | `200` `TokenSalida` con un token nuevo; las demás sesiones quedan cerradas | `400` contraseña incorrecta o igual a la actual · `422` · `429` | — |
| ✅ Listo | POST | `/api/perfil/eliminar` 🔒 | JSON `{contrasena}` | `204`; **baja lógica** (CC-041): `activo = false` y `eliminado_en`; no borra la cuenta, sus análisis ni sus fotos. Los tokens anteriores responden `401` y el login `403` "Esta cuenta fue eliminada…" | `400` · `429` | — |
| ✅ Listo | GET | `/api/perfil/foto` 🔒 | — | `200` `{url}` (enlace firmado de 1 h o `null`) | `401` · `503` | — |
| ✅ Listo | POST | `/api/perfil/foto` 🔒 | multipart `foto` (JPG/PNG/WEBP, máx. 5 MB, mín. 64 px) | `200` `{url}`; se guarda recortada en 320 × 320 | `400` · `413` · `401` · `503` | — |
| ✅ Listo | DELETE | `/api/perfil/foto` 🔒 | — | `204` | `401` · `503` | — |

`/api/analizar` acepta también el campo antiguo `imagen` por compatibilidad.
Las rutas de historial usan el esquema aditivo de `backend/storage_analysis.sql`
y el bucket privado `escala-analisis`; requieren configurar
`SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` en el backend. Los enlaces de
descarga son firmados y de corta duración.
La ruta `GET /api/analisis/{id}/compartir` genera la tarjeta únicamente cuando
se solicita desde el botón de compartir. La aplicación intenta compartir el JPG
con la API Web Share del dispositivo; si no está disponible, descarga la imagen y
abre WhatsApp con un texto para adjuntarla manualmente. No requiere WhatsApp
Business API ni credenciales de Meta: el archivo se genera en el backend y las
imágenes privadas nunca se publican.
La tarjeta renderiza el texto con la familia de fuentes de la interfaz
(Inter/Segoe UI/Arial, según las fuentes disponibles en el servidor); para ello
el backend requiere Pillow.
Las escalas privadas por vista se guardan como PNG en el bucket existente, por
lo que no requieren ampliar su lista de tipos MIME ni cambiar tablas.

En aguacate se debe elegir `tipo_tejido=cascara` o `pulpa`; jitomate solo admite
`exterior`. Para calibrar cada toma, `calibraciones_json` es una lista con un
objeto `{ "cm": longitud_conocida, "px": longitud_en_la_foto }` por vista; ambos
valores deben ser positivos o ambos `null`. Las medidas físicas solo se informan
si todas las vistas contadas tienen calibración. La referencia debe estar en el
mismo plano visible que el fruto; una distancia aproximada de cámara, por sí
sola, no determina una escala física. Las escalas por vista se conservan como
objetos JSON privados en Storage, sin modificar el esquema de la base de datos.
`tratamiento_id` referencia el catálogo global de tratamientos; `temperatura_c`
acepta °C con decimales (desde −273.15) y `dias_almacenamiento` un entero no
negativo. Las tres columnas son nulas únicamente para conservar análisis
históricos creados antes de esta funcionalidad. Para actualizar una base
existente, ejecuta `backend/migracion_tratamientos_metadatos.sql` en Supabase.
El porcentaje se calcula dentro del contorno de cada fruto y promedia las
proporciones de daño de las vistas contadas; con dos vistas, cada una aporta
el 50 % aunque las máscaras tengan tamaños distintos. El área total y la dañada
en píxeles o cm² se acumulan por separado. El cálculo no reconstruye una
superficie 3D ni elimina geométricamente zonas superpuestas. El grado se calcula
sobre el porcentaje con los límites 0, 1–10, 11–25, 26–50, 51–75 y 76–100%.

## Esquemas

**RegistroEntrada**
| Campo | Tipo | Reglas |
|---|---|---|
| `nombre` | texto | obligatorio, 1 a 100 caracteres (se quitan espacios al inicio y final) |
| `correo` | texto | obligatorio, formato de correo, máx. 254; se guarda en minúsculas y es único |
| `contrasena` | texto | obligatorio, 8 a 72 caracteres, al menos una letra y un número |

**LoginEntrada**: `correo` (texto), `contrasena` (texto).

**UsuarioPublico** (nunca incluye la contraseña ni su hash)
`{id, nombre, correo, celular, celular_verificado, rol ("usuario" | "administrador"), activo, fecha_registro}`

**TokenSalida**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expira_en": 3600,
  "usuario": { "id": 1, "nombre": "Ana López", "correo": "ana@ejemplo.com", "rol": "usuario", "activo": true, "fecha_registro": "2026-10-18T20:00:00Z" }
}
```

## Reglas de seguridad

- **Contraseñas** cifradas con bcrypt (costo 12). Nunca se guardan ni se devuelven en texto plano (RNF-06).
- **Token JWT** firmado con HS256. Contiene `sub` (id del usuario), `rol`, `iat` y `exp`.
  Dura `JWT_EXPIRACION_MINUTOS` (60 por defecto). El secreto `JWT_SECRETO` vive en `.env`, fuera de GitHub.
- **Bloqueo:** 5 intentos fallidos consecutivos bloquean el login de esa cuenta 15 minutos (`429` con
  header `Retry-After`). Un login correcto reinicia el contador.
- **Mensaje único** para correo inexistente y contraseña incorrecta: no revela qué correos están registrados.
- **El registro siempre crea rol `usuario`.** Un administrador se asigna directamente en la base de datos.
- **Recuperar contraseña (RF-03):** `POST /api/auth/recuperar` manda por correo un enlace
  `FRONTEND_URL/?restablecer=<token>`. El enlace vence en `RECUPERACION_MINUTOS` (30), sirve una sola vez
  y pedir otro invalida el anterior. Se envía como máximo un correo por minuto por cuenta.
  En la base solo se guarda el hash SHA-256 del token (tabla `tokens_recuperacion`).
- **Al restablecer la contraseña** se desbloquea la cuenta y se cierran todas las sesiones abiertas antes
  (los JWT con `iat` anterior al cambio responden `401`).
- **Correo de bienvenida:** al registrarse, el usuario recibe "Bienvenido a Escala" con un enlace a la app.
  Se envía después de responder, así que un servidor de correo lento no retrasa el registro.
- **Correo:** se envía por SMTP (`SMTP_*` en `.env`). Sin `SMTP_HOST` no se envía
  nada; los registros no incluyen el cuerpo del correo, enlace ni token.
- **Telegram / OTP:** `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` y
  `TELEGRAM_WEBHOOK_URL` se configuran solo en el backend. El usuario primero vincula
  el bot desde su perfil; Telegram no puede iniciar conversaciones hasta que el usuario
  pulse Iniciar. La API genera códigos aleatorios de seis dígitos, guarda solo un HMAC,
  limita intentos a cinco y reenvíos a uno por minuto; vencen en 10 minutos. Para
  verificar Telegram, iniciar sesión o recuperar la contraseña se requiere el correo
  verificado y un chat Telegram vinculado. La verificación de Telegram no sustituye
  la verificación independiente del correo.

## Ejemplo para el frontend

```ts
const r = await fetch(`${API_URL}/api/auth/login`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ correo, contrasena }),
})
const body = await r.json()
if (!r.ok) throw new Error(body.detail)        // detail siempre es texto en español
const { access_token } = body

// En las rutas protegidas:
fetch(`${API_URL}/api/auth/yo`, { headers: { Authorization: `Bearer ${access_token}` } })
```

En `PATCH /api/analisis/{id}`, `etiqueta` y `comentario_tratamiento` solo se actualizan si vienen en el
formulario: un cliente que no los envía no borra los guardados; enviarlos vacíos sí los borra. Las respuestas
de análisis incluyen `etiqueta`, `comentarioTratamiento`, `resultados` y `resultadosActualizadosEn`.
Para una base existente, ejecuta `backend/migracion_etiqueta_resultados.sql` en Supabase antes de desplegar la API.

**Grado de daño (CC-041):** la escala oficial es el grado, calculado siempre desde el porcentaje y el fruto con
`backend/clasificacion.py` (Jitomate 0–5: `=0`, `(0,10]`, `(10,25]`, `(25,50]`, `(50,75]`, `(75,100]`; Aguacate 0–4:
`=0`, `(0,25]`, `(25,50]`, `(50,75]`, `(75,100]`). El campo `nivel` de las respuestas se conserva solo por
compatibilidad y ya no se muestra; el cliente ya no necesita enviarlo en `resultado_json`.
