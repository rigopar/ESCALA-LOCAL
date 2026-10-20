// Validaciones de los formularios de acceso, con los mismos textos del diseño.
// El backend aplica las mismas reglas; esto solo evita una petición que va a fallar.

const PATRON_CORREO = /^[^@\s]+@[^@\s]+\.[^@\s]+$/
export const MIN_CONTRASENA = 8
const MAX_BYTES_CONTRASENA = 72

export const TEXTO_REQUISITOS_CONTRASENA = 'Al menos 8 caracteres, una letra y un número.'

// Para la línea "✓ Al menos 8 caracteres, una letra y un número." debajo del campo
export function requisitosContrasena(contrasena: string) {
  const largo = contrasena.length >= MIN_CONTRASENA
  const letra = /\p{L}/u.test(contrasena)
  const numero = /\d/.test(contrasena)
  return { largo, letra, numero, cumple: largo && letra && numero }
}

export type CamposRegistro = {
  nombre: string
  correo: string
  contrasena: string
  confirmacion: string
}

export type ErroresFormulario<C extends string> = Partial<Record<C, string>>

export function validarCorreo(correo: string): string | undefined {
  if (!correo.trim()) return 'Escribe tu correo electrónico.'
  if (!PATRON_CORREO.test(correo.trim())) return 'Escribe un correo electrónico válido.'
  return undefined
}

export function validarRegistro(campos: CamposRegistro): ErroresFormulario<keyof CamposRegistro> {
  const errores: ErroresFormulario<keyof CamposRegistro> = {}
  if (!campos.nombre.trim()) errores.nombre = 'Escribe tu nombre completo.'
  else if (campos.nombre.trim().length > 100) errores.nombre = 'El nombre puede tener como máximo 100 caracteres.'

  const errorCorreo = validarCorreo(campos.correo)
  if (errorCorreo) errores.correo = errorCorreo

  return { ...errores, ...validarNuevaContrasena(campos.contrasena, campos.confirmacion) }
}

export function validarLogin(correo: string, contrasena: string): ErroresFormulario<'correo' | 'contrasena'> {
  const errores: ErroresFormulario<'correo' | 'contrasena'> = {}
  const errorCorreo = validarCorreo(correo)
  if (errorCorreo) errores.correo = errorCorreo
  if (!contrasena) errores.contrasena = 'Escribe tu contraseña.'
  return errores
}

// Contraseña nueva + confirmación (registro y restablecer contraseña)
export function validarNuevaContrasena(contrasena: string, confirmacion: string): ErroresFormulario<'contrasena' | 'confirmacion'> {
  const errores: ErroresFormulario<'contrasena' | 'confirmacion'> = {}
  if (!requisitosContrasena(contrasena).cumple) errores.contrasena = TEXTO_REQUISITOS_CONTRASENA
  else if (new TextEncoder().encode(contrasena).length > MAX_BYTES_CONTRASENA) {
    errores.contrasena = 'La contraseña es demasiado larga.'
  }
  if (confirmacion !== contrasena) errores.confirmacion = 'Las contraseñas no coinciden. Revisa la confirmación.'
  return errores
}
