# Conectar las pantallas de acceso con la API

La conexión ya está hecha en `frontend/src/api/` y `frontend/src/auth/`. Las pantallas solo
tienen que llamar a `useAuth()`. `<AuthProvider>` ya envuelve a `<App />` en `main.tsx`.

**Las pantallas actuales de `App.tsx` ya están conectadas** (inicio de sesión, registro, nombre del
usuario y cerrar sesión). Si se cambia el diseño, basta con conservar en los formularios los
manejadores `confirmarLogin` / `confirmarRegistro` y los `name` de los inputs: `nombre`, `correo`,
`contrasena` y `confirmacion`. Sin sesión, la app solo muestra las pantallas de acceso.

| Archivo | Qué hace |
|---|---|
| `api/cliente.ts` | `peticion()` para cualquier llamada al backend y la clase `ErrorApi` |
| `api/auth.ts` | Llamadas a registro, login y `/api/auth/yo`, con sus tipos |
| `auth/sesion.ts` | Guarda la sesión en el navegador (token + usuario, nunca la contraseña) |
| `auth/validacion.ts` | Validaciones del formulario con los textos del diseño |
| `auth/contexto.ts` | `useAuth()` |
| `auth/AuthProvider.tsx` | Mantiene la sesión, la verifica al recargar y la cierra cuando vence |

## `useAuth()`

```tsx
const { estado, usuario, iniciarSesion, registrar, cerrarSesion, peticionConSesion } = useAuth()
```

- `estado`: `'verificando'` (recargó la página y se está revisando la sesión), `'anonimo'` o `'autenticado'`.
- `usuario`: `{ id, nombre, correo, rol, activo, fecha_registro }` o `null`.
- `iniciarSesion(correo, contrasena)` y `registrar({ nombre, correo, contrasena })` lanzan `ErrorApi`
  si algo falla. **Su `message` ya viene en español y se puede mostrar tal cual.**
  `registrar` crea la cuenta y además inicia sesión.
- `peticionConSesion(ruta, opciones)`: para las rutas 🔒 (por ejemplo el historial). Agrega el token y,
  si el servidor responde 401, cierra la sesión.

## Inicio de sesión

```tsx
import { useState, type FormEvent } from 'react'
import { useAuth } from './auth/contexto'
import { ErrorApi } from './api/cliente'
import { validarLogin } from './auth/validacion'

const { iniciarSesion } = useAuth()
const [error, setError] = useState('')
const [enviando, setEnviando] = useState(false)

const enviar = async (event: FormEvent<HTMLFormElement>) => {
  event.preventDefault()
  const datos = new FormData(event.currentTarget)
  const correo = String(datos.get('correo') ?? '')
  const contrasena = String(datos.get('contrasena') ?? '')
  const errores = validarLogin(correo, contrasena)
  if (errores.correo || errores.contrasena) return setError(errores.correo ?? errores.contrasena ?? '')

  setEnviando(true)
  setError('')
  try {
    await iniciarSesion(correo, contrasena)
    irA('inicio')
  } catch (e) {
    setError(e instanceof ErrorApi ? e.message : 'Ocurrió un error inesperado.')
  } finally {
    setEnviando(false)
  }
}
```

Mensajes que puede mostrar: "Correo o contraseña incorrectos." (401), "La cuenta está desactivada." (403),
"Demasiados intentos fallidos. Intente de nuevo en 15 minuto(s)." (429) y el de sin conexión.

## Registro

```tsx
import { requisitosContrasena, validarRegistro, TEXTO_REQUISITOS_CONTRASENA } from './auth/validacion'

const errores = validarRegistro({ nombre, correo, contrasena, confirmacion })
// errores.nombre / .correo / .contrasena / .confirmacion -> texto para debajo de cada campo
// Si no hay errores: await registrar({ nombre, correo, contrasena })

// Línea "✓ Al menos 8 caracteres, una letra y un número." en vivo:
const { cumple } = requisitosContrasena(contrasena)
```

Si el correo ya existe, `registrar` lanza `ErrorApi` con estado 409 y el mensaje
"Ya existe una cuenta con ese correo.". Con estado 422, `e.errores` trae `[{ campo, mensaje }]`.

## Datos del usuario y cerrar sesión

```tsx
const { estado, usuario, cerrarSesion } = useAuth()

if (estado === 'verificando') return <p>Cargando…</p>
// Iniciales para el avatar: usuario?.nombre.split(' ').map((p) => p[0]).slice(0, 2).join('')
<button onClick={() => { cerrarSesion(); irA('inicio-sesion') }}>Cerrar sesión</button>
```

## Recuperar acceso (RF-03)

Ya funciona de punta a punta en `App.tsx`:

1. **Recupera tu acceso** (`confirmarRecuperacion`, input `correo`) llama a `solicitarRecuperacion(correo)`
   y pasa a **Revisa tu correo**. La respuesta es la misma exista o no la cuenta.
2. El correo trae un enlace `http://localhost:5173/?restablecer=<token>`. Al abrirlo, la app muestra
   **Elige una nueva contraseña** (vista `nueva-contrasena`) y quita el token de la barra de direcciones.
3. `confirmarNuevaContrasena` (inputs `contrasena` y `confirmacion`) llama a
   `restablecerContrasena(token, contrasena)`; si sale bien, regresa al login con un aviso verde.

Sin SMTP configurado en `backend/.env`, el correo no se envía: el enlace aparece en la terminal donde
corre `uvicorn`. Cópialo al navegador para probar.
