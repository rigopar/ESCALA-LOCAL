import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import * as api from '../api/auth'
import { ErrorApi, peticion, type OpcionesPeticion } from '../api/cliente'
import { ContextoAuth, type EstadoSesion, type ValorAuth } from './contexto'
import { borrarSesion, crearSesion, guardarSesion, leerSesion, type Sesion } from './sesion'

export function AuthProvider({ children }: { children: ReactNode }) {
  // La sesión guardada se lee una sola vez al cargar la página
  const [sesion, setSesion] = useState<Sesion | null>(leerSesion)
  const [estado, setEstado] = useState<EstadoSesion>(() => (sesion ? 'verificando' : 'anonimo'))
  const tokenVerificado = useRef<string | null>(null)

  const cerrarSesion = useCallback(() => {
    borrarSesion()
    setSesion(null)
    setEstado('anonimo')
  }, [])

  const abrirSesion = useCallback((nueva: Sesion) => {
    guardarSesion(nueva)
    tokenVerificado.current = nueva.token
    setSesion(nueva)
    setEstado('autenticado')
  }, [])

  // Al recargar, confirma con el servidor que el token guardado sigue siendo válido
  useEffect(() => {
    if (!sesion || tokenVerificado.current === sesion.token) return
    const control = new AbortController()
    api.obtenerUsuarioActual(sesion.token, control.signal)
      .then((usuario) => {
        tokenVerificado.current = sesion.token
        const actualizada = { ...sesion, usuario }
        guardarSesion(actualizada)
        setSesion(actualizada)
        setEstado('autenticado')
      })
      .catch((error: unknown) => {
        if (control.signal.aborted) return
        // Sin conexión: se conserva la sesión guardada; el servidor la revisará en la próxima petición
        if (error instanceof ErrorApi && error.sinConexion) setEstado('autenticado')
        else cerrarSesion()
      })
    return () => control.abort()
  }, [sesion, cerrarSesion])

  // Cierra la sesión cuando vence el token
  useEffect(() => {
    if (!sesion) return
    // setTimeout no admite más de ~24.8 días; si el token dura más, se revisa de nuevo al recargar
    const espera = Math.min(Math.max(0, sesion.expiraEn - Date.now()), 2 ** 31 - 1)
    const temporizador = setTimeout(cerrarSesion, espera)
    return () => clearTimeout(temporizador)
  }, [sesion, cerrarSesion])

  const iniciarSesion = useCallback(async (correo: string, contrasena: string) => {
    const respuesta = await api.iniciarSesion(correo.trim(), contrasena)
    abrirSesion(crearSesion(respuesta))
    return respuesta.usuario
  }, [abrirSesion])

  const iniciarSesionConGoogle = useCallback(async (credencial: string) => {
    const respuesta = await api.iniciarSesionConGoogle(credencial)
    abrirSesion(crearSesion(respuesta))
    return respuesta.usuario
  }, [abrirSesion])

  const registrar = useCallback(async (datos: api.DatosRegistro) => {
    const correo = datos.correo.trim()
    const creado = await api.registrar({ ...datos, nombre: datos.nombre.trim(), correo })
    // Con la verificación activa la cuenta queda pendiente: no hay sesión hasta abrir el enlace del correo
    return creado.verificado ? iniciarSesion(correo, datos.contrasena) : creado
  }, [iniciarSesion])

  const actualizarUsuario = useCallback((usuario: api.Usuario) => {
    setSesion((actual) => {
      if (!actual) return actual
      const actualizada = { ...actual, usuario }
      guardarSesion(actualizada)
      return actualizada
    })
  }, [])

  const renovarSesion = useCallback((respuesta: api.RespuestaLogin) => {
    abrirSesion(crearSesion(respuesta))
  }, [abrirSesion])

  const token = sesion?.token ?? null
  const peticionConSesion = useCallback(async <T,>(ruta: string, opciones: Omit<OpcionesPeticion, 'token'> = {}) => {
    try {
      return await peticion<T>(ruta, { ...opciones, token })
    } catch (error) {
      if (error instanceof ErrorApi && error.estado === 401) cerrarSesion()
      throw error
    }
  }, [token, cerrarSesion])

  const valor = useMemo<ValorAuth>(() => ({
    estado,
    usuario: sesion?.usuario ?? null,
    iniciarSesion,
    iniciarSesionConGoogle,
    registrar,
    cerrarSesion,
    actualizarUsuario,
    renovarSesion,
    peticionConSesion,
  }), [estado, sesion, iniciarSesion, iniciarSesionConGoogle, registrar, cerrarSesion, actualizarUsuario, renovarSesion, peticionConSesion])

  return <ContextoAuth value={valor}>{children}</ContextoAuth>
}
