// Piezas de interfaz compartidas por varias pantallas (acceso, perfil y el resto de la app).
import { useState, type ChangeEvent, type ReactNode } from 'react'
import { requisitosContrasena } from '../auth/validacion'

function iniciales(nombre: string) {
  return nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((parte) => parte[0].toUpperCase()).join('')
}

// Foto de perfil o, si no tiene, sus iniciales
export function Avatar({ nombre, foto, className = 'avatar' }: { nombre: string, foto?: string | null, className?: string }) {
  const [fallo, setFallo] = useState<string | null>(null)
  const mostrarFoto = Boolean(foto) && fallo !== foto
  return (
    <span className={`${className}${mostrarFoto ? ' avatar--foto' : ''}`} aria-hidden="true">
      {mostrarFoto ? <img src={foto!} alt="" onError={() => setFallo(foto ?? null)} /> : iniciales(nombre)}
    </span>
  )
}

export function CampoAcceso({ etiqueta, error, ayuda, children }: {
  etiqueta: string
  error?: string
  ayuda?: ReactNode
  children: ReactNode
}) {
  return (
    <label className={`form-field${error ? ' form-field--error' : ''}`}>
      {etiqueta}
      {children}
      {error ? <span className="field-message field-message--error">{error}</span>
        : ayuda && <span className="field-message">{ayuda}</span>}
    </label>
  )
}

// Campo de contraseña con botón para mostrar u ocultar lo escrito
export function InputContrasena({ name, autoComplete, placeholder, onChange }: {
  name: string
  autoComplete: string
  placeholder: string
  onChange?: (event: ChangeEvent<HTMLInputElement>) => void
}) {
  const [visible, setVisible] = useState(false)
  return (
    <span className="password-field">
      <input type={visible ? 'text' : 'password'} name={name} autoComplete={autoComplete} placeholder={placeholder} onChange={onChange} />
      <button
        type="button"
        className="password-toggle"
        onClick={() => setVisible((actual) => !actual)}
        aria-label={visible ? 'Ocultar contraseña' : 'Mostrar contraseña'}
        aria-pressed={visible}
      >{visible ? 'Ocultar' : 'Mostrar'}</button>
    </span>
  )
}

// Lista de requisitos que se va marcando mientras se escribe
export function RequisitosContrasena({ contrasena }: { contrasena: string }) {
  return (
    <span className="password-rules">
      {requisitosContrasena(contrasena).lista.map((requisito) => (
        <span key={requisito.texto} className={requisito.ok ? 'password-rule password-rule--ok' : 'password-rule'}>
          {requisito.ok ? '✓' : '•'} {requisito.texto}
        </span>
      ))}
    </span>
  )
}

export function PageHeading({ title, subtitle }: { title: string; subtitle: string }) {
  return <section className="page-heading"><h1>{title}</h1><p className="page-subtitle">{subtitle}</p></section>
}
