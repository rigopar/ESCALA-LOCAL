// Pantalla "Mi perfil": foto, nombre, correo, contraseña y eliminación de la cuenta.
// Cada sección es un formulario independiente con sus propios errores y avisos,
// así un error al cambiar la contraseña no borra lo que se escribió en otra sección.
import { useEffect, useRef, useState, type ChangeEvent, type FormEvent } from 'react'
import type { RespuestaLogin, Usuario } from '../api/auth'
import { ErrorApi } from '../api/cliente'
import { useAuth } from '../auth/contexto'
import { useTelegramHabilitado } from '../auth/useTelegram'
import { validarCorreo, validarNuevaContrasena } from '../auth/validacion'
import { Avatar, CampoAcceso, InputContrasena, PageHeading, RequisitosContrasena } from '../componentes/Comunes'

const MAX_BYTES_FOTO = 5 * 1024 * 1024
const TIPOS_FOTO = ['image/jpeg', 'image/png', 'image/webp']
const PALABRA_CONFIRMACION = 'ELIMINAR'
const CONTRASENA_INCORRECTA = 'La contraseña actual no es correcta.'

type Errores = Record<string, string>
type Estado = { enviando: boolean, errores: Errores, aviso: string, error: string }
const ESTADO_INICIAL: Estado = { enviando: false, errores: {}, aviso: '', error: '' }

// Convierte un error del servidor en errores por campo o en un mensaje general
function erroresDelServidor(error: unknown, campos: { contrasena?: string, correo?: string } = {}): Pick<Estado, 'errores' | 'error'> {
  if (!(error instanceof ErrorApi)) return { errores: {}, error: 'Ocurrió un error inesperado. Inténtalo de nuevo.' }
  if (error.estado === 400 && error.message === CONTRASENA_INCORRECTA && campos.contrasena) {
    return { errores: { [campos.contrasena]: error.message }, error: '' }
  }
  if (error.estado === 409 && campos.correo) return { errores: { [campos.correo]: error.message }, error: '' }
  if (error.estado === 422 && error.errores.length) {
    return { errores: Object.fromEntries(error.errores.map((e) => [e.campo, e.mensaje])), error: '' }
  }
  return { errores: {}, error: error.message }
}

function texto(datos: FormData, campo: string) {
  const valor = datos.get(campo)
  return typeof valor === 'string' ? valor : ''
}

function Avisos({ estado }: { estado: Estado }) {
  return (
    <>
      {estado.error && <div className="notice notice--error" role="alert">{estado.error}</div>}
      {estado.aviso && <div className="notice notice--success" role="status">{estado.aviso}</div>}
    </>
  )
}

export function Perfil({ foto, onFoto, totalAnalisis, onCuentaEliminada, onSalir }: {
  foto: string | null
  onFoto: (url: string | null) => void
  totalAnalisis: number
  onCuentaEliminada: () => void
  onSalir: () => void
}) {
  const { usuario, peticionConSesion, actualizarUsuario, renovarSesion } = useAuth()
  const telegramHabilitado = useTelegramHabilitado()
  if (!usuario) return null
  return (
    <>
      <PageHeading title="Mi perfil" subtitle="Administra tus datos de acceso y tu cuenta." />
      <SeccionFoto usuario={usuario} foto={foto} onFoto={onFoto} peticion={peticionConSesion} />
      {/* Dos columnas independientes: una sección corta no deja huecos junto a una larga */}
      <div className="profile-columns">
        <div className="profile-stack">
          <SeccionNombre usuario={usuario} peticion={peticionConSesion} onActualizado={actualizarUsuario} />
          <SeccionContrasena peticion={peticionConSesion} onRenovada={renovarSesion} />
        </div>
        <div className="profile-stack">
          <SeccionCorreo usuario={usuario} peticion={peticionConSesion} onActualizado={actualizarUsuario} />
          {telegramHabilitado && <SeccionTelegram peticion={peticionConSesion} />}
          {telegramHabilitado && <SeccionVerificacionTelegram peticion={peticionConSesion} />}
          <SeccionEliminar totalAnalisis={totalAnalisis} peticion={peticionConSesion} onEliminada={onCuentaEliminada} />
        </div>
      </div>
      <button className="button button--secondary perfil-salir-movil" type="button" onClick={onSalir}>Cerrar sesión</button>
    </>
  )
}

