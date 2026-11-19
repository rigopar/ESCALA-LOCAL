import { createContext, useContext } from 'react'
import type { DatosRegistro, RespuestaLogin, Usuario } from '../api/auth'
import type { OpcionesPeticion } from '../api/cliente'

// verificando: hay una sesión guardada y se está confirmando con el servidor
export type EstadoSesion = 'verificando' | 'anonimo' | 'autenticado'

export type ValorAuth = {
  estado: EstadoSesion
  usuario: Usuario | null
  // Lanzan ErrorApi; su .message se puede mostrar tal cual
  iniciarSesion: (correo: string, contrasena: string) => Promise<Usuario>
  // Con el ID token que entrega Google; crea la cuenta si no existe o la une a la del mismo correo
  iniciarSesionConGoogle: (credencial: string) => Promise<Usuario>
  // Crea la cuenta. Si su correo ya está verificado inicia sesión; si no, devuelve el usuario con verificado=false
  registrar: (datos: DatosRegistro) => Promise<Usuario>
  cerrarSesion: () => void
  // Desde el perfil: reemplaza los datos públicos del usuario guardados en la sesión
  actualizarUsuario: (usuario: Usuario) => void
  // Desde el perfil: al cambiar la contraseña el servidor entrega un token nuevo
  renovarSesion: (respuesta: RespuestaLogin) => void
  // Para las rutas protegidas (🔒): agrega el token y cierra la sesión si el servidor responde 401
  peticionConSesion: <T>(ruta: string, opciones?: Omit<OpcionesPeticion, 'token'>) => Promise<T>
}

export const ContextoAuth = createContext<ValorAuth | null>(null)

export function useAuth(): ValorAuth {
  const valor = useContext(ContextoAuth)
  if (!valor) throw new Error('useAuth debe usarse dentro de <AuthProvider>.')
  return valor
}
