import { useMemo, useState, type ChangeEvent, type FormEvent, type ReactNode } from 'react'
import { restablecerContrasena, solicitarRecuperacion } from './api/auth'
import { ErrorApi } from './api/cliente'
import { useAuth } from './auth/contexto'
import {
  requisitosContrasena, TEXTO_REQUISITOS_CONTRASENA, validarCorreo, validarLogin, validarNuevaContrasena,
  validarRegistro,
  type ErroresFormulario,
} from './auth/validacion'
import './App.css'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
const APP_NOW = Date.now()

type Fruto = 'jitomate' | 'aguacate'
type Nivel = 'sano' | 'leve' | 'moderado' | 'severo'
type Vista =
  | 'inicio'
  | 'captura'
  | 'revision'
  | 'procesando'
  | 'resultado'
  | 'guardado'
  | 'historial'
  | 'detalle'
  | 'estadisticas'
  | 'camara-denegada'
  | 'imagen-invalida'
  | 'poca-luz'
  | 'encuadre-incompleto'
  | 'conexion-perdida'
  | 'error-analisis'
  | 'exportacion'
  | 'confirmar-eliminacion'
  | 'inicio-sesion'
  | 'registro'
  | 'recuperar-acceso'
  | 'revisa-correo'
  | 'nueva-contrasena'

type Resultado = {
  porcentaje: number
  nivel: Nivel
  imagen_resaltada: string
  metodo?: 'opencv' | 'yolo-seg'
  area_total_px?: number
  area_danio_px?: number
  fruto?: Fruto
  fecha?: string
}

type Registro = {
  id: string
  fruto: Fruto
  porcentaje: number
  nivel: Nivel
  fecha: string
  imagen?: string
  imagenResaltada?: string
  metodo?: 'opencv' | 'yolo-seg'
  demo?: boolean
  fechaMs?: number
}

const MUESTRAS: Registro[] = [
  { id: 'ESC-20261010-006', fruto: 'jitomate', porcentaje: 12.4, nivel: 'moderado', fecha: '10 oct 2026 · 10:42', fechaMs: Date.UTC(2026, 9, 10, 10, 42), demo: true },
  { id: 'ESC-20261009-005', fruto: 'aguacate', porcentaje: 4.8, nivel: 'sano', fecha: '09 oct 2026 · 16:20', fechaMs: Date.UTC(2026, 9, 9, 16, 20), demo: true },
  { id: 'ESC-20261009-004', fruto: 'jitomate', porcentaje: 8.6, nivel: 'leve', fecha: '09 oct 2026 · 11:05', fechaMs: Date.UTC(2026, 9, 9, 11, 5), demo: true },
  { id: 'ESC-20261008-003', fruto: 'aguacate', porcentaje: 15, nivel: 'moderado', fecha: '08 oct 2026 · 14:30', fechaMs: Date.UTC(2026, 9, 8, 14, 30), demo: true },
  { id: 'ESC-20261008-002', fruto: 'jitomate', porcentaje: 18.6, nivel: 'severo', fecha: '08 oct 2026 · 12:15', fechaMs: Date.UTC(2026, 9, 8, 12, 15), demo: true },
  { id: 'ESC-20261001-001', fruto: 'aguacate', porcentaje: 12.6, nivel: 'moderado', fecha: '01 oct 2026 · 09:20', fechaMs: Date.UTC(2026, 9, 1, 9, 20), demo: true },
]

const NIVEL_TEXTO: Record<Nivel, string> = {
  sano: 'Sano',
  leve: 'Leve',
  moderado: 'Moderado',
  severo: 'Severo',
}

const VISTAS_ACCESO: Vista[] = ['inicio-sesion', 'registro', 'recuperar-acceso', 'revisa-correo', 'nueva-contrasena']

// El enlace del correo de recuperación abre la app con ?restablecer=<token>
const TOKEN_RESTABLECER = new URLSearchParams(window.location.search).get('restablecer')
// Se quita de la barra de direcciones para que no quede en el historial del navegador
if (TOKEN_RESTABLECER) window.history.replaceState(null, '', window.location.pathname)

function iniciales(nombre: string) {
  return nombre.split(/\s+/).filter(Boolean).slice(0, 2).map((parte) => parte[0].toUpperCase()).join('')
}

function mensajeDeError(error: unknown) {
  return error instanceof ErrorApi ? error.message : 'Ocurrió un error inesperado. Inténtalo de nuevo.'
}

// Vercel limita el cuerpo de una petición a 4.5 MB, y una foto de celular suele
// pesar más. La API reduce la imagen a 800 px, así que enviar una copia de 1600 px
// en JPEG no cambia el resultado y evita el error 413.
const LIMITE_ENVIO = 3.5 * 1024 * 1024

async function prepararParaEnvio(archivo: File): Promise<Blob> {
  if (archivo.size <= LIMITE_ENVIO) return archivo
  try {
    const imagen = await createImageBitmap(archivo)
    const escala = Math.min(1, 1600 / Math.max(imagen.width, imagen.height))
    const lienzo = document.createElement('canvas')
    lienzo.width = Math.round(imagen.width * escala)
    lienzo.height = Math.round(imagen.height * escala)
    lienzo.getContext('2d')?.drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
    imagen.close()
    const reducida = await new Promise<Blob | null>((resolve) => lienzo.toBlob(resolve, 'image/jpeg', 0.9))
    return reducida && reducida.size < archivo.size ? reducida : archivo
  } catch {
    return archivo
  }
}

function esNivel(valor: unknown): valor is Nivel {
  return valor === 'sano' || valor === 'leve' || valor === 'moderado' || valor === 'severo'
}

function Fruta({ fruto, src, alt }: { fruto: Fruto; src?: string; alt: string }) {
  return (
    <div className={`fruit-photo fruit-photo--${fruto}`}>
      {src ? <img src={src} alt={alt} /> : <span className="fruit-placeholder" role="img" aria-label={alt}><i aria-hidden="true" /></span>}
    </div>
  )
}

