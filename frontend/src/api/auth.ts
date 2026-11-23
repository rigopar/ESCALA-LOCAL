// Endpoints de autenticación del backend (ver docs/api_endpoints.md).
import { peticion } from './cliente'

export type Rol = 'usuario' | 'administrador'

export type Usuario = {
  id: number
  nombre: string
  correo: string
  rol: Rol
  activo: boolean
  fecha_registro: string
  // Si ya confirmó su correo con el enlace que se le envió
  verificado: boolean
  // pendiente | aprobada | rechazada (aprobación por administrador)
  estado?: string
}

export type RespuestaLogin = {
  access_token: string
  token_type: 'bearer'
  // Segundos de vida del token
  expira_en: number
  usuario: Usuario
}

export type DatosRegistro = { nombre: string, correo: string, contrasena: string }

// 201 con el usuario creado · 409 correo repetido · 422 datos inválidos
export function registrar(datos: DatosRegistro) {
  return peticion<Usuario>('/api/auth/registro', { metodo: 'POST', cuerpo: datos })
}

// 200 con el token · 401 credenciales incorrectas · 403 cuenta desactivada · 429 bloqueada
export function iniciarSesion(correo: string, contrasena: string) {
  return peticion<RespuestaLogin>('/api/auth/login', { metodo: 'POST', cuerpo: { correo, contrasena } })
}

// 202 genérico · el código se envía al Telegram verificado de la cuenta
export function solicitarCodigoLoginTelegram(correo: string) {
  return peticion<{ detail: string }>('/api/auth/login-telegram/codigo', {
    metodo: 'POST', cuerpo: { correo },
  })
}

// 200 con token · 401 código inválido o vencido
export function iniciarSesionTelegram(correo: string, codigo: string) {
  return peticion<RespuestaLogin>('/api/auth/login-telegram', {
    metodo: 'POST', cuerpo: { correo, codigo },
  })
}

// 200 con el usuario del token · 401 sin token, inválido o vencido
export function obtenerUsuarioActual(token: string, senal?: AbortSignal) {
  return peticion<Usuario>('/api/auth/yo', { token, senal })
}

// 202 siempre (exista o no la cuenta) · 422 correo inválido
export function solicitarRecuperacion(correo: string) {
  return peticion<{ detail: string }>('/api/auth/recuperar', { metodo: 'POST', cuerpo: { correo } })
}

// 200 contraseña cambiada · 400 enlace inválido, usado o vencido · 422 contraseña inválida
export function restablecerContrasena(token: string, contrasena: string) {
  return peticion<{ detail: string }>('/api/auth/restablecer', { metodo: 'POST', cuerpo: { token, contrasena } })
}

// 202 genérico · el código se envía al Telegram verificado de la cuenta
export function solicitarCodigoRecuperacionTelegram(correo: string) {
  return peticion<{ detail: string }>('/api/auth/recuperar-telegram/codigo', {
    metodo: 'POST', cuerpo: { correo },
  })
}

// 200 contraseña cambiada · 400 código inválido, usado o vencido
export function restablecerContrasenaTelegram(correo: string, codigo: string, contrasena: string) {
  return peticion<{ detail: string }>('/api/auth/restablecer-telegram', {
    metodo: 'POST', cuerpo: { correo, codigo, contrasena },
  })
}

// 200 correo verificado · 400 enlace inválido o vencido
export function verificarCorreo(token: string) {
  return peticion<{ detail: string }>('/api/auth/verificar', { metodo: 'POST', cuerpo: { token } })
}

// 202 siempre (exista o no la cuenta) · 422 correo inválido
export function reenviarVerificacion(correo: string) {
  return peticion<{ detail: string }>('/api/auth/reenviar-verificacion', { metodo: 'POST', cuerpo: { correo } })
}

// 200 con el token · 401 token de Google inválido · 403 correo sin verificar o cuenta desactivada · 503 sin configurar
export function iniciarSesionConGoogle(credencial: string) {
  return peticion<RespuestaLogin>('/api/auth/google', { metodo: 'POST', cuerpo: { credencial } })
}