type Peticion = ReturnType<typeof useAuth>['peticionConSesion']
type EstadoTelegram = { vinculado: boolean, verificado: boolean }

function SeccionFoto({ usuario, foto, onFoto, peticion }: {
  usuario: Usuario
  foto: string | null
  onFoto: (url: string | null) => void
  peticion: Peticion
}) {
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)
  const entrada = useRef<HTMLInputElement>(null)
  const miembroDesde = new Date(usuario.fecha_registro).toLocaleDateString('es-MX', { dateStyle: 'long' })

  const elegir = async (evento: ChangeEvent<HTMLInputElement>) => {
    const archivo = evento.target.files?.[0]
    evento.target.value = ''   // permite volver a elegir el mismo archivo
    if (!archivo) return
    if (!TIPOS_FOTO.includes(archivo.type)) {
      setEstado({ ...ESTADO_INICIAL, error: 'La foto debe ser JPG, PNG o WEBP.' })
      return
    }
    if (archivo.size > MAX_BYTES_FOTO) {
      setEstado({ ...ESTADO_INICIAL, error: 'La foto debe pesar como máximo 5 MB.' })
      return
    }
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const datos = new FormData()
      datos.append('foto', archivo)
      const respuesta = await peticion<{ url: string | null }>('/api/perfil/foto', { metodo: 'POST', cuerpo: datos })
      onFoto(respuesta.url)
      setEstado({ ...ESTADO_INICIAL, aviso: 'Foto de perfil actualizada.' })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  const quitar = async () => {
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      await peticion('/api/perfil/foto', { metodo: 'DELETE' })
      onFoto(null)
      setEstado({ ...ESTADO_INICIAL, aviso: 'Quitamos tu foto de perfil.' })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  return (
    <section className="card profile-hero">
      <Avatar nombre={usuario.nombre} foto={foto} className="profile-avatar" />
      <div className="profile-hero__info">
        <h2>{usuario.nombre}</h2>
        <p>{usuario.correo}</p>
        <div className="profile-badges">
          <span className="profile-badge">{usuario.rol === 'administrador' ? 'Administrador' : 'Usuario'}</span>
          <span className={`profile-badge${usuario.verificado ? ' profile-badge--ok' : ' profile-badge--pendiente'}`}>
            {usuario.verificado ? 'Correo verificado' : 'Correo pendiente de verificar'}
          </span>
          <span className="profile-badge profile-badge--suave">Miembro desde {miembroDesde}</span>
        </div>
      </div>
      <div className="profile-hero__acciones">
        <input ref={entrada} type="file" accept={TIPOS_FOTO.join(',')} hidden onChange={(evento) => void elegir(evento)} />
        <button className="button button--secondary" type="button" disabled={estado.enviando} onClick={() => entrada.current?.click()}>
          {estado.enviando ? 'Guardando…' : foto ? 'Cambiar foto' : 'Subir foto'}
        </button>
        {foto && <button className="button button--secondary" type="button" disabled={estado.enviando} onClick={() => void quitar()}>Quitar foto</button>}
        <small className="field-message">JPG, PNG o WEBP, máx. 5 MB. Se recorta en cuadrado.</small>
      </div>
      {(estado.error || estado.aviso) && <div className="profile-hero__avisos"><Avisos estado={estado} /></div>}
    </section>
  )
}

function SeccionNombre({ usuario, peticion, onActualizado }: {
  usuario: Usuario
  peticion: Peticion
  onActualizado: (usuario: Usuario) => void
}) {
  const [nombre, setNombre] = useState(usuario.nombre)
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)
  const limpio = nombre.trim()
  const sinCambios = limpio === usuario.nombre

  const guardar = async (evento: FormEvent) => {
    evento.preventDefault()
    if (!limpio) return setEstado({ ...ESTADO_INICIAL, errores: { nombre: 'Escribe tu nombre completo.' } })
    if (limpio.length > 100) return setEstado({ ...ESTADO_INICIAL, errores: { nombre: 'El nombre puede tener como máximo 100 caracteres.' } })
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const actualizado = await peticion<Usuario>('/api/perfil', { metodo: 'PATCH', cuerpo: { nombre: limpio } })
      onActualizado(actualizado)
      setNombre(actualizado.nombre)
      setEstado({ ...ESTADO_INICIAL, aviso: 'Nombre actualizado.' })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  return (
    <section className="card profile-card">
      <h2>Datos personales</h2>
      <form onSubmit={(evento) => void guardar(evento)} noValidate>
        <Avisos estado={estado} />
        <CampoAcceso etiqueta="Nombre completo" error={estado.errores.nombre} ayuda={`${limpio.length}/100`}>
          <input name="nombre" autoComplete="name" maxLength={100} value={nombre}
            onChange={(evento) => { setNombre(evento.target.value); setEstado(ESTADO_INICIAL) }} />
        </CampoAcceso>
        <button className="button button--primary" type="submit" disabled={estado.enviando || sinCambios}>
          {estado.enviando ? 'Guardando…' : 'Guardar nombre'}
        </button>
      </form>
    </section>
  )
}

function SeccionCorreo({ usuario, peticion, onActualizado }: {
  usuario: Usuario
  peticion: Peticion
  onActualizado: (usuario: Usuario) => void
}) {
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)

  const guardar = async (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault()
    const formulario = evento.currentTarget
    const datos = new FormData(formulario)
    const correo = texto(datos, 'correo').trim().toLowerCase()
    const confirmacion = texto(datos, 'confirmacion').trim().toLowerCase()
    const contrasena = texto(datos, 'contrasena')
    const errores: Errores = {}
    const errorCorreo = validarCorreo(correo)
    if (errorCorreo) errores.correo = errorCorreo
    else if (correo === usuario.correo.toLowerCase()) errores.correo = 'Ese ya es el correo de tu cuenta.'
    if (!errores.correo && confirmacion !== correo) errores.confirmacion = 'Los correos no coinciden.'
    if (!contrasena) errores.contrasena = 'Escribe tu contraseña actual para confirmar.'
    if (Object.keys(errores).length) return setEstado({ ...ESTADO_INICIAL, errores })

    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const respuesta = await peticion<{ detail: string, usuario: Usuario }>('/api/perfil/correo', {
        metodo: 'POST', cuerpo: { correo, contrasena },
      })
      onActualizado(respuesta.usuario)
      formulario.reset()
      setEstado({ ...ESTADO_INICIAL, aviso: respuesta.detail })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error, { contrasena: 'contrasena', correo: 'correo' }) })
    }
  }

  return (
    <section className="card profile-card">
      <h2>Correo electrónico</h2>
      <p className="profile-card__actual">Actual: <strong>{usuario.correo}</strong></p>
      <small className="field-message">¿Creaste tu cuenta con Google? Todavía no tienes contraseña: cierra sesión y usa "¿Olvidaste tu contraseña?" en el acceso para crear una. La necesitarás para cambiar el correo.</small>
      <form onSubmit={(evento) => void guardar(evento)} onInput={() => setEstado((e) => (e.enviando ? e : { ...e, errores: {}, error: '' }))} noValidate>
        <Avisos estado={estado} />
        <CampoAcceso etiqueta="Correo nuevo" error={estado.errores.correo}>
          <input type="email" name="correo" autoComplete="email" maxLength={254} placeholder="nombre@laboratorio.com" />
        </CampoAcceso>
        <CampoAcceso etiqueta="Confirmar correo nuevo" error={estado.errores.confirmacion}>
          <input type="email" name="confirmacion" autoComplete="off" maxLength={254} placeholder="Escríbelo de nuevo" onPaste={(evento) => evento.preventDefault()} />
        </CampoAcceso>
        <CampoAcceso etiqueta="Contraseña actual" error={estado.errores.contrasena}
          ayuda="Si el servidor de correo está activo, tendrás que confirmar el correo nuevo antes de tu próximo inicio de sesión.">
          <InputContrasena name="contrasena" autoComplete="current-password" placeholder="Tu contraseña" />
        </CampoAcceso>
        <button className="button button--primary" type="submit" disabled={estado.enviando}>
          {estado.enviando ? 'Guardando…' : 'Cambiar correo'}
        </button>
      </form>
    </section>
  )
}

