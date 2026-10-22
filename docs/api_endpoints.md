# API de Proyecto Escala

Base local: `http://127.0.0.1:8000` · Documentación interactiva: `/docs` (Swagger)

Todas las respuestas son JSON. Los errores siempre tienen la forma `{"detail": "mensaje en español"}`;
los de validación (422) agregan `errores: [{campo, mensaje}]`.

Las rutas marcadas con 🔒 requieren el header `Authorization: Bearer <access_token>`.
En Swagger: botón **Authorize** → pegar el token que devuelve el login.

## Endpoints

| Estado | Método | Ruta | Entrada | Salida (éxito) | Errores | Req. |
|---|---|---|---|---|---|---|
| ✅ Listo | GET | `/api/salud` | — | `200` `{estado, base_datos, analizador, modelo_yolo_listo}` | — (siempre 200; el estado de la BD va en `base_datos`) | RNF-05 |
| ✅ Listo | POST | `/api/auth/registro` | JSON `RegistroEntrada` | `201` `UsuarioPublico` (y envía un correo de bienvenida) | `409` correo repetido · `422` datos inválidos | RF-01, RNF-06 |
| ✅ Listo | POST | `/api/auth/login` | JSON `LoginEntrada` | `200` `TokenSalida` | `401` credenciales incorrectas · `403` cuenta desactivada · `429` bloqueado por intentos · `422` | RF-02, RNF-12 |
| ✅ Listo | GET | `/api/auth/yo` 🔒 | — | `200` `UsuarioPublico` | `401` sin token, token inválido, expirado o emitido antes de cambiar la contraseña | RF-02 |
| ✅ Listo | POST | `/api/auth/recuperar` | JSON `{correo}` | `202` `{detail}` (misma respuesta exista o no la cuenta) | `422` correo inválido | RF-03 |
| ✅ Listo | POST | `/api/auth/restablecer` | JSON `{token, contrasena}` | `200` `{detail}` | `400` enlace inválido, usado o vencido · `422` contraseña inválida | RF-03 |
| ✅ Demo | POST | `/api/analizar` | multipart: `fruto` (`jitomate`\|`aguacate`), `imagen` (JPG/PNG/WEBP, máx. 10 MB) | `200` `{porcentaje, nivel, area_total_px, area_danio_px, imagen_resaltada, metodo, fruto}` | `400` fruto o formato inválido · `413` imagen > 10 MB · `422` imagen oscura, borrosa, sin fruto o datos faltantes | RF-06, RF-09, RF-12 |
| 🕒 Planeado | POST | `/api/analizar` 🔒 | igual que arriba | igual + `id` del análisis guardado | + `401` | RF-15 |
| 🕒 Planeado | GET | `/api/analisis` 🔒 | query `pagina`, `por_pagina` | `200` `{elementos: [Analisis], total, pagina}` (más reciente primero) | `401` | RF-17, RNF-03 |
| 🕒 Planeado | GET | `/api/analisis/{id}` 🔒 | — | `200` `Analisis` | `401` · `404` no existe o es de otro usuario | RF-17 |
| 🕒 Planeado | PATCH | `/api/analisis/{id}` 🔒 | JSON `{nota}` (máx. 500) | `200` `Analisis` | `401` · `404` · `422` | RF-16 |

Las rutas planeadas son una propuesta para los siguientes sprints; sus detalles pueden cambiar.

## Esquemas

**RegistroEntrada**
| Campo | Tipo | Reglas |
|---|---|---|
| `nombre` | texto | obligatorio, 1 a 100 caracteres (se quitan espacios al inicio y final) |
| `correo` | texto | obligatorio, formato de correo, máx. 254; se guarda en minúsculas y es único |
| `contrasena` | texto | obligatorio, 8 a 72 caracteres, al menos una letra y un número |

**LoginEntrada**: `correo` (texto), `contrasena` (texto).

**UsuarioPublico** (nunca incluye la contraseña ni su hash)
`{id, nombre, correo, rol ("usuario" | "administrador"), activo, fecha_registro}`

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
- **Correo:** se envía por SMTP (`SMTP_*` en `.env`). Sin `SMTP_HOST` no se envía nada y el contenido
  del correo, con el enlace, aparece en la consola del servidor (solo para pruebas locales).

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
