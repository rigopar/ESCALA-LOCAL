import { useEffect, useState } from 'react'
import { peticion } from '../api/cliente'

// Si el servidor tiene Telegram configurado. Sin configurar (o sin respuesta) las opciones de Telegram no se muestran.
export function useTelegramHabilitado(): boolean {
  const [habilitado, setHabilitado] = useState(false)
  useEffect(() => {
    let activo = true
    peticion<{ habilitado: boolean }>('/api/auth/telegram/config')
      .then((config) => { if (activo) setHabilitado(config.habilitado) })
      .catch(() => undefined)
    return () => { activo = false }
  }, [])
  return habilitado
}