function SeccionTelegram({ peticion }: { peticion: Peticion }) {
  const [estadoTelegram, setEstadoTelegram] = useState<EstadoTelegram | null>(null)
  const [url, setUrl] = useState('')
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)

  const consultar = async () => {
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const respuesta = await peticion<EstadoTelegram>('/api/perfil/telegram')
      setEstadoTelegram(respuesta)
      setUrl('')
      setEstado({
        ...ESTADO_INICIAL,
        aviso: respuesta.vinculado ? 'Telegram está vinculado a tu cuenta.' : 'Telegram aún no está vinculado.',
      })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  useEffect(() => {
    let activo = true
    peticion<EstadoTelegram>('/api/perfil/telegram')
      .then((respuesta) => { if (activo) setEstadoTelegram(respuesta) })
      .catch((error: unknown) => {
        if (activo) setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
      })
    return () => { activo = false }
  }, [peticion])

  const crearEnlace = async () => {
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const respuesta = await peticion<{ url: string, detail: string }>('/api/perfil/telegram/vinculo', { metodo: 'POST' })
      setUrl(respuesta.url)
      setEstado({ ...ESTADO_INICIAL, aviso: respuesta.detail })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  return (
    <section className="card profile-card">
      <h2>Telegram</h2>
      <p>
        {estadoTelegram === null
          ? 'Consultando el estado…'
          : estadoTelegram.vinculado
            ? estadoTelegram.verificado ? 'Vinculado y verificado' : 'Vinculado; falta verificar'
            : 'Cuenta no vinculada'}
      </p>
      <Avisos estado={estado} />
      {url ? (
        <a className="button button--primary" href={url} target="_blank" rel="noopener noreferrer">Abrir bot de Telegram</a>
      ) : (
        <button className="button button--primary" type="button" disabled={estado.enviando} onClick={() => void crearEnlace()}>
          {estado.enviando ? 'Preparando enlace…' : estadoTelegram?.vinculado ? 'Vincular otro Telegram' : 'Vincular Telegram'}
        </button>
      )}
      <button className="button button--secondary" type="button" disabled={estado.enviando} onClick={() => void consultar()}>
        Ya inicié el bot; revisar vínculo
      </button>
      <small>El enlace dura 10 minutos. Abre el bot y pulsa Iniciar para completar la vinculación.</small>
    </section>
  )
}

function SeccionVerificacionTelegram({ peticion }: { peticion: Peticion }) {
  const [estadoTelegram, setEstadoTelegram] = useState<EstadoTelegram | null>(null)
  const [challengeId, setChallengeId] = useState<number | null>(null)
  const [codigo, setCodigo] = useState('')
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)

  useEffect(() => {
    let activo = true
    peticion<EstadoTelegram>('/api/perfil/telegram')
      .then((respuesta) => { if (activo) setEstadoTelegram(respuesta) })
      .catch((error: unknown) => {
        if (activo) setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
      })
    return () => { activo = false }
  }, [peticion])

  const actualizarEstado = async () => {
    setEstado((actual) => ({ ...actual, enviando: true, error: '' }))
    try {
      setEstadoTelegram(await peticion<EstadoTelegram>('/api/perfil/telegram'))
      setEstado(ESTADO_INICIAL)
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  const enviarCodigo = async () => {
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const respuesta = await peticion<{ detail: string, challenge_id: number }>('/api/perfil/telegram/verificaciones', {
        metodo: 'POST',
      })
      setChallengeId(respuesta.challenge_id)
      setCodigo('')
      setEstado({ ...ESTADO_INICIAL, aviso: respuesta.detail })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  const confirmar = async (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault()
    if (challengeId === null || !/^\d{6}$/.test(codigo)) {
      setEstado({ ...ESTADO_INICIAL, errores: { codigo: 'Escribe el código de 6 dígitos.' } })
      return
    }
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const actualizado = await peticion<EstadoTelegram>('/api/perfil/telegram/verificaciones/confirmar', {
        metodo: 'POST', cuerpo: { challenge_id: challengeId, codigo },
      })
      setEstadoTelegram(actualizado)
      setChallengeId(null)
      setCodigo('')
      setEstado({ ...ESTADO_INICIAL, aviso: 'Tu cuenta de Telegram quedó verificada.' })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error) })
    }
  }

  return (
    <section className="card profile-card">
      <h2>Verificar cuenta</h2>
      <p className="helper-text">
        Esta verificación confirma el acceso a tu Telegram vinculado. La verificación del correo electrónico se mantiene por separado.
      </p>
      <Avisos estado={estado} />
      {estadoTelegram?.verificado ? (
        <p className="profile-card__actual">Cuenta de Telegram verificada.</p>
      ) : challengeId !== null ? (
        <form onSubmit={(evento) => void confirmar(evento)} noValidate>
          <CampoAcceso etiqueta="Código de Telegram" error={estado.errores.codigo}>
            <input
              name="codigo"
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={codigo}
              onChange={(evento) => setCodigo(evento.target.value.replace(/\D/g, '').slice(0, 6))}
            />
          </CampoAcceso>
          <button className="button button--primary" type="submit" disabled={estado.enviando || codigo.length !== 6}>
            {estado.enviando ? 'Verificando…' : 'Confirmar código'}
          </button>
          <button className="button button--secondary" type="button" disabled={estado.enviando} onClick={() => void enviarCodigo()}>
            Reenviar código
          </button>
        </form>
      ) : (
        <button
          className="button button--primary"
          type="button"
          disabled={estado.enviando || !estadoTelegram?.vinculado}
          onClick={() => void enviarCodigo()}
        >
          {estado.enviando ? 'Enviando…' : 'Enviar código de verificación'}
        </button>
      )}
      {!estadoTelegram?.vinculado && <small>Primero vincula tu cuenta de Telegram.</small>}
      <button className="button button--secondary" type="button" disabled={estado.enviando} onClick={() => void actualizarEstado()}>
        Actualizar estado de Telegram
      </button>
    </section>
  )
}

