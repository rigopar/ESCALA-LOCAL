import { useTelegramHabilitado } from '../auth/useTelegram'

// Mismo estilo que el botón de Google. Solo aparece si el servidor tiene Telegram configurado.
export function BotonTelegram({ modo, alCambiar }: {
  modo: 'contrasena' | 'telegram'
  alCambiar: () => void
}) {
  const habilitado = useTelegramHabilitado()
  // Si ya estás en modo Telegram debes poder volver aunque la consulta falle
  if (!habilitado && modo === 'contrasena') return null
  return (
    <button type="button" className="boton-alterno" onClick={alCambiar}>
      {modo === 'contrasena' ? (
        <>
          <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
            <circle cx="12" cy="12" r="12" fill="#229ED9" />
            <path fill="#fff" d="M5.4 11.8l11.4-4.4c.5-.2 1 .1.8.9l-1.9 9c-.1.6-.5.8-1 .5l-2.8-2.1-1.4 1.3c-.2.2-.3.3-.6.3l.2-2.9 5.3-4.8c.2-.2 0-.3-.3-.1l-6.5 4.1-2.8-.9c-.6-.2-.6-.6.1-.9z" />
          </svg>
          <span>Iniciar sesión con Telegram</span>
        </>
      ) : (
        <>
          <span aria-hidden="true">✉</span>
          <span>Usar correo y contraseña</span>
        </>
      )}
    </button>
  )
}
