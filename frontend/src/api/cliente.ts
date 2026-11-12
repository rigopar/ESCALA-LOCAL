// Cliente HTTP de la API de Escala. Todas las llamadas al backend pasan por aquí.
// El backend siempre responde los errores como { detail: "mensaje en español" },
// así que el mensaje de ErrorApi se puede mostrar tal cual en pantalla.

export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'

export const MENSAJE_SIN_CONEXION = 'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.'

export type ErrorCampo = { campo: string, mensaje: string }

export class ErrorApi extends Error {
  // Código HTTP de la respuesta; 0 cuando no hubo respuesta (sin conexión)
  readonly estado: number
  // Errores por campo de las respuestas 422, para marcar cada input
  readonly errores: ErrorCampo[]

  constructor(mensaje: string, estado: number, errores: ErrorCampo[] = []) {
    super(mensaje)
    this.name = 'ErrorApi'
    this.estado = estado
    this.errores = errores
  }

  get sinConexion() {
    return this.estado === 0
  }
}

export type OpcionesPeticion = {
  metodo?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  // Objeto (se envía como JSON) o FormData (para imágenes)
  cuerpo?: unknown
  token?: string | null
  senal?: AbortSignal
  // 'blob' para descargar un archivo (por ejemplo el Excel); por defecto se espera JSON
  formato?: 'json' | 'blob'
}

function mensajePorEstado(estado: number) {
  if (estado === 401) return 'Tu sesión no es válida. Inicia sesión de nuevo.'
  if (estado === 429) return 'Demasiados intentos. Espera unos minutos e inténtalo de nuevo.'
  if (estado >= 500) return 'El servidor tuvo un problema. Inténtalo más tarde.'
  return 'No se pudo completar la solicitud.'
}

export async function peticion<T>(
  ruta: string,
  { metodo = 'GET', cuerpo, token, senal, formato = 'json' }: OpcionesPeticion = {},
): Promise<T> {
  const headers: Record<string, string> = {}
  let body: BodyInit | undefined
  if (cuerpo instanceof FormData) {
    body = cuerpo
  } else if (cuerpo !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(cuerpo)
  }
  if (token) headers.Authorization = `Bearer ${token}`

  let respuesta: Response
  try {
    respuesta = await fetch(`${API_URL}${ruta}`, { method: metodo, headers, body, signal: senal })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ErrorApi(MENSAJE_SIN_CONEXION, 0)
  }

  if (formato === 'blob' && respuesta.ok) return await respuesta.blob() as T
  const datos: unknown = await respuesta.json().catch(() => null)
  if (!respuesta.ok) {
    const { detail, errores } = (datos ?? {}) as { detail?: unknown, errores?: unknown }
    throw new ErrorApi(
      typeof detail === 'string' ? detail : mensajePorEstado(respuesta.status),
      respuesta.status,
      Array.isArray(errores) ? errores as ErrorCampo[] : [],
    )
  }
  return datos as T
}