function SeccionContrasena({ peticion, onRenovada }: {
  peticion: Peticion
  onRenovada: (respuesta: RespuestaLogin) => void
}) {
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)
  const [nueva, setNueva] = useState('')

  const guardar = async (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault()
    const formulario = evento.currentTarget
    const datos = new FormData(formulario)
    const actual = texto(datos, 'actual')
    const contrasena = texto(datos, 'nueva')
    const errores: Errores = {}
    if (!actual) errores.actual = 'Escribe tu contraseña actual.'
    const reglas = validarNuevaContrasena(contrasena, texto(datos, 'confirmacion'))
    if (reglas.contrasena) errores.nueva = reglas.contrasena
    else if (actual && contrasena === actual) errores.nueva = 'La contraseña nueva debe ser distinta de la actual.'
    if (reglas.confirmacion) errores.confirmacion = reglas.confirmacion
    if (Object.keys(errores).length) return setEstado({ ...ESTADO_INICIAL, errores })

    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      const respuesta = await peticion<RespuestaLogin>('/api/perfil/contrasena', {
        metodo: 'POST', cuerpo: { actual, nueva: contrasena },
      })
      onRenovada(respuesta)
      formulario.reset()
      setNueva('')
      setEstado({ ...ESTADO_INICIAL, aviso: 'Contraseña actualizada. Cerramos las sesiones abiertas en otros dispositivos.' })
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error, { contrasena: 'actual' }) })
    }
  }

  return (
    <section className="card profile-card">
      <h2>Contraseña</h2>
      <small className="field-message">¿Creaste tu cuenta con Google? Todavía no tienes contraseña: cierra sesión y usa "¿Olvidaste tu contraseña?" en el acceso para crear una. La necesitarás para cambiarla.</small>
      <form onSubmit={(evento) => void guardar(evento)} onInput={() => setEstado((e) => (e.enviando ? e : { ...e, errores: {}, error: '' }))} noValidate>
        <Avisos estado={estado} />
        <CampoAcceso etiqueta="Contraseña actual" error={estado.errores.actual}>
          <InputContrasena name="actual" autoComplete="current-password" placeholder="Tu contraseña" />
        </CampoAcceso>
        <CampoAcceso etiqueta="Contraseña nueva" error={estado.errores.nueva} ayuda={<RequisitosContrasena contrasena={nueva} />}>
          <InputContrasena name="nueva" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
            onChange={(evento) => setNueva(evento.target.value)} />
        </CampoAcceso>
        <CampoAcceso etiqueta="Confirmar contraseña nueva" error={estado.errores.confirmacion}>
          <InputContrasena name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
        </CampoAcceso>
        <button className="button button--primary" type="submit" disabled={estado.enviando}>
          {estado.enviando ? 'Guardando…' : 'Cambiar contraseña'}
        </button>
      </form>
    </section>
  )
}

