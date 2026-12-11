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

// 200 con el token · 401 credenciales incorrectas · 403 cuenta desactivada · 429 bloqueada
export function iniciarSesion(correo: string, contrasena: string) {
  return peticion<RespuestaLogin>('/api/auth/login', { metodo: 'POST', cuerpo: { correo, contrasena } })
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

