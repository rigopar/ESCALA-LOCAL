// Sesión guardada en el navegador para no pedir el login en cada recarga.
// Solo se guarda el token y los datos públicos del usuario (nunca la contraseña).
import type { RespuestaLogin, Usuario } from '../api/auth'

const CLAVE = 'escala.sesion'

export type Sesion = {
  token: string
  // Fecha de expiración del token en milisegundos (Date.now())
  expiraEn: number
  usuario: Usuario
}

export function crearSesion(respuesta: RespuestaLogin): Sesion {
  return {
    token: respuesta.access_token,
    expiraEn: Date.now() + respuesta.expira_en * 1000,
    usuario: respuesta.usuario,
  }
}

// localStorage puede fallar (modo privado, almacenamiento bloqueado): la app sigue
// funcionando, solo que la sesión no sobrevive a una recarga.
export function guardarSesion(sesion: Sesion) {
  try {
    localStorage.setItem(CLAVE, JSON.stringify(sesion))
  } catch {
    // sin almacenamiento disponible
  }
}

export function leerSesion(): Sesion | null {
  try {
    const texto = localStorage.getItem(CLAVE)
    if (!texto) return null
    const sesion = JSON.parse(texto) as Partial<Sesion>
    if (typeof sesion.token !== 'string' || typeof sesion.expiraEn !== 'number' || !sesion.usuario) {
      borrarSesion()
      return null
    }
    if (sesion.expiraEn <= Date.now()) {
      borrarSesion()
      return null
    }
    return sesion as Sesion
  } catch {
    return null
  }
}

export function borrarSesion() {
  try {
    localStorage.removeItem(CLAVE)
  } catch {
    // sin almacenamiento disponible
  }
}