function SeccionEliminar({ totalAnalisis, peticion, onEliminada }: {
  totalAnalisis: number
  peticion: Peticion
  onEliminada: () => void
}) {
  const [abierta, setAbierta] = useState(false)
  const [palabra, setPalabra] = useState('')
  const [conservar, setConservar] = useState(false)
  const [estado, setEstado] = useState<Estado>(ESTADO_INICIAL)
  const confirmada = palabra.trim().toUpperCase() === PALABRA_CONFIRMACION

  const cancelar = () => {
    setAbierta(false)
    setPalabra('')
    setConservar(false)
    setEstado(ESTADO_INICIAL)
  }

  const eliminar = async (evento: FormEvent<HTMLFormElement>) => {
    evento.preventDefault()
    const contrasena = texto(new FormData(evento.currentTarget), 'contrasena')
    if (!contrasena) return setEstado({ ...ESTADO_INICIAL, errores: { contrasena: 'Escribe tu contraseña para confirmar.' } })
    if (!confirmada) return setEstado({ ...ESTADO_INICIAL, errores: { palabra: `Escribe ${PALABRA_CONFIRMACION} para confirmar.` } })
    setEstado({ ...ESTADO_INICIAL, enviando: true })
    try {
      await peticion('/api/perfil/eliminar', { metodo: 'POST', cuerpo: { contrasena, conservar_analisis: conservar } })
      onEliminada()
    } catch (error) {
      setEstado({ ...ESTADO_INICIAL, ...erroresDelServidor(error, { contrasena: 'contrasena' }) })
    }
  }

  const analisis = totalAnalisis === 1 ? '1 análisis' : `${totalAnalisis} análisis`
  return (
    <section className="card profile-card profile-card--peligro">
      <h2>Eliminar cuenta</h2>
      <p>
        Se borrarán de forma permanente tu cuenta y tu foto de perfil. Tus {analisis} con sus fotografías se borran también,
        a menos que elijas dejarlos al laboratorio (abajo). Los tratamientos del catálogo se conservan porque los comparten todos los usuarios.
        <strong> Esta acción no se puede deshacer.</strong>
      </p>
      <small className="field-message">¿Creaste tu cuenta con Google? Todavía no tienes contraseña: cierra sesión y usa "¿Olvidaste tu contraseña?" en el acceso para crear una. La necesitarás para eliminar la cuenta.</small>
      {!abierta ? (
        <button className="button button--danger-outline" type="button" onClick={() => setAbierta(true)}>Eliminar mi cuenta…</button>
      ) : (
        <form onSubmit={(evento) => void eliminar(evento)} noValidate>
          <Avisos estado={estado} />
          <CampoAcceso etiqueta="Contraseña" error={estado.errores.contrasena}>
            <InputContrasena name="contrasena" autoComplete="current-password" placeholder="Tu contraseña" />
          </CampoAcceso>
          <label className="check-conservar">
            <input type="checkbox" checked={conservar} onChange={(evento) => setConservar(evento.target.checked)} />
            <span>
              <strong>Dejar mis análisis al laboratorio</strong>
              <small>Se conservan sin tu nombre ni tu correo, y los administradores podrán consultarlos y exportarlos. Si no lo marcas, se borran.</small>
            </span>
          </label>
          <CampoAcceso etiqueta={`Escribe ${PALABRA_CONFIRMACION} para confirmar`} error={estado.errores.palabra}>
            <input name="palabra" autoComplete="off" value={palabra} onChange={(evento) => setPalabra(evento.target.value)} placeholder={PALABRA_CONFIRMACION} />
          </CampoAcceso>
          <div className="profile-card__botones">
            <button className="button button--secondary" type="button" onClick={cancelar} disabled={estado.enviando}>Cancelar</button>
            <button className="button button--danger" type="submit" disabled={estado.enviando || !confirmada}>
              {estado.enviando ? 'Eliminando…' : 'Eliminar definitivamente'}
            </button>
          </div>
        </form>
      )}
    </section>
  )
}