function App() {
  const { estado: estadoSesion, usuario, iniciarSesion, registrar, cerrarSesion } = useAuth()
  const [vistaElegida, setVista] = useState<Vista>(TOKEN_RESTABLECER ? 'nueva-contrasena' : 'inicio')
  // Sin sesión solo se pueden ver las pantallas de acceso
  const vista: Vista = estadoSesion === 'anonimo' && !VISTAS_ACCESO.includes(vistaElegida)
    ? 'inicio-sesion'
    : vistaElegida
  const [errorAcceso, setErrorAcceso] = useState('')
  const [erroresCampo, setErroresCampo] = useState<ErroresFormulario<string>>({})
  const [enviandoAcceso, setEnviandoAcceso] = useState(false)
  const [contrasenaNueva, setContrasenaNueva] = useState('')
  // Aviso verde en la pantalla de inicio de sesión (por ejemplo, tras cambiar la contraseña)
  const [avisoAcceso, setAvisoAcceso] = useState('')
  const [fruto, setFruto] = useState<Fruto>('jitomate')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [vistaPrevia, setVistaPrevia] = useState<string | null>(null)
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [registros, setRegistros] = useState<Registro[]>(MUESTRAS)
  const [registroSeleccionado, setRegistroSeleccionado] = useState<string>(MUESTRAS[0].id)
  const [filtroFruto, setFiltroFruto] = useState<'todos' | Fruto>('todos')
  const [filtroFecha, setFiltroFecha] = useState<'todos' | '7' | '30'>('todos')
  const [paginaHistorial, setPaginaHistorial] = useState(0)
  const [menuAbierto, setMenuAbierto] = useState(false)
  const [cargando, setCargando] = useState(false)
  const [mensajeError, setMensajeError] = useState('')
  const [exportInfo, setExportInfo] = useState<{ nombre: string; cantidad: number } | null>(null)
  const [correoAcceso, setCorreoAcceso] = useState('')

  const registrosFiltrados = useMemo(() => {
    const limite = filtroFecha === 'todos' ? 0 : APP_NOW - Number(filtroFecha) * 24 * 60 * 60 * 1000
    return registros.filter((registro) => (
      (filtroFruto === 'todos' || registro.fruto === filtroFruto)
      && (!limite || !registro.fechaMs || registro.fechaMs >= limite)
    ))
  }, [filtroFecha, filtroFruto, registros])
  const registrosPagina = registrosFiltrados.slice(paginaHistorial * 3, paginaHistorial * 3 + 3)
  const seleccionado = registros.find((registro) => registro.id === registroSeleccionado) ?? registros[0]
  const promedio = registros.length
    ? registros.reduce((total, registro) => total + registro.porcentaje, 0) / registros.length
    : 0

  const elegirArchivo = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    const formatosPermitidos = ['image/jpeg', 'image/png', 'image/webp']
    if (file.size > 10 * 1024 * 1024 || !formatosPermitidos.includes(file.type)) {
      setArchivo(null)
      setVistaPrevia(null)
      setMensajeError(file.size > 10 * 1024 * 1024
        ? 'El archivo supera el límite de 10 MB.'
        : 'Selecciona una imagen JPG, PNG o WEBP válida.')
      setVista('imagen-invalida')
      return
    }
    setArchivo(file)
    const reader = new FileReader()
    reader.onload = () => {
      if (typeof reader.result === 'string') setVistaPrevia(reader.result)
    }
    reader.onerror = () => {
      setArchivo(null)
      setVistaPrevia(null)
      setMensajeError('No se pudo leer el archivo seleccionado.')
      setVista('imagen-invalida')
    }
    reader.readAsDataURL(file)
    setResultado(null)
    setMensajeError('')
    setVista('revision')
  }

  const analizar = async () => {
    if (!archivo) {
      setMensajeError('Toma una fotografía o importa una imagen para continuar.')
      return
    }
    setCargando(true)
    setMensajeError('')
    setVista('procesando')

    const imagenEnvio = await prepararParaEnvio(archivo)
    const datos = new FormData()
    datos.append('fruto', fruto)
    datos.append('imagen', imagenEnvio, imagenEnvio === archivo ? archivo.name : 'foto.jpg')

    try {
      const response = await fetch(`${API_URL}/api/analizar`, { method: 'POST', body: datos })
      const body = await response.json() as Record<string, unknown>
      if (!response.ok) {
        const detail = typeof body.detail === 'string' ? body.detail : 'No se pudo completar el análisis.'
        setMensajeError(detail)
        const detalle = detail.toLowerCase()
        setVista(
          detalle.includes('oscura') || detalle.includes('iluminación')
            ? 'poca-luz'
            : detalle.includes('no se detectó ningún fruto') || detalle.includes('acerque')
              ? 'encuadre-incompleto'
              : detail.includes('formato no válido') || response.status === 413
                ? 'imagen-invalida'
                : 'error-analisis',
        )
        return
      }
      if (
        typeof body.porcentaje !== 'number'
        || !esNivel(body.nivel)
        || typeof body.imagen_resaltada !== 'string'
      ) {
        throw new Error('El servidor devolvió un resultado incompleto.')
      }
      const nuevoResultado: Resultado = {
        porcentaje: body.porcentaje,
        nivel: body.nivel,
        imagen_resaltada: body.imagen_resaltada,
        metodo: body.metodo === 'yolo-seg' ? 'yolo-seg' : 'opencv',
        fecha: new Date().toLocaleString('es-MX'),
      }
      if (typeof body.area_total_px === 'number') nuevoResultado.area_total_px = body.area_total_px
      if (typeof body.area_danio_px === 'number') nuevoResultado.area_danio_px = body.area_danio_px
      setResultado(nuevoResultado)
      setVista('resultado')
    } catch (error) {
      setMensajeError(error instanceof TypeError
        ? 'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.'
        : error instanceof Error ? error.message : 'Ocurrió un error inesperado al analizar la imagen.')
      setVista(error instanceof TypeError ? 'conexion-perdida' : 'error-analisis')
    } finally {
      setCargando(false)
    }
  }

  const guardarAnalisis = () => {
    if (!resultado || !vistaPrevia) return
    const id = `ESC-${new Date().toISOString().replace(/\D/g, '').slice(0, 12)}`
    setRegistros((actuales) => [{
      id,
      fruto,
      porcentaje: resultado.porcentaje,
      nivel: resultado.nivel,
      fecha: new Date().toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }),
      fechaMs: Date.now(),
      imagen: vistaPrevia,
      imagenResaltada: resultado.imagen_resaltada,
      metodo: resultado.metodo,
    }, ...actuales])
    setRegistroSeleccionado(id)
    setVista('guardado')
  }

  const exportar = () => {
    const escapar = (valor: string) => `"${valor.replaceAll('"', '""')}"`
    const filas = [
      ['ID', 'Fruto', 'Porcentaje de daño', 'Nivel', 'Fecha'],
      ...registrosFiltrados.map((registro) => [
        registro.id,
        registro.fruto,
        `${registro.porcentaje.toFixed(1)}%`,
        NIVEL_TEXTO[registro.nivel],
        registro.fecha,
      ]),
    ]
    const csv = `\uFEFF${filas.map((fila) => fila.map((celda) => escapar(String(celda))).join(',')).join('\r\n')}`
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
    const enlace = document.createElement('a')
    enlace.href = url
    enlace.download = 'escala-historial.csv'
    enlace.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    setExportInfo({ nombre: `escala_${new Date().toISOString().slice(0, 10)}.csv`, cantidad: registrosFiltrados.length })
    setVista('exportacion')
  }

  const iniciarAnalisis = () => {
    setArchivo(null)
    setVistaPrevia(null)
    setResultado(null)
    setMensajeError('')
    setVista('captura')
    setMenuAbierto(false)
  }

  const repetirCaptura = () => {
    setArchivo(null)
    setVistaPrevia(null)
    setResultado(null)
    setMensajeError('')
    setVista('captura')
  }

  const irARegistro = (registro: Registro) => {
    setRegistroSeleccionado(registro.id)
    setVista('detalle')
  }

  const irA = (destino: Vista) => {
    setVista(destino)
    setMenuAbierto(false)
    setErrorAcceso('')
    setErroresCampo({})
    setContrasenaNueva('')
    setAvisoAcceso('')
  }

  const salir = () => {
    cerrarSesion()
    irA('inicio-sesion')
  }

  const eliminarRegistro = () => {
    if (!seleccionado) return
    setRegistros((actuales) => actuales.filter((registro) => registro.id !== seleccionado.id))
    setVista('historial')
  }

  // Envía un formulario de acceso: valida, llama a la API y muestra el error que devuelva
  const enviarAcceso = async (
    errores: ErroresFormulario<string>,
    accion: () => Promise<unknown>,
    alTerminar: () => void = () => irA('inicio'),
  ) => {
    setErroresCampo(errores)
    setErrorAcceso('')
    if (Object.keys(errores).length > 0) return
    setEnviandoAcceso(true)
    try {
      await accion()
      alTerminar()
    } catch (error) {
      setErrorAcceso(mensajeDeError(error))
      // Errores 422 del backend: se marcan en su campo
      if (error instanceof ErrorApi && error.errores.length > 0) {
        setErroresCampo(Object.fromEntries(error.errores.map((e) => [e.campo, e.mensaje])))
      }
    } finally {
      setEnviandoAcceso(false)
    }
  }

  // Al editar un campo se quita su mensaje de error (los inputs se llaman igual que los campos)
  const limpiarErrorCampo = (event: FormEvent<HTMLFormElement>) => {
    const { name } = event.target as HTMLInputElement
    if (erroresCampo[name]) setErroresCampo(({ [name]: _quitado, ...resto }) => resto)
  }

  const confirmarLogin = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    const correo = String(datos.get('correo') ?? '')
    const contrasena = String(datos.get('contrasena') ?? '')
    void enviarAcceso(validarLogin(correo, contrasena), () => iniciarSesion(correo, contrasena))
  }

  const confirmarRegistro = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    const campos = {
      nombre: String(datos.get('nombre') ?? ''),
      correo: String(datos.get('correo') ?? ''),
      contrasena: String(datos.get('contrasena') ?? ''),
      confirmacion: String(datos.get('confirmacion') ?? ''),
    }
    void enviarAcceso(validarRegistro(campos), () => registrar(campos))
  }

  const confirmarRecuperacion = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const correo = String(new FormData(event.currentTarget).get('correo') ?? '').trim()
    const errorCorreo = validarCorreo(correo)
    void enviarAcceso(errorCorreo ? { correo: errorCorreo } : {}, () => solicitarRecuperacion(correo), () => {
      irA('revisa-correo')
      setCorreoAcceso(correo)
    })
  }

  const confirmarNuevaContrasena = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    const contrasena = String(datos.get('contrasena') ?? '')
    const confirmacion = String(datos.get('confirmacion') ?? '')
    void enviarAcceso(
      validarNuevaContrasena(contrasena, confirmacion),
      () => restablecerContrasena(TOKEN_RESTABLECER ?? '', contrasena),
      () => {
        cerrarSesion()   // si había una sesión abierta, el servidor ya la invalidó
        irA('inicio-sesion')
        setAvisoAcceso('Tu contraseña se actualizó. Inicia sesión con la nueva.')
      },
    )
  }

  const esAcceso = vista === 'inicio-sesion'
    || vista === 'registro'
    || vista === 'recuperar-acceso'
    || vista === 'revisa-correo'
    || vista === 'nueva-contrasena'

  return (
    <main className={`app-shell${esAcceso ? ' app-shell--auth' : ''}`}>
      {!esAcceso && (
        <aside className="sidebar">
          <button className="brand" onClick={() => irA('inicio')} aria-label="Ir al inicio">
            <span className="brand-mark" aria-hidden="true">e</span>
            <span>escala</span>
          </button>
          <p className="sidebar-caption">LABORATORIO / ESCALA</p>
          <nav className="sidebar-nav" aria-label="Navegación principal">
            <button className={vista === 'inicio' ? 'active' : ''} onClick={() => irA('inicio')}><span aria-hidden="true">⌂</span>Inicio</button>
            <button className="sidebar-primary" onClick={iniciarAnalisis}><span aria-hidden="true">＋</span>Nuevo análisis</button>
            <button className={vista === 'historial' || vista === 'detalle' || vista === 'exportacion' ? 'active' : ''} onClick={() => irA('historial')}><span aria-hidden="true">▤</span>Historial</button>
            <button className={vista === 'estadisticas' ? 'active' : ''} onClick={() => irA('estadisticas')}><span aria-hidden="true">▥</span>Estadísticas</button>
          </nav>
          <div className="sidebar-profile">
            <span className="avatar">{iniciales(usuario?.nombre ?? '')}</span>
            <span><strong>{usuario?.nombre}</strong><small>{usuario?.correo}</small></span>
            <button onClick={salir} aria-label="Cerrar sesión" title="Cerrar sesión">⏻</button>
          </div>
        </aside>
      )}

      <section className="workspace">
        {!esAcceso && (
          <header className="topbar">
            <button className="mobile-brand" onClick={() => irA('inicio')} aria-label="Ir al inicio">
              <span className="brand-mark" aria-hidden="true">e</span>
              <span>escala</span>
            </button>
            <div className="breadcrumbs"><span>Laboratorio</span><span aria-hidden="true">/</span><strong>Supervisión y calidad</strong></div>
            <div className="header-actions">
              <span className="demo-badge">DEMO</span>
              <button className="account-trigger" onClick={() => setMenuAbierto((abierto) => !abierto)} aria-label={`Cuenta de ${usuario?.nombre ?? ''}`} title={usuario?.correo}>{iniciales(usuario?.nombre ?? '')}</button>
              <button className="menu-trigger" onClick={() => setMenuAbierto((abierto) => !abierto)} aria-expanded={menuAbierto}>
                Menú <span aria-hidden="true">☰</span>
              </button>
            </div>
            {menuAbierto && (
              <nav className="menu-popover" aria-label="Navegación principal">
                <button onClick={() => irA('inicio')}>Inicio</button>
                <button onClick={() => irA('historial')}>Historial de análisis</button>
                <button onClick={() => irA('estadisticas')}>Estadísticas</button>
                <button onClick={iniciarAnalisis}>Nuevo análisis</button>
                <button onClick={salir}>Cerrar sesión</button>
              </nav>
            )}
          </header>
        )}

      <div className={`page-content page-content--${vista}`}>
      {vista === 'inicio-sesion' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><span className="brand-mark" aria-hidden="true">e</span><span>escala</span></button>
          <p className="eyebrow">LABORATORIO / ESCALA</p>
          <PageHeading title="Inicia sesión" subtitle="Accede a tu laboratorio para continuar." />
          <form onSubmit={confirmarLogin} onInput={limpiarErrorCampo} noValidate>
            {avisoAcceso && !errorAcceso && <div className="notice notice--success" role="status">{avisoAcceso}</div>}
            {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
            <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
              <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" />
            </CampoAcceso>
            <CampoAcceso etiqueta="Contraseña" error={erroresCampo.contrasena}>
              <input type="password" name="contrasena" autoComplete="current-password" placeholder="Tu contraseña" />
            </CampoAcceso>
            <button className="text-button auth-link" type="button" onClick={() => irA('recuperar-acceso')}>¿Olvidaste tu contraseña?</button>
            <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
              {enviandoAcceso ? 'Iniciando sesión…' : 'Iniciar sesión'}
            </button>
          </form>
          <p className="auth-switch">¿Aún no tienes cuenta? <button className="text-button" onClick={() => irA('registro')}>Crear cuenta</button></p>
          <small>Tu sesión se mantiene en este navegador hasta que la cierres o expire.</small>
        </section>
      )}

      {vista === 'registro' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><span className="brand-mark" aria-hidden="true">e</span><span>escala</span></button>
          <p className="eyebrow">LABORATORIO / ESCALA</p>
          <PageHeading title="Crea tu cuenta" subtitle="Registra tu acceso al laboratorio." />
          <form onSubmit={confirmarRegistro} onInput={limpiarErrorCampo} noValidate>
            {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
            <CampoAcceso etiqueta="Nombre completo" error={erroresCampo.nombre}>
              <input name="nombre" autoComplete="name" placeholder="Tu nombre" />
            </CampoAcceso>
            <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
              <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" />
            </CampoAcceso>
            <CampoAcceso
              etiqueta="Contraseña"
              error={erroresCampo.contrasena}
              ayuda={`${requisitosContrasena(contrasenaNueva).cumple ? '✓' : '•'} ${TEXTO_REQUISITOS_CONTRASENA}`}
            >
              <input type="password" name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
                onChange={(event) => setContrasenaNueva(event.target.value)} />
            </CampoAcceso>
            <CampoAcceso etiqueta="Confirmar contraseña" error={erroresCampo.confirmacion}>
              <input type="password" name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
            </CampoAcceso>
            <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
              {enviandoAcceso ? 'Creando cuenta…' : 'Crear cuenta'}
            </button>
          </form>
          <p className="auth-switch">¿Ya tienes cuenta? <button className="text-button" onClick={() => irA('inicio-sesion')}>Iniciar sesión</button></p>
          <small>Tu cuenta se guarda en la base de datos de Escala; la contraseña se almacena cifrada.</small>
        </section>
      )}

      {vista === 'recuperar-acceso' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><span className="brand-mark" aria-hidden="true">e</span><span>escala</span></button>
          <p className="eyebrow">LABORATORIO / ESCALA</p>
          <PageHeading title="Recupera tu acceso" subtitle="Te enviaremos instrucciones para restablecer tu contraseña." />
          <form onSubmit={confirmarRecuperacion} onInput={limpiarErrorCampo} noValidate>
            {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
            <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
              <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" defaultValue={correoAcceso} />
            </CampoAcceso>
            <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
              {enviandoAcceso ? 'Enviando…' : 'Enviar instrucciones'}
            </button>
          </form>
          <button className="text-button auth-link" onClick={() => irA('inicio-sesion')}>Volver a iniciar sesión</button>
          <small>Por seguridad, la respuesta será la misma exista o no una cuenta con este correo.</small>
        </section>
      )}

      {vista === 'revisa-correo' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><span className="brand-mark" aria-hidden="true">e</span><span>escala</span></button>
          <div className="auth-success-icon" aria-hidden="true">✓</div>
          <PageHeading title="Revisa tu correo" subtitle="Solicitud de recuperación recibida." />
          <div className="notice notice--success" role="status">
            Si existe una cuenta con {correoAcceso || 'ese correo'}, recibirás un enlace para elegir una nueva contraseña.
          </div>
          <p className="helper-text">El enlace vence en 30 minutos y solo sirve una vez. Revisa también la carpeta de correo no deseado.</p>
          <button className="button button--primary" onClick={() => irA('inicio-sesion')}>Volver al inicio de sesión</button>
          <button className="button button--secondary" onClick={() => { setCorreoAcceso(''); irA('recuperar-acceso') }}>Usar otro correo</button>
        </section>
      )}

      {vista === 'nueva-contrasena' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><span className="brand-mark" aria-hidden="true">e</span><span>escala</span></button>
          <p className="eyebrow">LABORATORIO / ESCALA</p>
          <PageHeading title="Elige una nueva contraseña" subtitle="Escríbela dos veces para confirmarla." />
          {TOKEN_RESTABLECER ? (
            <form onSubmit={confirmarNuevaContrasena} onInput={limpiarErrorCampo} noValidate>
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              <CampoAcceso
                etiqueta="Nueva contraseña"
                error={erroresCampo.contrasena}
                ayuda={`${requisitosContrasena(contrasenaNueva).cumple ? '✓' : '•'} ${TEXTO_REQUISITOS_CONTRASENA}`}
              >
                <input type="password" name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
                  onChange={(event) => setContrasenaNueva(event.target.value)} />
              </CampoAcceso>
              <CampoAcceso etiqueta="Confirmar contraseña" error={erroresCampo.confirmacion}>
                <input type="password" name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
              </CampoAcceso>
              <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                {enviandoAcceso ? 'Guardando…' : 'Guardar contraseña'}
              </button>
            </form>
          ) : (
            <div className="notice notice--error" role="alert">El enlace no es válido. Solicita uno nuevo.</div>
          )}
          <button className="text-button auth-link" onClick={() => irA('recuperar-acceso')}>Solicitar otro enlace</button>
        </section>
      )}

      {vista === 'inicio' && (
        <>
          <section className="page-heading home-heading">
            <h1>Hola, {usuario?.nombre.split(' ')[0]}</h1>
            <p>Tu laboratorio, listo para la siguiente muestra.</p>
            <p className="eyebrow">Datos de demostración</p>
          </section>
          <section className="card callout home-callout">
            <h2>Una fotografía. Un nuevo análisis.</h2>
            <p>Captura un fruto y revisa sus daños superficiales.</p>
            <button className="button button--primary" onClick={iniciarAnalisis}>＋ Nuevo análisis</button>
          </section>
          <section className="metric-grid home-metrics">
            <article className="card metric-card">
              <span>Total de frutos analizados</span>
              <strong>{registros.length}</strong>
              <small>{registros.filter((registro) => registro.fruto === 'jitomate').length} jitomates · {registros.filter((registro) => registro.fruto === 'aguacate').length} aguacates · Demo</small>
            </article>
            <article className="card metric-card">
              <span>Promedio de daño superficial</span>
              <strong>{promedio.toFixed(1)} %</strong>
              <small>Sobre superficie visible estimada · Demo</small>
            </article>
          </section>
          <div className="action-stack home-actions">
            <button className="button button--secondary" onClick={() => irA('historial')}>Consultar historial</button>
            <button className="button button--secondary" onClick={() => irA('estadisticas')}>Ver estadísticas</button>
          </div>
          <section className="section-block home-recent">
            <h2 className="section-title">Muestras recientes</h2>
            {registros.slice(0, 2).map((registro) => (
              <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} />
            ))}
          </section>
          <section className="card last-analysis home-last-analysis">
            <h2>Últimos análisis</h2>
            {registros.slice(0, 3).map((registro) => <p key={registro.id}>{registro.id} · {registro.fruto} · {registro.porcentaje.toFixed(1)} %</p>)}
          </section>
        </>
      )}

      {vista === 'captura' && (
        <>
          <PageHeading title="Captura de muestra" subtitle="Paso 1 de 3 · Prepara el fruto antes de continuar. · Datos de demostración" />
          <FruitSelector fruto={fruto} setFruto={setFruto} />
          <section className="card camera-card">
            <h2>Prepara el encuadre</h2>
            <div className="capture-frame"><Fruta fruto={fruto} alt="Guía visual para centrar el fruto" /></div>
            <p>El fruto completo debe quedar dentro del marco.</p>
            {vistaPrevia && <p className="selected-file">Imagen seleccionada: {archivo?.name}</p>}
            <label className="button button--primary">
              Capturar fotografía
              <input hidden type="file" accept="image/*" capture="environment" onChange={elegirArchivo} />
            </label>
            <label className="button button--secondary">
              Importar imagen
              <input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={elegirArchivo} />
            </label>
          </section>
          <section className="card prep-card">
            <h2>Prepara la captura</h2>
            <p className="eyebrow">Guía de preparación</p>
            <h3>Distancia aproximada: 30 cm</h3>
            <p>Coloca el fruto centrado sobre un fondo liso y neutro. Mantén la cámara perpendicular a la superficie.</p>
            <h3>Iluminación uniforme</h3>
            <p>Evita sombras, reflejos y luz directa. El fruto debe ocupar la mayor parte del marco, sin quedar recortado.</p>
            <button className="text-button" onClick={() => irA('camara-denegada')}>¿Problemas con la cámara?</button>
          </section>
        </>
      )}

      {vista === 'revision' && vistaPrevia && (
        <>
          <PageHeading title="Revisión de fotografía" subtitle="Paso 2 de 3 · Confirma que la muestra esté lista para analizar." />
          <section className="card review-card">
            <div className="review-heading"><div><p className="eyebrow">MUESTRA SELECCIONADA</p><h2>{fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'}</h2></div><span className="status-pill">Lista para revisar</span></div>
            <Fruta fruto={fruto} src={vistaPrevia} alt="Fotografía seleccionada para revisión" />
            <p className="selected-file">{archivo?.name}</p>
          </section>
          <section className="card">
            <h2>Antes de continuar</h2>
            <ul className="check-list"><li>El fruto aparece completo y centrado.</li><li>La superficie tiene iluminación uniforme.</li><li>La imagen está enfocada y sin reflejos.</li></ul>
          </section>
          <div className="review-actions">
            <button className="button button--secondary" onClick={repetirCaptura}>Repetir captura</button>
            <button className="button button--primary" disabled={cargando} onClick={analizar}>Analizar fotografía</button>
          </div>
        </>
      )}

      {vista === 'procesando' && (
        <>
          <PageHeading title="Procesando fotografía" subtitle="Paso 3 de 3 · Tu muestra permanece visible. · Datos de demostración" />
          <section className="card">
            <h2>Fotografía de la muestra</h2>
            <Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía que se está analizando" />
            <p>{fruto} · Fotografía seleccionada para análisis</p>
          </section>
          <section className="card progress-card">
            <h2>Análisis en curso</h2>
            <div className="notice notice--success"><strong>◌ Procesando la imagen</strong><br />Estamos preparando la segmentación de la superficie visible. La duración puede variar.</div>
            <div className="progress-track"><span /></div>
            <p>Espera en esta pantalla o cancela para volver a la revisión de fotografía.</p>
            <small>Estado de carga ilustrativo. No representa un análisis científico en ejecución.</small>
            <button className="button button--secondary" onClick={() => irA('revision')}>Cancelar y volver a revisión</button>
          </section>
        </>
      )}

      {vista === 'resultado' && resultado && vistaPrevia && (
        <>
          <PageHeading title="Resultado del análisis" subtitle="Revisa la estimación antes de guardar la muestra. · Datos de demostración" />
          <section className="card result-images">
            <h2>{fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · Análisis de superficie</h2>
            <small>{resultado.fecha ?? 'Datos de demostración'} · Datos de demostración</small>
            <h3 className="image-label">Fotografía original</h3>
            <Fruta fruto={fruto} src={vistaPrevia} alt="Fotografía original del fruto" />
            <h3 className="image-label">Imagen procesada</h3>
            <Fruta fruto={fruto} src={resultado.imagen_resaltada} alt="Fruto con las zonas de daño detectadas resaltadas" />
            <small>Las zonas rojas indican daño superficial ilustrativo. El resto del fruto: superficie sin daño marcado. Fondo: excluido.</small>
          </section>
          <section className="card result-metric">
            <span>Daño sobre superficie visible · {resultado.metodo === 'yolo-seg' ? 'YOLO-seg' : 'OpenCV heurístico'}</span>
            <strong>{resultado.porcentaje.toFixed(1)} %</strong>
            <div className="result-bar"><span style={{ width: `${Math.min(resultado.porcentaje, 100)}%` }} /></div>
            <small>Proporción ilustrativa · No validada científicamente</small>
          </section>
          <section className="card">
            <strong>● {NIVEL_TEXTO[resultado.nivel]} · Nivel ilustrativo</strong>
            <div className="level-list"><span>○ Leve</span><span>● Moderado</span><span>◆ Severo</span></div>
            <small>Clasificación visual de demostración. Umbrales pendientes de definición y validación por el laboratorio.</small>
          </section>
          <section className="card">
            <h2>Áreas físicas</h2>
            <p>Área total: No disponible</p>
            <p>Área dañada: No disponible</p>
            <small>No hay calibración de escala. No se reportan valores en cm².</small>
          </section>
          <button className="button button--primary button--wide" onClick={guardarAnalisis}>Guardar análisis</button>
          <button className="button button--secondary button--wide" onClick={iniciarAnalisis}>Nuevo análisis</button>
          <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Volver al historial</button>
        </>
      )}

      {vista === 'guardado' && seleccionado && (
        <>
          <PageHeading title="Análisis guardado" subtitle="La muestra se agregó al historial de tu laboratorio." />
          <section className="card saved-card">
            <div className="auth-success-icon" aria-hidden="true">✓</div>
            <h2>Guardado correcto</h2>
            <p>El registro {seleccionado.id} está disponible en tu historial.</p>
            <ResultMetric registro={seleccionado} />
          </section>
          <button className="button button--primary button--wide" onClick={() => irARegistro(seleccionado)}>Ver detalle del análisis</button>
          <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Volver al historial</button>
          <button className="button button--secondary button--wide" onClick={iniciarAnalisis}>Nuevo análisis</button>
        </>
      )}

      {vista === 'historial' && (
        <>
          <PageHeading title={registrosFiltrados.length ? 'Historial de análisis' : 'Historial vacío'} subtitle="Consulta y compara cada muestra de tu laboratorio. · Datos de demostración" />
          <section className="card filter-card">
            <label>Fecha <select value={filtroFecha} onChange={(e) => { setFiltroFecha(e.target.value as 'todos' | '7' | '30'); setPaginaHistorial(0) }} aria-label="Filtrar por fecha"><option value="todos">Todas las fechas</option><option value="7">Últimos 7 días</option><option value="30">Últimos 30 días</option></select></label>
            <label>Fruto <select value={filtroFruto} onChange={(e) => { setFiltroFruto(e.target.value as 'todos' | Fruto); setPaginaHistorial(0) }} aria-label="Filtrar por fruto"><option value="todos">Todos los frutos</option><option value="jitomate">Jitomate</option><option value="aguacate">Aguacate</option></select></label>
            <button className="button button--primary" onClick={iniciarAnalisis}>Nuevo análisis</button>
            <button className="button button--secondary" onClick={exportar}>Exportar CSV</button>
          </section>
          <small className="helper-text">Niveles ilustrativos; umbrales pendientes de validación por laboratorio.</small>
          {registrosFiltrados.length ? (
            <section className="record-list">
              {registrosPagina.map((registro) => <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} />)}
              <small>{paginaHistorial * 3 + 1}–{Math.min((paginaHistorial + 1) * 3, registrosFiltrados.length)} de {registrosFiltrados.length} muestras · Hora local</small>
              {registrosFiltrados.length > (paginaHistorial + 1) * 3 && <button className="button button--secondary" onClick={() => setPaginaHistorial((pagina) => pagina + 1)}>Siguiente página</button>}
              {paginaHistorial > 0 && <button className="button button--secondary" onClick={() => setPaginaHistorial((pagina) => pagina - 1)}>Página anterior</button>}
            </section>
          ) : (
            <section className="card empty-card">
              <h2>Tu primera muestra empieza aquí</h2>
              <p>◉ Sin registros · Escenario demo</p>
              <p>Aún no hay análisis guardados en este escenario. Captura una fotografía de jitomate o aguacate para iniciar tu historial.</p>
              <button className="button button--primary" onClick={iniciarAnalisis}>Nuevo análisis</button>
            </section>
          )}
        </>
      )}

      {vista === 'detalle' && seleccionado && (
        <>
          <PageHeading title="Detalle de registro" subtitle={`Muestra ${seleccionado.id} · Registro de demostración. · Datos de demostración`} />
          <section className="card detail-images">
            <h2>{seleccionado.fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · Análisis de superficie</h2>
            <small>Muestra {seleccionado.id} · {seleccionado.fecha}</small>
            <small>Método: {seleccionado.metodo === 'yolo-seg' ? 'YOLO-seg' : seleccionado.metodo === 'opencv' ? 'OpenCV heurístico' : 'Dato de demostración'}</small>
            <h3 className="image-label">Fotografía original</h3>
            <Fruta fruto={seleccionado.fruto} src={seleccionado.imagen} alt="Fotografía original de la muestra" />
            <h3 className="image-label">Imagen procesada</h3>
            <Fruta fruto={seleccionado.fruto} src={seleccionado.imagenResaltada} alt="Imagen procesada de la muestra" />
            <small>Las zonas rojas indican daño superficial ilustrativo. Fondo: excluido.</small>
          </section>
          <ResultMetric registro={seleccionado} />
          <section className="card"><h2>Áreas físicas</h2><p>Área total: No disponible</p><p>Área dañada: No disponible</p><small>No hay calibración de escala.</small></section>
          <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Volver al historial</button>
          <button className="button button--primary button--wide" onClick={iniciarAnalisis}>Nuevo análisis</button>
          <button className="button button--danger button--wide" onClick={() => irA('confirmar-eliminacion')}>Eliminar registro</button>
        </>
      )}

      {vista === 'confirmar-eliminacion' && seleccionado && (
        <section className="card confirmation-card">
          <span className="confirmation-icon" aria-hidden="true">!</span>
          <PageHeading title="¿Eliminar este registro?" subtitle={`Se eliminará la muestra ${seleccionado.id} del historial de demostración.`} />
          <p>Esta acción no se puede deshacer.</p>
          <button className="button button--danger" onClick={eliminarRegistro}>Eliminar registro</button>
          <button className="button button--secondary" onClick={() => irA('detalle')}>Cancelar</button>
        </section>
      )}

      {vista === 'estadisticas' && (
        <>
          <PageHeading title="Estadísticas" subtitle="Resumen de las muestras del escenario de demostración." />
          <section className="metric-grid">
            <article className="card metric-card"><span>Muestras analizadas</span><strong>{registros.length + 3}</strong><small>Datos de demo</small></article>
            <article className="card metric-card"><span>Promedio de daño</span><strong>{promedio.toFixed(1)} %</strong><small>Estimación superficial</small></article>
          </section>
          <section className="card">
            <h2>Daño por fruto</h2>
            {(['jitomate', 'aguacate'] as Fruto[]).map((tipo) => {
              const cantidad = registros.filter((registro) => registro.fruto === tipo).length
              return <div className="stat-row" key={tipo}><span>{tipo === 'jitomate' ? '🍅 Jitomate' : '🥑 Aguacate'}</span><strong>{cantidad} muestras</strong><div className="result-bar"><span style={{ width: `${Math.max(12, 100 * cantidad / Math.max(registros.length, 1))}%` }} /></div></div>
            })}
          </section>
          <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Consultar historial</button>
        </>
      )}

      {vista === 'camara-denegada' && (
        <>
          <PageHeading title="Cámara denegada" subtitle={`Captura de muestra · Paso 1 de 3 · ${fruto} seleccionado. · Datos de demostración`} />
          <FruitSelector fruto={fruto} setFruto={setFruto} />
          <section className="card camera-card">
            <h2>Vista de cámara</h2>
            <div className="camera-unavailable"><span>⊘</span><strong>Cámara sin permiso</strong><small>No hay una vista previa disponible.</small></div>
            <label className="button button--secondary">Importar imagen<input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={elegirArchivo} /></label>
          </section>
          <section className="card">
            <h2>Habilita el acceso</h2>
            <div className="notice notice--warning"><strong>Permiso de cámara denegado</strong><br />Permite el uso de la cámara desde los permisos del navegador y vuelve a intentarlo. También puedes importar una fotografía.</div>
            <p>Después de habilitarla: coloca el fruto completo a unos 30 cm, centrado y con iluminación uniforme.</p>
            <button className="button button--primary" onClick={() => irA('captura')}>Revisar permisos de cámara</button>
            <button className="button button--secondary" onClick={() => irA('captura')}>Reintentar</button>
            <button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'imagen-invalida' && (
        <>
          <PageHeading title="Imagen inválida" subtitle={`Importación de fotografía · ${fruto} seleccionado. · Datos de demostración`} />
          <section className="card">
            <h2>No se puede abrir la imagen</h2>
            <div className="notice notice--error"><strong>Formato de archivo no compatible</strong><br />{mensajeError || 'La imagen no pudo abrirse. No hay una previsualización ni un análisis disponible.'}</div>
            <p>Selecciona una imagen JPG o PNG de hasta 10 MB. Comprueba que el archivo pueda abrirse y que el fruto sea visible.</p>
            <label className="button button--primary">Capturar fotografía<input hidden type="file" accept="image/*" capture="environment" onChange={elegirArchivo} /></label>
            <label className="button button--secondary">Importar otra imagen<input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={elegirArchivo} /></label>
            <button className="button button--secondary" onClick={() => irA('captura')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'poca-luz' && (
        <>
          <PageHeading title="Iluminación insuficiente" subtitle={`Revisión de fotografía · ${fruto} · Mejora la luz de la muestra. · Datos de demostración`} />
          <section className="card"><h2>Fotografía con poca luz</h2><Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía con iluminación insuficiente" /><small>Fotografía conservada para revisión.</small></section>
          <section className="card"><h2>Ajusta la iluminación</h2><div className="notice notice--warning"><strong>La superficie no se distingue bien</strong><br />Hay zonas oscuras que dificultan revisar el fruto. No se ha iniciado el análisis.</div><p>Usa luz difusa y uniforme. Evita sombras de la cámara, reflejos y focos directos. Mantén el fruto completo a unos 30 cm.</p><button className="button button--primary" onClick={repetirCaptura}>Repetir captura</button><label className="button button--secondary">Importar otra imagen<input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={elegirArchivo} /></label><button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button></section>
        </>
      )}

      {vista === 'encuadre-incompleto' && (
        <>
          <PageHeading title="Encuadre incompleto" subtitle="No se pudo identificar la superficie completa del fruto." />
          <section className="card">
            <h2>Revisa la fotografía</h2>
            <Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía que requiere un nuevo encuadre" />
            <div className="notice notice--warning"><strong>El fruto no aparece completo o no se distingue con claridad.</strong><br />No se generó ni guardó un resultado.</div>
            <p>Centra el fruto completo, acércate hasta que ocupe la mayor parte del encuadre y utiliza un fondo liso.</p>
            <button className="button button--primary" onClick={repetirCaptura}>Repetir captura</button>
            <label className="button button--secondary">Importar otra imagen<input hidden type="file" accept="image/jpeg,image/png,image/webp" onChange={elegirArchivo} /></label>
            <button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'conexion-perdida' && (
        <>
          <PageHeading title="Conexión perdida" subtitle="No se pudo establecer comunicación con el servicio de análisis." />
          <section className="card">
            <div className="notice notice--error"><strong>Tu fotografía sigue disponible.</strong><br />{mensajeError}</div>
            <Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía conservada para volver a intentar" />
            <p>Comprueba que la API esté iniciada y que tu dispositivo siga conectado a la red.</p>
            <button className="button button--primary" disabled={cargando} onClick={analizar}>Reintentar análisis</button>
            <button className="button button--secondary" onClick={() => irA('revision')}>Volver a revisar la fotografía</button>
            <button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'error-analisis' && (
        <>
          <PageHeading title="Error de análisis" subtitle="No hay un resultado disponible para esta muestra. · Datos de demostración" />
          <section className="card"><h2>Fotografía disponible</h2><Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía disponible para reintentar" /><small>La imagen se conserva en esta vista.</small></section>
          <section className="card"><h2>No se pudo procesar</h2><div className="notice notice--error"><strong>El análisis no se completó</strong><br />{mensajeError || 'Intenta analizarla de nuevo o revisa que la imagen tenga buena iluminación.'}</div><small>No se muestran porcentajes ni niveles porque no hay un resultado. No se guardó un análisis.</small><button className="button button--primary" disabled={cargando} onClick={analizar}>Reintentar análisis</button><button className="button button--secondary" onClick={() => irA('captura')}>Volver a revisión</button><button className="button button--secondary" onClick={() => irA('captura')}>Repetir captura</button></section>
        </>
      )}

      {vista === 'exportacion' && (
        <>
          <PageHeading title="Exportación completada" subtitle="Historial de análisis · Exportación del conjunto de demostración." />
          <div className="notice notice--success"><strong>✓ CSV preparado</strong><br />{exportInfo?.nombre ?? 'escala-historial.csv'} contiene {exportInfo?.cantidad ?? registrosFiltrados.length} registros de demostración.</div>
          <p className="helper-text">El archivo se generó y descargó en este dispositivo. No se necesita una base de datos.</p>
          <section className="card filter-card"><label>Fecha<select><option>Todas las fechas</option></select></label><label>Fruto<select><option>Todos los frutos</option></select></label><button className="button button--secondary" onClick={() => irA('historial')}>Volver al historial</button></section>
          <section className="record-list">{registrosFiltrados.map((registro) => <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} />)}</section>
        </>
      )}
      </div>

      <footer className="app-footer">Proyecto Escala · Segmentación heurística ilustrativa. Las cuentas se guardan en la base de datos; los análisis todavía son temporales.</footer>
      </section>

      {!esAcceso && (
        <nav className="mobile-nav" aria-label="Navegación principal">
          <button className={vista === 'inicio' ? 'active' : ''} onClick={() => irA('inicio')}><span aria-hidden="true">⌂</span>Inicio</button>
          <button className={vista === 'captura' || vista === 'revision' ? 'active' : ''} onClick={iniciarAnalisis}><span aria-hidden="true">＋</span>Capturar</button>
          <button className={vista === 'historial' || vista === 'detalle' || vista === 'guardado' ? 'active' : ''} onClick={() => irA('historial')}><span aria-hidden="true">▤</span>Historial</button>
          <button className={vista === 'estadisticas' ? 'active' : ''} onClick={() => irA('estadisticas')}><span aria-hidden="true">▥</span>Datos</button>
        </nav>
      )}
    </main>
  )
}

function CampoAcceso({ etiqueta, error, ayuda, children }: {
  etiqueta: string
  error?: string
  ayuda?: string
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

function PageHeading({ title, subtitle }: { title: string; subtitle: string }) {
  return <section className="page-heading"><h1>{title}</h1><p className="page-subtitle">{subtitle}</p></section>
}

function FruitSelector({ fruto, setFruto }: { fruto: Fruto; setFruto: (fruto: Fruto) => void }) {
  return (
    <div className="fruit-selector" aria-label="Selecciona el fruto">
      <button className={fruto === 'jitomate' ? 'selected' : ''} onClick={() => setFruto('jitomate')}>{fruto === 'jitomate' ? '●' : '○'} Jitomate</button>
      <button className={fruto === 'aguacate' ? 'selected' : ''} onClick={() => setFruto('aguacate')}>{fruto === 'aguacate' ? '●' : '○'} Aguacate</button>
    </div>
  )
}

function RecordCard({ registro, onClick }: { registro: Registro; onClick: () => void }) {
  return (
    <article className="card record-card">
      <button className="record-main" onClick={onClick}>
        <Fruta fruto={registro.fruto} src={registro.imagen} alt="" />
        <span className="record-copy"><strong>{registro.fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · {registro.porcentaje.toFixed(1)} % · Demo</strong><small>{registro.id}</small><small>{registro.fecha}</small><small className={`level level--${registro.nivel}`}>● {NIVEL_TEXTO[registro.nivel]} · Ilustrativo</small></span>
      </button>
      <button className="button button--secondary" onClick={onClick}>Ver detalle</button>
    </article>
  )
}

function ResultMetric({ registro }: { registro: Registro }) {
  return <section className="card result-metric"><span>Daño sobre superficie visible · Demo</span><strong>{registro.porcentaje.toFixed(1)} %</strong><div className="result-bar"><span style={{ width: `${Math.min(registro.porcentaje, 100)}%` }} /></div><small>Proporción ilustrativa · No validada científicamente</small><p>● {NIVEL_TEXTO[registro.nivel]} · Nivel ilustrativo</p></section>
}

export default App
