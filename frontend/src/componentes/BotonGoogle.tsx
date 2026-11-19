import { useEffect, useRef, useState } from 'react'
import { peticion } from '../api/cliente'

// Google Identity Services: https://developers.google.com/identity/gsi/web
type RespuestaGoogle = { credential?: string }
type Gsi = {
  accounts: {
    id: {
      initialize: (config: { client_id: string, callback: (respuesta: RespuestaGoogle) => void, ux_mode?: 'popup' }) => void
      renderButton: (elemento: HTMLElement, opciones: Record<string, string | number>) => void
    }
  }
}

const URL_GSI = 'https://accounts.google.com/gsi/client'

function cargarGsi(): Promise<Gsi> {
  const existente = (window as unknown as { google?: Gsi }).google
  if (existente?.accounts?.id) return Promise.resolve(existente)
  return new Promise((resolver, rechazar) => {
    const script = document.querySelector<HTMLScriptElement>(`script[src="${URL_GSI}"]`) ?? document.createElement('script')
    script.addEventListener('load', () => resolver((window as unknown as { google: Gsi }).google), { once: true })
    script.addEventListener('error', () => rechazar(new Error('No se pudo cargar Google.')), { once: true })
    if (!script.src) {
      script.src = URL_GSI
      script.async = true
      document.head.appendChild(script)
    }
  })
}

// Se muestra solo si el servidor tiene configurado el Client ID de Google; si no, no ocupa espacio.
export function BotonGoogle({ alRecibir, texto = 'signin_with' }: {
  alRecibir: (credencial: string) => void
  texto?: 'signin_with' | 'signup_with' | 'continue_with'
}) {
  const [clientId, setClientId] = useState<string | null>(null)
  const contenedor = useRef<HTMLDivElement>(null)
  const callback = useRef(alRecibir)
  useEffect(() => { callback.current = alRecibir }, [alRecibir])

  useEffect(() => {
    let activo = true
    peticion<{ client_id: string | null }>('/api/auth/google/config')
      .then((config) => { if (activo) setClientId(config.client_id) })
      .catch(() => undefined)   // sin servidor o sin Google configurado: el botón no se muestra
    return () => { activo = false }
  }, [])

  useEffect(() => {
    if (!clientId) return
    let activo = true
    cargarGsi().then((google) => {
      if (!activo || !contenedor.current) return
      google.accounts.id.initialize({
        client_id: clientId,
        ux_mode: 'popup',
        callback: (respuesta) => { if (respuesta.credential) callback.current(respuesta.credential) },
      })
      google.accounts.id.renderButton(contenedor.current, {
        type: 'standard', theme: 'outline', size: 'large', text: texto, shape: 'rectangular', locale: 'es', width: 300,
      })
    }).catch(() => undefined)
    return () => { activo = false }
  }, [clientId, texto])

  if (!clientId) return null
  return (
    <div className="google-acceso">
      <div className="google-separador" role="separator"><span>o</span></div>
      <div ref={contenedor} className="google-boton" />
    </div>
  )
}
