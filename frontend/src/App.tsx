import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type FormEvent, type PointerEvent } from 'react'
import {
  iniciarSesionTelegram, reenviarVerificacion, restablecerContrasena,
  restablecerContrasenaTelegram, solicitarCodigoLoginTelegram,
  solicitarCodigoRecuperacionTelegram, solicitarRecuperacion, verificarCorreo,
} from './api/auth'
import { ErrorApi } from './api/cliente'
import { useAuth } from './auth/contexto'
import {
  validarCorreo, validarLogin, validarNuevaContrasena,
  validarRegistro,
  type ErroresFormulario,
} from './auth/validacion'
import { Avatar, CampoAcceso, InputContrasena, PageHeading, RequisitosContrasena } from './componentes/Comunes'
import { BotonGoogle } from './componentes/BotonGoogle'
import { BotonTelegram } from './componentes/BotonTelegram'
import { useTelegramHabilitado } from './auth/useTelegram'
import { clasificarGrado, etiquetaGrado, GRADO_MAXIMO, gradosDisponibles, rangoGrado, tonoGrado, type Fruto } from './dominio/grados'
import { Perfil } from './perfil/Perfil'
import { Administracion } from './admin/Administracion'
import logosTec from './assets/logos-tec.png'
// Ícono de Escala (aguacate y jitomate, de docs/LogoEscala.png); su fondo es el mismo verde del menú lateral
import logoFruta from './assets/logo-fruta.webp'
import './App.css'
import { CanceladoPorUsuario, cargarGoogle, descargarFotoDrive, elegirFotosDrive } from './google/drive'
const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000'
type Tejido = 'exterior' | 'cascara' | 'pulpa'
type SeccionCaptura = 'almacenamiento' | 'calibracion' | 'preparacion'
type Vista =
  | 'inicio'
  | 'captura'
  | 'revision'
  | 'procesando'
  | 'resultado'
  | 'guardado'
  | 'historial'
  | 'tratamientos'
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
  | 'verifica-correo'
  | 'revisa-correo'
  | 'nueva-contrasena'
  | 'editor'
  | 'perfil'
  | 'administracion'

type VistaAnalisis = {
  porcentaje: number
  area_total_px: number
  area_danio_px: number
  ancho_px: number
  alto_px: number
  ancho_fruto_px: number
  alto_fruto_px: number
  escala_imagen: number
  cm_por_px: number | null
  mascara_fruto: string
  mascara_danio: string
  imagen_resaltada: string
}

type Resultado = {
  porcentaje: number
  grado: number
  imagen_resaltada: string
  metodo?: 'opencv' | 'yolo-seg'
  area_total_px?: number
  area_danio_px?: number
  area_total_cm2: number | null
  area_danio_cm2: number | null
  tamano_ancho_cm: number | null
  tamano_alto_cm: number | null
  calibracion_disponible: boolean
  calibracion_cm: number | null
  calibracion_px: number | null
  posible_duplicado: boolean
  vistas_contadas: number[]
  vistas: VistaAnalisis[]
  frutoAnalizado: Fruto
  tipoTejido: Tejido
  fruto?: Fruto
  fecha?: string
}

type Registro = {
  id: string
  serverId?: number
  fruto: Fruto
  porcentaje: number
  fecha: string
  imagen?: string
  imagenResaltada?: string
  metodo?: 'opencv' | 'yolo-seg'
  demo?: boolean
  fechaMs?: number
  ownerId?: number
  tipoTejido?: Tejido
  tratamientoId?: number | null
  tratamientoNombre?: string | null
  temperaturaC?: number | null
  diasAlmacenamiento?: number | null
  // Identificador que el investigador le da a la muestra; el id es interno y no se muestra
  etiqueta?: string | null
  comentarioTratamiento?: string | null
  resultados?: string | null
  resultadosActualizadosEn?: string | null
  grado?: number
  areaTotalCm2?: number | null
  areaDanioCm2?: number | null
  tamanoAnchoCm?: number | null
  tamanoAltoCm?: number | null
  calibracionDisponible?: boolean
  fotos?: string[]
  resultadoCompleto?: Resultado
}
// usos = análisis (de todos los usuarios) que lo tienen; un tratamiento en uso no se puede eliminar
type Tratamiento = { id: number; nombre: string; usos?: number }

// Pantallas del flujo de un análisis: si se sale de ellas a medias, se puede volver sin perder nada
const VISTAS_ANALISIS: Vista[] = ['captura', 'revision', 'resultado', 'editor']
// Pantallas a las que se puede ir mientras se edita un registro sin abandonar la edición
// Pantallas en las que "Nuevo análisis" del menú lateral se marca como activo
const VISTAS_NUEVO_ANALISIS: Vista[] = [
  ...VISTAS_ANALISIS, 'procesando', 'guardado', 'camara-denegada', 'imagen-invalida',
  'poca-luz', 'encuadre-incompleto', 'conexion-perdida', 'error-analisis',
]
const VISTAS_EDICION: Vista[] = [
  ...VISTAS_ANALISIS, 'procesando', 'tratamientos', 'camara-denegada', 'imagen-invalida',
  'poca-luz', 'encuadre-incompleto', 'conexion-perdida', 'error-analisis',
]

function etiquetaDe(registro: Registro) {
  return registro.etiqueta?.trim() || 'Sin etiqueta'
}

// El navegador avisa que la app se puede instalar con este evento (Chrome, Edge y Android)
type EventoInstalar = Event & { prompt: () => Promise<void>, userChoice: Promise<{ outcome: 'accepted' | 'dismissed' }> }

const esIphone = /iphone|ipad|ipod/i.test(navigator.userAgent)
const yaInstalada = () => window.matchMedia('(display-mode: standalone)').matches
  || (navigator as Navigator & { standalone?: boolean }).standalone === true

const CORREO_SOPORTE = 'escala.itt.soporte@gmail.com'

function enlaceReporte(nombre: string, correo: string, pantalla: string, error: string) {
  const cuerpo = [
    'Describe aquí lo que pasó:', '', '', '--- Datos para el equipo (no los borres) ---',
    `Usuario: ${nombre} (${correo})`,
    `Fecha: ${new Date().toLocaleString('es-MX')}`,
    `Pantalla: ${pantalla}`,
    error ? `Mensaje mostrado: ${error}` : '',
  ].filter((linea, i) => linea !== '' || i < 3).join('\n')
  return `mailto:${CORREO_SOPORTE}?subject=${encodeURIComponent('Problema en Escala')}&body=${encodeURIComponent(cuerpo)}`
}

const REGISTROS_POR_PAGINA = 10
const SIN_REGISTROS: Registro[] = []
const DB_NAME = 'escala-analisis'
const STORE_NAME = 'historial'

function registroEnCacheLocal(registro: Registro) {
  return Boolean(
    registro.resultadoCompleto
    && registro.fotos?.length
    && registro.fotos.every((foto) => foto.startsWith('data:')),
  )
}

// El grado se calcula siempre desde el porcentaje y el fruto (src/dominio/grados.ts)
function gradoDe(registro: { porcentaje: number, fruto: Fruto }) {
  return clasificarGrado(registro.porcentaje, registro.fruto)
}

function abrirHistorial(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE_NAME)) {
        request.result.createObjectStore(STORE_NAME, { keyPath: 'id' })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('No se pudo abrir el historial local.'))
  })
}

async function leerHistorialLocal(ownerId: number): Promise<Registro[]> {
  const db = await abrirHistorial()
  const registros = await new Promise<Registro[]>((resolve, reject) => {
    const request = db.transaction(STORE_NAME, 'readonly').objectStore(STORE_NAME).getAll()
    request.onsuccess = () => resolve(
      (request.result as Registro[])
        .filter((registro) => registro.ownerId === ownerId)
        .sort((a, b) => (b.fechaMs ?? 0) - (a.fechaMs ?? 0)),
    )
    request.onerror = () => reject(request.error ?? new Error('No se pudo leer el historial local.'))
  })
  db.close()
  return registros
}

async function guardarHistorialLocal(registro: Registro): Promise<void> {
  const db = await abrirHistorial()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, 'readwrite')
    transaction.objectStore(STORE_NAME).put(registro)
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('No se pudo guardar el análisis.'))
    transaction.onabort = () => reject(transaction.error ?? new Error('Se canceló el guardado del análisis.'))
  })
  db.close()
}

async function eliminarHistorialLocal(id: string): Promise<void> {
  const db = await abrirHistorial()
  await new Promise<void>((resolve, reject) => {
    const transaction = db.transaction(STORE_NAME, 'readwrite')
    transaction.objectStore(STORE_NAME).delete(id)
    transaction.oncomplete = () => resolve()
    transaction.onerror = () => reject(transaction.error ?? new Error('No se pudo eliminar el análisis.'))
    transaction.onabort = () => reject(transaction.error ?? new Error('Se canceló la eliminación del análisis.'))
  })
  db.close()
}

function archivoComoDataUrl(archivo: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const lector = new FileReader()
    lector.onload = () => typeof lector.result === 'string'
      ? resolve(lector.result)
      : reject(new Error('No se pudo leer la imagen seleccionada.'))
    lector.onerror = () => reject(lector.error ?? new Error('No se pudo leer la imagen seleccionada.'))
    lector.readAsDataURL(archivo)
  })
}

function cargarImagen(url: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const imagen = new Image()
    imagen.onload = () => resolve(imagen)
    imagen.onerror = () => reject(new Error('No se pudo abrir la imagen del análisis.'))
    imagen.src = url
  })
}

async function resaltarMascara(
  originalUrl: string,
  mascaraDanio: HTMLCanvasElement,
  mascaraFruto?: HTMLCanvasElement,
): Promise<string> {
  const original = await cargarImagen(originalUrl)
  const resultado = document.createElement('canvas')
  resultado.width = mascaraDanio.width
  resultado.height = mascaraDanio.height
  const contexto = resultado.getContext('2d')
  if (!contexto) throw new Error('No se pudo preparar la imagen resaltada.')
  contexto.drawImage(original, 0, 0, resultado.width, resultado.height)
  const mask = mascaraDanio.getContext('2d')?.getImageData(0, 0, mascaraDanio.width, mascaraDanio.height)
  if (!mask) throw new Error('No se pudo leer la máscara editada.')
  const overlay = contexto.createImageData(mascaraDanio.width, mascaraDanio.height)
  for (let i = 0; i < mask.data.length; i += 4) {
    overlay.data[i] = 255
    overlay.data[i + 1] = 0
    overlay.data[i + 2] = 0
    overlay.data[i + 3] = mask.data[i + 3]
  }
  const capa = document.createElement('canvas')
  capa.width = mascaraDanio.width
  capa.height = mascaraDanio.height
  const contextoCapa = capa.getContext('2d')
  if (!contextoCapa) throw new Error('No se pudo preparar la máscara editada.')
  contextoCapa.putImageData(overlay, 0, 0)
  contexto.globalAlpha = 0.5
  contexto.drawImage(capa, 0, 0)
  contexto.globalAlpha = 1
  if (mascaraFruto) {
    const fruto = mascaraFruto.getContext('2d')?.getImageData(0, 0, mascaraFruto.width, mascaraFruto.height)
    if (!fruto) throw new Error('No se pudo leer el contorno del fruto.')
    const contorno = contexto.createImageData(mascaraFruto.width, mascaraFruto.height)
    for (let y = 0; y < mascaraFruto.height; y += 1) {
      for (let x = 0; x < mascaraFruto.width; x += 1) {
        const indice = (y * mascaraFruto.width + x) * 4
        if (fruto.data[indice] <= 127 || fruto.data[indice + 3] <= 127) continue
        const borde = x === 0 || y === 0 || x === mascaraFruto.width - 1 || y === mascaraFruto.height - 1
          || fruto.data[indice - 4] <= 127 || fruto.data[indice + 4] <= 127
          || fruto.data[indice - mascaraFruto.width * 4] <= 127 || fruto.data[indice + mascaraFruto.width * 4] <= 127
        if (borde) {
          contorno.data[indice] = 26
          contorno.data[indice + 1] = 202
          contorno.data[indice + 2] = 122
          contorno.data[indice + 3] = 255
        }
      }
    }
    contexto.putImageData(contorno, 0, 0)
  }
  return resultado.toDataURL('image/png')
}

function dataUrlComoArchivo(dataUrl: string, indice: number): File {
  const [cabecera, contenido] = dataUrl.split(',')
  const tipo = cabecera.match(/data:(.*?);/)?.[1] ?? 'image/jpeg'
  const extension = tipo === 'image/png' ? 'png' : tipo === 'image/webp' ? 'webp' : 'jpg'
  return new File([Uint8Array.from(atob(contenido), (caracter) => caracter.charCodeAt(0))], `vista-${indice + 1}.${extension}`, { type: tipo })
}

async function imagenComoDataUrl(url: string): Promise<string> {
  if (url.startsWith('data:')) return url
  const respuesta = await fetch(url)
  if (!respuesta.ok) throw new Error('No se pudo descargar una imagen privada del análisis.')
  return archivoComoDataUrl(new File([await respuesta.blob()], 'imagen', { type: respuesta.headers.get('content-type') ?? 'image/png' }))
}


const VISTAS_ACCESO: Vista[] = ['inicio-sesion', 'registro', 'recuperar-acceso', 'verifica-correo', 'revisa-correo', 'nueva-contrasena']

// El enlace del correo de recuperación abre la app con ?restablecer=<token>
const TOKEN_RESTABLECER = new URLSearchParams(window.location.search).get('restablecer')
// Se quita de la barra de direcciones para que no quede en el historial del navegador
if (TOKEN_RESTABLECER) window.history.replaceState(null, '', window.location.pathname)

// El enlace del correo de verificación abre la app con ?verificar=<token>
const TOKEN_VERIFICAR = new URLSearchParams(window.location.search).get('verificar')
if (TOKEN_VERIFICAR) window.history.replaceState(null, '', window.location.pathname)
const TEXTO_SIN_VERIFICAR = 'Verifica tu correo'
const AUTORES = ['Germán Díaz', 'Omar Jiménez', 'Rodrigo Parida', 'Edwin Castellanos']  // equipo de desarrollo

function mensajeDeError(error: unknown) {
  return error instanceof ErrorApi ? error.message : 'Ocurrió un error inesperado. Inténtalo de nuevo.'
}

// Los navegadores de escritorio no abren HEIF/HEIC (formato de iPhone y de muchas cámaras),
// así que se convierte a JPG en el navegador antes de mostrarla y enviarla.
const FORMATOS_ACEPTADOS = 'image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif'

function esHeif(archivo: File) {
  return /\.(heic|heif)$/i.test(archivo.name)
    || ['image/heic', 'image/heif', 'image/heic-sequence', 'image/heif-sequence'].includes(archivo.type)
}

async function convertirHeifAJpg(archivo: File): Promise<File> {
  const { heicTo } = await import('heic-to')
  const jpg = await heicTo({ blob: archivo, type: 'image/jpeg', quality: 0.9 })
  return new File([jpg], `${archivo.name.replace(/\.(heic|heif)$/i, '')}.jpg`, { type: 'image/jpeg' })
}

// Vercel limita el cuerpo de una petición a 4.5 MB, y una foto de celular suele
// pesar más. La API reduce la imagen a 800 px, así que enviar una copia de 1600 px
// en JPEG no cambia el resultado y evita el error 413.
// Se aplica a cada foto: el aguacate de cáscara y el jitomate envían dos, y Vercel rechaza
// la petición completa si pasa de 4.5 MB.
const LIMITE_ENVIO = 1 * 1024 * 1024

// La API rechaza fotos de 20 megapíxeles o más (una foto de iPhone de 48 MP, por ejemplo).
const LIMITE_MEGAPIXELES = 12

// Devuelve la foto lista para enviar y cuánto se redujo (1 = sin cambios), para ajustar
// los píxeles de la calibración, que el usuario mide sobre la foto original.
async function prepararParaEnvio(archivo: File): Promise<{ blob: Blob; factor: number }> {
  try {
    const imagen = await createImageBitmap(archivo)
    const demasiadoGrande = imagen.width * imagen.height > LIMITE_MEGAPIXELES * 1_000_000
    if (archivo.size <= LIMITE_ENVIO && !demasiadoGrande) {
      imagen.close()
      return { blob: archivo, factor: 1 }
    }
    const escala = Math.min(1, 1600 / Math.max(imagen.width, imagen.height))
    const lienzo = document.createElement('canvas')
    lienzo.width = Math.round(imagen.width * escala)
    lienzo.height = Math.round(imagen.height * escala)
    lienzo.getContext('2d')?.drawImage(imagen, 0, 0, lienzo.width, lienzo.height)
    const ancho = imagen.width
    imagen.close()
    let reducida: Blob | null = null
    for (const calidad of [0.9, 0.8, 0.7]) {
      const intento = await new Promise<Blob | null>((resolve) => lienzo.toBlob(resolve, 'image/jpeg', calidad))
      if (intento && (!reducida || intento.size < reducida.size)) reducida = intento
      if (intento && intento.size <= LIMITE_ENVIO) break
    }
    return reducida && (demasiadoGrande || reducida.size < archivo.size)
      ? { blob: reducida, factor: lienzo.width / ancho }
      : { blob: archivo, factor: 1 }
  } catch {
    return { blob: archivo, factor: 1 }
  }
}


function Fruta({ fruto, src, alt }: { fruto: Fruto; src?: string; alt: string }) {
  // Si el enlace de la foto venció o no carga, se muestra la ilustración en lugar de una imagen rota
  const [falloSrc, setFalloSrc] = useState<string | null>(null)
  return (
    <div className={`fruit-photo fruit-photo--${fruto}`}>
      {src && falloSrc !== src ? <img src={src} alt={alt} onError={() => setFalloSrc(src)} /> : <span className="fruit-placeholder" role="img" aria-label={alt}><i aria-hidden="true" /></span>}
    </div>
  )
}

function FotoEditable({
  fruto,
  src,
  alt,
  etiqueta,
  onRemove,
  onReplace,
}: {
  fruto: Fruto
  src: string
  alt: string
  etiqueta: string
  onRemove: () => void
  onReplace?: (event: ChangeEvent<HTMLInputElement>) => void
}) {
  return (
    <div className="photo-tile">
      <p className="photo-tile__label">{etiqueta}</p>
      <div className="photo-tile__image">
        <Fruta fruto={fruto} src={src} alt={alt} />
        <button className="photo-remove" type="button" onClick={onRemove} aria-label={`Quitar ${etiqueta}`} title={`Quitar ${etiqueta}`}>×</button>
      </div>
      {onReplace && (
        <label className="button button--secondary photo-replace">
          Reemplazar esta foto
          <input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={onReplace} />
        </label>
      )}
    </div>
  )
}

function App() {
  const { estado: estadoSesion, usuario, iniciarSesion, iniciarSesionConGoogle, registrar, cerrarSesion, renovarSesion, peticionConSesion } = useAuth()
  const [fotoPerfil, setFotoPerfil] = useState<string | null>(null)
  const esAdministrador = usuario?.rol === 'administrador'
  const [pendientesAdmin, setPendientesAdmin] = useState(0)
  const actualizarPendientes = useCallback(async () => {
    if (!esAdministrador) return
    try {
      const resumen = await peticionConSesion<{ pendientes: number }>('/api/admin/resumen')
      setPendientesAdmin(resumen.pendientes)
    } catch {
      // el contador es solo un aviso: si falla, no se muestra
    }
  }, [esAdministrador, peticionConSesion])
  const [vistaElegida, setVista] = useState<Vista>(TOKEN_RESTABLECER ? 'nueva-contrasena' : TOKEN_VERIFICAR ? 'inicio-sesion' : 'inicio')
  useEffect(() => { void actualizarPendientes() }, [actualizarPendientes, vistaElegida])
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
  const [tejido, setTejido] = useState<Tejido>('exterior')
  const [vistaPrevia, setVistaPrevia] = useState<string | null>(null)
  const [archivos, setArchivos] = useState<File[]>([])
  const [vistasPrevias, setVistasPrevias] = useState<string[]>([])
  const [calibraciones, setCalibraciones] = useState<{ cm: string; px: string }[]>([
    { cm: '', px: '' },
    { cm: '', px: '' },
  ])
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [historialLocal, setHistorialLocal] = useState<{ ownerId: number; items: Registro[] } | null>(null)
  const registros = historialLocal && historialLocal.ownerId === usuario?.id ? historialLocal.items : SIN_REGISTROS
  const setRegistros = (actualizar: Registro[] | ((actuales: Registro[]) => Registro[])) => {
    if (!usuario) return
    setHistorialLocal((actual) => {
      const registrosActuales = actual?.ownerId === usuario.id ? actual.items : []
      return {
        ownerId: usuario.id,
        items: typeof actualizar === 'function' ? actualizar(registrosActuales) : actualizar,
      }
    })
  }
  const [registroSeleccionado, setRegistroSeleccionado] = useState('')
  const [registroEnEdicion, setRegistroEnEdicion] = useState<string | null>(null)
  const [vistaEditor, setVistaEditor] = useState(0)
  const [objetivoEditor, setObjetivoEditor] = useState<'danio' | 'fruto'>('danio')
  const [herramientaEditor, setHerramientaEditor] = useState<'pincel' | 'borrador'>('pincel')
  const [tamanoPincel, setTamanoPincel] = useState(18)
  const [zoomEditor, setZoomEditor] = useState(100)
  const [historialMascara, setHistorialMascara] = useState<string[]>([])
  const [posicionMascara, setPosicionMascara] = useState(0)
  const [confirmacionEdicion, setConfirmacionEdicion] = useState<Resultado | null>(null)
  const [confirmacionDuplicado, setConfirmacionDuplicado] = useState(false)
  const [confirmacionVistas, setConfirmacionVistas] = useState(false)
  const [avisoAnalisis, setAvisoAnalisis] = useState('')
  const canvasEditor = useRef<HTMLCanvasElement>(null)
  const canvasContorno = useRef<HTMLCanvasElement>(null)
  const mascaraRecorteDanio = useRef<HTMLCanvasElement | null>(null)
  const trazoActivo = useRef(false)
  const [filtroFruto, setFiltroFruto] = useState<'todos' | Fruto>('todos')
  const [filtroGrado, setFiltroGrado] = useState<FiltroGrado>('todos')
  const [busquedaHistorial, setBusquedaHistorial] = useState('')
  const [fechaDesde, setFechaDesde] = useState('')
  const [fechaHasta, setFechaHasta] = useState('')
  const [estFruto, setEstFruto] = useState<'todos' | Fruto>('todos')
  const [estGrado, setEstGrado] = useState<FiltroGrado>('todos')
  const [busquedaEstadisticas, setBusquedaEstadisticas] = useState('')
  const [estDesde, setEstDesde] = useState('')
  const [estHasta, setEstHasta] = useState('')
  const [tratamientos, setTratamientos] = useState<Tratamiento[]>([])
  const [tratamientoNombreNuevo, setTratamientoNombreNuevo] = useState('')
  const [busquedaTratamientos, setBusquedaTratamientos] = useState('')
  const [tratamientoId, setTratamientoId] = useState('')
  const [temperaturaC, setTemperaturaC] = useState('')
  const [diasAlmacenamiento, setDiasAlmacenamiento] = useState('')
  const [etiqueta, setEtiqueta] = useState('')
  const [comentarioTratamiento, setComentarioTratamiento] = useState('')
  // Última pantalla del análisis en curso, para regresar a ella (por ejemplo desde Tratamientos)
  const [ultimaVistaAnalisis, setUltimaVistaAnalisis] = useState<Vista>('captura')
  const [seccionCaptura, setSeccionCaptura] = useState<SeccionCaptura>('preparacion')
  const [tratamientoEditando, setTratamientoEditando] = useState<{ id: number; nombre: string } | null>(null)
  const [tratamientoPorEliminar, setTratamientoPorEliminar] = useState<number | null>(null)
  const [mensajeTratamientos, setMensajeTratamientos] = useState('')
  const [paginaHistorial, setPaginaHistorial] = useState(0)
  const [detalleDesdeHistorial, setDetalleDesdeHistorial] = useState(true)
  const [ayudaAbierta, setAyudaAbierta] = useState(false)
  const [eventoInstalar, setEventoInstalar] = useState<EventoInstalar | null>(null)
  const [instalada, setInstalada] = useState(yaInstalada)

  useEffect(() => {
    const alOfrecer = (event: Event) => {
      event.preventDefault()   // se muestra el botón propio en lugar del aviso del navegador
      setEventoInstalar(event as EventoInstalar)
    }
    const alInstalar = () => { setInstalada(true); setEventoInstalar(null) }
    window.addEventListener('beforeinstallprompt', alOfrecer)
    window.addEventListener('appinstalled', alInstalar)
    return () => {
      window.removeEventListener('beforeinstallprompt', alOfrecer)
      window.removeEventListener('appinstalled', alInstalar)
    }
  }, [])

  const instalarApp = async () => {
    if (!eventoInstalar) return
    await eventoInstalar.prompt()
    const { outcome } = await eventoInstalar.userChoice
    if (outcome === 'accepted') setInstalada(true)
    setEventoInstalar(null)   // el evento solo sirve una vez
  }
  const [cargando, setCargando] = useState(false)
  const [mensajeError, setMensajeError] = useState('')
  // Vistas (base 0) que el backend señala en el error, p. ej. "(vista 2)" o "(vistas 1 y 2)".
  // Así se muestra la foto que realmente falló y no siempre la primera.
  const vistasConError = (() => {
    const coincidencia = /vistas?\s+(\d+(?:\s*(?:,|y)\s*\d+)*)/i.exec(mensajeError)
    const indices = coincidencia
      ? [...coincidencia[1].matchAll(/\d+/g)].map((n) => Number(n[0]) - 1).filter((i) => i >= 0 && i < vistasPrevias.length)
      : []
    if (indices.length) return indices
    return vistasPrevias.length ? [0] : []
  })()
  const fotosConError = (alt: string) => (
    vistasConError.length
      ? vistasConError.map((indice) => (
        <div key={indice}>
          {vistasPrevias.length > 1 && <strong>Vista {indice + 1}</strong>}
          <Fruta fruto={fruto} src={vistasPrevias[indice]} alt={`${alt}, vista ${indice + 1}`} />
        </div>
      ))
      : <Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt={alt} />
  )
  const [exportInfo, setExportInfo] = useState<{ nombre: string; cantidad: number } | null>(null)
  const [exportando, setExportando] = useState(false)
  const [errorExportacion, setErrorExportacion] = useState('')
  const [correoAcceso, setCorreoAcceso] = useState('')
  const telegramHabilitado = useTelegramHabilitado()
  const [modoLogin, setModoLogin] = useState<'contrasena' | 'telegram'>('contrasena')
  const [correoLoginTelegram, setCorreoLoginTelegram] = useState('')
  const [codigoLoginTelegramEnviado, setCodigoLoginTelegramEnviado] = useState(false)
  const [correoRecuperacionTelegram, setCorreoRecuperacionTelegram] = useState('')
  const [codigoRecuperacionTelegramEnviado, setCodigoRecuperacionTelegramEnviado] = useState(false)
  const [metodoRecuperacion, setMetodoRecuperacion] = useState<'correo' | 'telegram'>('correo')
  const [reenvioMensaje, setReenvioMensaje] = useState('')

  // Abre el enlace del correo de verificación (?verificar=<token>)
  useEffect(() => {
    if (!TOKEN_VERIFICAR) return
    verificarCorreo(TOKEN_VERIFICAR)
      .then(() => setAvisoAcceso('Tu correo quedó verificado. Ya puedes iniciar sesión.'))
      .catch((error: unknown) => setErrorAcceso(mensajeDeError(error)))
  }, [])

  const reenviarEnlace = async (correo: string) => {
    setReenvioMensaje('')
    try {
      await reenviarVerificacion(correo)
      setReenvioMensaje('Listo. Si la cuenta está pendiente, te enviamos un nuevo enlace. Revisa también el correo no deseado.')
    } catch (error) {
      setReenvioMensaje(mensajeDeError(error))
    }
  }

  const usuarioId = usuario?.id
  useEffect(() => {
    if (usuarioId === undefined) return
    let activo = true
    const controlador = new AbortController()
    leerHistorialLocal(usuarioId).then(async (locales) => {
      let remotos: Registro[] = []
      try {
        const primeraPagina = await peticionConSesion<{ elementos: Registro[], total: number }>('/api/analisis?pagina=1&por_pagina=100', { senal: controlador.signal })
        remotos = primeraPagina.elementos
        const paginas = Math.ceil(primeraPagina.total / 100)
        for (let pagina = 2; pagina <= paginas; pagina += 1) {
          const respuesta = await peticionConSesion<{ elementos: Registro[] }>(`/api/analisis?pagina=${pagina}&por_pagina=100`, { senal: controlador.signal })
          remotos.push(...respuesta.elementos)
        }
      } catch (error) {
        if (controlador.signal.aborted) return
        setMensajeError(error instanceof Error ? `No se pudo sincronizar el historial remoto: ${error.message}` : 'No se pudo sincronizar el historial remoto.')
      }
      if (activo) {
        const combinados = new Map(remotos.map((registro) => [registro.id, registro]))
        locales.forEach((registro) => combinados.set(registro.id, registro))
        setHistorialLocal({
          ownerId: usuarioId,
          items: [...combinados.values()].sort((a, b) => (b.fechaMs ?? 0) - (a.fechaMs ?? 0)),
        })
      }
    }).catch((error: unknown) => {
      if (activo) setMensajeError(error instanceof Error ? error.message : 'No se pudo cargar el historial local.')
    })
    return () => {
      activo = false
      controlador.abort()
    }
  }, [usuarioId, peticionConSesion])

  useEffect(() => {
    if (usuarioId === undefined) return
    let activo = true
    const controlador = new AbortController()
    peticionConSesion<Tratamiento[]>('/api/tratamientos', { senal: controlador.signal })
      .then((elementos) => {
        if (activo) setTratamientos(elementos)
      })
      .catch((error: unknown) => {
        if (activo && !controlador.signal.aborted) {
          setMensajeError(error instanceof Error ? `No se pudieron cargar los tratamientos: ${error.message}` : 'No se pudieron cargar los tratamientos.')
        }
      })
    return () => {
      activo = false
      controlador.abort()
    }
  }, [usuarioId, peticionConSesion])

  // Foto de perfil: si no hay o Storage no responde se muestran las iniciales
  useEffect(() => {
    if (usuarioId === undefined) return
    const controlador = new AbortController()
    peticionConSesion<{ url: string | null }>('/api/perfil/foto', { senal: controlador.signal })
      .then((respuesta) => setFotoPerfil(respuesta.url))
      .catch(() => { if (!controlador.signal.aborted) setFotoPerfil(null) })
    return () => controlador.abort()
  }, [usuarioId, peticionConSesion])

  // El menú de Soporte se cierra al tocar fuera de él o con Escape
  useEffect(() => {
    if (!ayudaAbierta) return
    const fuera = (evento: globalThis.PointerEvent) => {
      const objetivo = evento.target as Element | null
      if (!objetivo?.closest('.help-wrap')) setAyudaAbierta(false)
    }
    const tecla = (evento: KeyboardEvent) => { if (evento.key === 'Escape') setAyudaAbierta(false) }
    document.addEventListener('pointerdown', fuera)
    document.addEventListener('keydown', tecla)
    return () => {
      document.removeEventListener('pointerdown', fuera)
      document.removeEventListener('keydown', tecla)
    }
  }, [ayudaAbierta])

  // Se precargan los scripts de Google al entrar a la captura para que, al pulsar
  // "Importar desde Google Drive", la ventana de permiso se abra sin demora
  // (si tarda, el navegador puede bloquearla como ventana emergente).
  useEffect(() => {
    if (vista !== 'captura') return
    cargarGoogle().catch(() => {
      // Sin internet no pasa nada: se vuelve a intentar al pulsar el botón.
    })
  }, [vista])

  useEffect(() => {
    if (vista !== 'editor' || !resultado || !canvasEditor.current) return
    let cancelado = false
    const canvas = canvasEditor.current
    const vistaActual = resultado.vistas[vistaEditor]
    const maskUrl = objetivoEditor === 'danio' ? vistaActual?.mascara_danio : vistaActual?.mascara_fruto
    if (!maskUrl) return
    const imagenMascara = new Image()
    imagenMascara.onload = () => {
      if (cancelado) return
      canvas.width = imagenMascara.naturalWidth
      canvas.height = imagenMascara.naturalHeight
      if (canvasContorno.current) {
        canvasContorno.current.width = canvas.width
        canvasContorno.current.height = canvas.height
      }
      const contexto = canvas.getContext('2d', { willReadFrequently: true })
      if (!contexto) return
      const origen = document.createElement('canvas')
      origen.width = canvas.width
      origen.height = canvas.height
      const contextoOrigen = origen.getContext('2d')
      contextoOrigen?.drawImage(imagenMascara, 0, 0)
      const datos = contextoOrigen?.getImageData(0, 0, canvas.width, canvas.height)
      if (!datos) return
      const overlay = contexto.createImageData(canvas.width, canvas.height)
      for (let i = 0; i < datos.data.length; i += 4) {
        const enMascara = datos.data[i] > 127 && datos.data[i + 3] > 127
        overlay.data[i] = objetivoEditor === 'danio' ? 255 : 26
        overlay.data[i + 1] = objetivoEditor === 'danio' ? 45 : 202
        overlay.data[i + 2] = objetivoEditor === 'danio' ? 45 : 122
        overlay.data[i + 3] = enMascara ? 200 : 0
      }
      contexto.putImageData(overlay, 0, 0)
      mascaraRecorteDanio.current = null
      const imagenContorno = new Image()
      imagenContorno.onload = () => {
        if (cancelado) return
        const lienzoContorno = document.createElement('canvas')
        lienzoContorno.width = canvas.width
        lienzoContorno.height = canvas.height
        const contextoContorno = lienzoContorno.getContext('2d')
        const pixelesContorno = contextoContorno?.createImageData(canvas.width, canvas.height)
        if (!contextoContorno || !pixelesContorno) return
        contextoContorno.drawImage(imagenContorno, 0, 0, canvas.width, canvas.height)
        const datosContorno = contextoContorno.getImageData(0, 0, canvas.width, canvas.height)
        for (let y = 0; y < canvas.height; y += 1) {
          for (let x = 0; x < canvas.width; x += 1) {
            const i = (y * canvas.width + x) * 4
            const dentro = datosContorno.data[i] > 127 && datosContorno.data[i + 3] > 127
            if (!dentro) continue
            const borde = x === 0 || y === 0 || x === canvas.width - 1 || y === canvas.height - 1
              || datosContorno.data[i - 4] <= 127 || datosContorno.data[i + 4] <= 127
              || datosContorno.data[i - canvas.width * 4] <= 127 || datosContorno.data[i + canvas.width * 4] <= 127
            if (borde) {
              pixelesContorno.data[i] = 26
              pixelesContorno.data[i + 1] = 202
              pixelesContorno.data[i + 2] = 122
              pixelesContorno.data[i + 3] = 255
            }
          }
        }
        const capaContorno = canvasContorno.current?.getContext('2d')
        capaContorno?.putImageData(pixelesContorno, 0, 0)
        if (objetivoEditor === 'danio') {
          const lienzoRecorte = document.createElement('canvas')
          lienzoRecorte.width = canvas.width
          lienzoRecorte.height = canvas.height
          const contextoRecorte = lienzoRecorte.getContext('2d')
          if (!contextoRecorte) return
          contextoRecorte.drawImage(imagenContorno, 0, 0, canvas.width, canvas.height)
          mascaraRecorteDanio.current = lienzoRecorte
        }
      }
      imagenContorno.onerror = () => {
        if (!cancelado) setMensajeError('No se pudo cargar el contorno del fruto.')
      }
      imagenContorno.src = vistaActual.mascara_fruto
      setHistorialMascara([canvas.toDataURL('image/png')])
      setPosicionMascara(0)
    }
    imagenMascara.onerror = () => setMensajeError('No se pudo cargar la máscara para editar.')
    imagenMascara.src = maskUrl
    return () => { cancelado = true }
  }, [vista, vistaEditor, objetivoEditor, resultado])

  const registrosFiltrados = useMemo(
    () => filtrarRegistros(registros, filtroFruto, fechaDesde, fechaHasta, busquedaHistorial, filtroGrado),
    [busquedaHistorial, fechaDesde, fechaHasta, filtroFruto, filtroGrado, registros],
  )
  const promedio = registros.length
    ? registros.reduce((total, registro) => total + registro.porcentaje, 0) / registros.length
    : 0
  const registrosEstadisticas = useMemo(
    () => filtrarRegistros(registros, estFruto, estDesde, estHasta, busquedaEstadisticas, estGrado),
    [busquedaEstadisticas, estDesde, estFruto, estGrado, estHasta, registros],
  )
  const tratamientosFiltrados = useMemo(() => {
    const consulta = busquedaTratamientos.trim().toLocaleLowerCase()
    return tratamientos.filter((tratamiento) => (
      !consulta || tratamiento.nombre.toLocaleLowerCase().includes(consulta)
    ))
  }, [busquedaTratamientos, tratamientos])
  const estadisticas = useMemo(() => {
    const total = registrosEstadisticas.length
    const promedioFiltrado = total ? registrosEstadisticas.reduce((suma, r) => suma + r.porcentaje, 0) / total : 0
    const mayor = registrosEstadisticas.reduce((max, r) => Math.max(max, r.porcentaje), 0)
    // Escala del fruto filtrado (aguacate 0–4, jitomate 0–5; con "Todos" se muestran del 0 al 5)
    const porGrado = gradosDisponibles(estFruto).map((grado) => ({
      grado, cantidad: registrosEstadisticas.filter((r) => gradoDe(r) === grado).length,
    }))
    const porFruto = (['jitomate', 'aguacate'] as Fruto[]).map((tipo) => {
      const delTipo = registrosEstadisticas.filter((r) => r.fruto === tipo)
      return {
        tipo, cantidad: delTipo.length,
        promedio: delTipo.length ? delTipo.reduce((suma, r) => suma + r.porcentaje, 0) / delTipo.length : 0,
      }
    })
    const conteoTratamientos = new Map<string, number>()
    registrosEstadisticas.forEach((r) => {
      const nombre = r.tratamientoNombre?.trim() || 'Sin tratamiento'
      conteoTratamientos.set(nombre, (conteoTratamientos.get(nombre) ?? 0) + 1)
    })
    const porTratamiento = [...conteoTratamientos]
      .map(([nombre, cantidad]) => ({ nombre, cantidad }))
      .sort((a, b) => b.cantidad - a.cantidad || a.nombre.localeCompare(b.nombre, 'es'))
    return { total, promedio: promedioFiltrado, mayor, porGrado, porFruto, porTratamiento }
  }, [registrosEstadisticas, estFruto])
  const registrosPagina = registrosFiltrados.slice(paginaHistorial * REGISTROS_POR_PAGINA, (paginaHistorial + 1) * REGISTROS_POR_PAGINA)
  const seleccionado = registros.find((registro) => registro.id === registroSeleccionado)

  const cantidadFotos = fruto === 'aguacate' && tejido === 'pulpa' ? 1 : 2
  const quitarFoto = (indice: number) => {
    const nuevosArchivos = archivos.filter((_, i) => i !== indice)
    const nuevasVistas = vistasPrevias.filter((_, i) => i !== indice)
    setArchivos(nuevosArchivos)
    setVistasPrevias(nuevasVistas)
    setVistaPrevia(nuevasVistas[0] ?? null)
    setCalibraciones([{ cm: '', px: '' }, { cm: '', px: '' }])
    setResultado(null)
    setConfirmacionEdicion(null)
    setConfirmacionDuplicado(false)
    setConfirmacionVistas(false)
    setObjetivoEditor('danio')
    setMensajeError('')
    setAvisoAnalisis(`Fotografía quitada. Agrega ${cantidadFotos - nuevosArchivos.length === 1 ? 'una vista más' : `${cantidadFotos - nuevosArchivos.length} vistas más`} para completar el análisis.`)
    setVista('captura')
  }


    const importarDesdeDrive = async (agregar = false) => {
    let descargadas: File[] = []
    try {
      const faltan = agregar ? cantidadFotos - archivos.length : cantidadFotos
      const fotos = await elegirFotosDrive(faltan)
      if (!fotos.length) return // el usuario canceló
      setCargando(true)
      descargadas = await Promise.all(fotos.map(descargarFotoDrive))
    } catch (error) {
      if (error instanceof CanceladoPorUsuario) return // cerró la ventana de Google: no es un error
      setMensajeError(error instanceof Error ? error.message : 'No se pudo importar desde Google Drive.')
      setVista('imagen-invalida')
      return
    } finally {
      setCargando(false)
    }
    await procesarArchivos(descargadas, agregar)
  }
  // `reemplazar` es la posición de la foto que se sustituye; sin él, se agrega o se reemplaza todo el conjunto.
    const elegirArchivo = async (event: ChangeEvent<HTMLInputElement>, agregar = false, reemplazar?: number) => {
    const elegidos = Array.from(event.target.files ?? [])
    event.target.value = ''
    await procesarArchivos(elegidos, agregar, reemplazar)
  }

  const procesarArchivos = async (elegidos: File[], agregar = false, reemplazar?: number) => {
    const seleccionInicial = elegidos.slice(0, reemplazar === undefined ? undefined : 1)
    if (!seleccionInicial.length) return
    const formatosPermitidos = ['image/jpeg', 'image/png', 'image/webp']
    const invalido = seleccionInicial.find((file) => file.size > 10 * 1024 * 1024 || !(formatosPermitidos.includes(file.type) || esHeif(file)))
    if (invalido) {
      setMensajeError(invalido.size > 10 * 1024 * 1024
        ? 'Cada archivo debe tener un máximo de 10 MB.'
        : 'Selecciona imágenes JPG, PNG, WEBP o HEIF válidas.')
      setVista('imagen-invalida')
      return
    }
    let seleccion = seleccionInicial
    if (seleccionInicial.some(esHeif)) {
      setCargando(true)
      try {
        seleccion = await Promise.all(seleccionInicial.map((file) => (esHeif(file) ? convertirHeifAJpg(file) : file)))
      } catch {
        setMensajeError('No se pudo abrir la fotografía HEIF. Expórtala como JPG e inténtalo de nuevo.')
        setVista('imagen-invalida')
        return
      } finally {
        setCargando(false)
      }
    }
    const nuevosArchivos = reemplazar !== undefined
      ? archivos.map((actual, indice) => (indice === reemplazar ? seleccion[0] : actual))
      : agregar ? [...archivos, ...seleccion] : seleccion
    if (nuevosArchivos.length > cantidadFotos) {
      setMensajeError(`Selecciona exactamente ${cantidadFotos === 1 ? 'una fotografía' : `${cantidadFotos} fotografías`} para este análisis.`)
      setVista('imagen-invalida')
      return
    }
    let nuevasVistas: string[]
    try {
      nuevasVistas = await Promise.all(nuevosArchivos.map(archivoComoDataUrl))
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudieron leer las fotografías.')
      setVista('imagen-invalida')
      return
    }
    setArchivos(nuevosArchivos)
    setVistasPrevias(nuevasVistas)
    setVistaPrevia(nuevasVistas[0] ?? null)
    setCalibraciones(reemplazar !== undefined
      ? calibraciones.map((valor, indice) => (indice === reemplazar ? { cm: '', px: '' } : valor))
      : agregar
        ? [...calibraciones.slice(0, archivos.length), ...seleccion.map(() => ({ cm: '', px: '' }))]
        : nuevosArchivos.map(() => ({ cm: '', px: '' })))
    if (registroEnEdicion) {
      setResultado(null)
    }
    setConfirmacionEdicion(null)
    setConfirmacionDuplicado(false)
    setConfirmacionVistas(false)
    setResultado(null)
    setMensajeError('')
    setAvisoAnalisis(nuevosArchivos.length < cantidadFotos
      ? 'Toma o importa la fotografía del lado opuesto del mismo fruto.'
      : cantidadFotos === 2
        ? 'Verifica que ambas vistas sean lados opuestos y complementarios, sin superposición.'
        : '')
    setVista(nuevosArchivos.length === cantidadFotos ? 'revision' : 'captura')
  }

  const analizar = async (duplicadoAceptado = confirmacionDuplicado) => {
    if (archivos.length !== cantidadFotos) {
      setMensajeError(`Selecciona exactamente ${cantidadFotos === 1 ? 'una fotografía' : `${cantidadFotos} fotografías`} para continuar.`)
      return
    }
    if (!validarDatosAlmacenamiento()) return
    const calibracionesActivas = calibraciones.slice(0, cantidadFotos)
    if (calibracionesActivas.some(({ cm, px }) => (
      Boolean(cm.trim()) !== Boolean(px.trim())
      || (cm.trim() && (
        !Number.isFinite(Number(cm))
        || !Number.isFinite(Number(px))
        || Number(cm) <= 0
        || Number(px) <= 0
      ))
    ))) {
      setMensajeError('Cada referencia debe tener longitud en cm y en píxeles, ambas mayores que cero.')
      return
    }
    if (archivos.length === 2) {
      const [primero, segundo] = await Promise.all(archivos.map((file) => file.arrayBuffer()))
      const a = new Uint8Array(primero)
      const b = new Uint8Array(segundo)
      const iguales = a.length === b.length && a.every((byte, index) => byte === b[index])
      if (iguales && !duplicadoAceptado) {
        setAvisoAnalisis('Las fotografías seleccionadas son idénticas. Se contará una sola vista; confirma para continuar o reemplaza una de ellas.')
        setVista('revision')
        return
      }
    }
    setCargando(true)
    setMensajeError('')
    setAvisoAnalisis('')
    setVista('procesando')

    const datos = new FormData()
    datos.append('fruto', fruto)
    datos.append('tipo_tejido', tejido)
    const factores: number[] = []
    for (const file of archivos) {
      const { blob, factor } = await prepararParaEnvio(file)
      factores.push(factor)
      datos.append('imagenes', blob, blob === file ? file.name : 'foto.jpg')
    }
    if (calibracionesActivas.some(({ cm, px }) => cm.trim() && px.trim())) {
      datos.append('calibraciones_json', JSON.stringify(calibracionesActivas.map(({ cm, px }, indice) => ({
        cm: cm.trim() ? Number(cm) : null,
        px: px.trim() ? Number(px) * (factores[indice] ?? 1) : null,
      }))))
    }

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
        || typeof body.grado !== 'number'
        || typeof body.imagen_resaltada !== 'string'
        || !Array.isArray(body.vistas)
      ) {
        throw new Error('El servidor devolvió un resultado incompleto.')
      }
      const vistas = (body.vistas as VistaAnalisis[]).map((vista) => ({
        ...vista,
        cm_por_px: typeof vista.cm_por_px === 'number' ? vista.cm_por_px : null,
      }))
      const nuevoResultado: Resultado = {
        porcentaje: body.porcentaje,
        grado: clasificarGrado(body.porcentaje, fruto),
        imagen_resaltada: body.imagen_resaltada,
        metodo: body.metodo === 'yolo-seg' ? 'yolo-seg' : 'opencv',
        fecha: new Date().toLocaleString('es-MX'),
        area_total_px: Number(body.area_total_px),
        area_danio_px: Number(body.area_danio_px),
        area_total_cm2: typeof body.area_total_cm2 === 'number' ? body.area_total_cm2 : null,
        area_danio_cm2: typeof body.area_danio_cm2 === 'number' ? body.area_danio_cm2 : null,
        tamano_ancho_cm: typeof body.tamano_ancho_cm === 'number' ? body.tamano_ancho_cm : null,
        tamano_alto_cm: typeof body.tamano_alto_cm === 'number' ? body.tamano_alto_cm : null,
        calibracion_disponible: body.calibracion_disponible === true,
        calibracion_cm: typeof body.calibracion_cm === 'number' ? body.calibracion_cm : null,
        calibracion_px: typeof body.calibracion_px === 'number' ? body.calibracion_px : null,
        posible_duplicado: body.posible_duplicado === true,
        vistas_contadas: Array.isArray(body.vistas_contadas) ? body.vistas_contadas.map(Number) : vistas.map((_, index) => index),
        vistas,
        frutoAnalizado: fruto,
        tipoTejido: tejido,
      }
      setResultado(nuevoResultado)
      setConfirmacionEdicion(null)
      const posiblesVistasSuperpuestas = body.posible_duplicado === true && archivos.length === 2
        && Array.isArray(body.vistas_contadas) && body.vistas_contadas.length > 1
      setConfirmacionVistas(posiblesVistasSuperpuestas)
      setAvisoAnalisis(body.posible_duplicado === true && archivos.length === 2
        ? 'Las vistas parecen similares. Revisa la advertencia antes de guardar; si se superponen, reemplaza una foto.'
        : '')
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

  const guardarAnalisis = async (resultadoGuardar = resultado, mantenerEditor = false) => {
    if (!resultadoGuardar || !vistaPrevia || !usuario) return
    if (!validarDatosAlmacenamiento()) return
    if (confirmacionVistas) {
      setMensajeError('Confirma primero que las fotografías muestran lados complementarios y sin superposición.')
      return
    }
    setCargando(true)
    setMensajeError('')
    try {
      const fotos = await Promise.all(archivos.map(archivoComoDataUrl))
      const id = registroEnEdicion ?? `ESC-${new Date().toISOString().replace(/\D/g, '').slice(0, 12)}-${crypto.randomUUID().slice(0, 8)}`
      const anterior = registros.find((registro) => registro.id === id)
      const registroLocal: Registro = {
        ...anterior,
        id,
        ownerId: usuario.id,
        fruto,
        tipoTejido: tejido,
        tratamientoId: Number(tratamientoId),
        tratamientoNombre: tratamientos.find((tratamiento) => tratamiento.id === Number(tratamientoId))?.nombre ?? null,
        temperaturaC: Number(temperaturaC),
        diasAlmacenamiento: Number(diasAlmacenamiento),
        etiqueta: etiqueta.trim(),
        comentarioTratamiento: comentarioTratamiento.trim() || null,
        porcentaje: resultadoGuardar.porcentaje,
        grado: clasificarGrado(resultadoGuardar.porcentaje, fruto),
        fecha: new Date().toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' }),
        fechaMs: Date.now(),
        imagen: fotos[0],
        imagenResaltada: resultadoGuardar.vistas[0]?.imagen_resaltada ?? resultadoGuardar.imagen_resaltada,
        metodo: resultadoGuardar.metodo,
        fotos,
        resultadoCompleto: resultadoGuardar,
        areaTotalCm2: resultadoGuardar.area_total_cm2,
        areaDanioCm2: resultadoGuardar.area_danio_cm2,
        tamanoAnchoCm: resultadoGuardar.tamano_ancho_cm,
        tamanoAltoCm: resultadoGuardar.tamano_alto_cm,
        calibracionDisponible: resultadoGuardar.calibracion_disponible,
      }
      const datos = new FormData()
      datos.append('fruto', fruto)
      datos.append('tipo_tejido', tejido)
      datos.append('resultado_json', JSON.stringify(resultadoGuardar))
      datos.append('tratamiento_id', tratamientoId)
      datos.append('temperatura_c', temperaturaC)
      datos.append('dias_almacenamiento', diasAlmacenamiento)
      datos.append('etiqueta', etiqueta.trim())
      datos.append('comentario_tratamiento', comentarioTratamiento.trim())
      // Misma reducción que al analizar: Vercel rechaza peticiones de más de 4.5 MB (error 413).
      for (const archivo of archivos) {
        const { blob } = await prepararParaEnvio(archivo)
        datos.append('imagenes', blob, blob === archivo ? archivo.name : 'foto.jpg')
      }
      const serverId = anterior?.serverId
      const persistido = await peticionConSesion<Registro>(
        serverId ? `/api/analisis/${serverId}` : '/api/analisis',
        { metodo: serverId ? 'PATCH' : 'POST', cuerpo: datos },
      )
      let resultadoLocal = resultadoGuardar
      const resultadoRemoto = persistido.resultadoCompleto
      if (resultadoRemoto) {
        try {
          resultadoLocal = {
            ...resultadoGuardar,
            imagen_resaltada: await imagenComoDataUrl(resultadoRemoto.imagen_resaltada),
            vistas: await Promise.all(resultadoGuardar.vistas.map(async (vista, index) => ({
              ...vista,
              imagen_resaltada: await imagenComoDataUrl(
                resultadoRemoto.vistas[index]?.imagen_resaltada ?? vista.imagen_resaltada,
              ),
            }))),
          }
        } catch (error) {
          setMensajeError(`El análisis sí se guardó, pero no se pudo actualizar la imagen resaltada: ${error instanceof Error ? error.message : 'error al descargarla'}`)
        }
      }
      const registro: Registro = {
        ...registroLocal,
        ...persistido,
        imagen: fotos[0],
        imagenResaltada: resultadoLocal.vistas[0]?.imagen_resaltada ?? resultadoLocal.imagen_resaltada,
        fotos,
        resultadoCompleto: resultadoLocal,
      }
      await guardarHistorialLocal(registro)
      setRegistros((actuales) => [registro, ...actuales.filter((existente) => existente.id !== id)])
      setRegistroSeleccionado(registro.id)
      setConfirmacionEdicion(null)
      setConfirmacionVistas(false)
      if (mantenerEditor) {
        setRegistroEnEdicion(registro.id)
        setResultado(resultadoLocal)
        setVista('editor')
      } else {
        setRegistroEnEdicion(null)
        // El análisis quedó guardado: el siguiente "Nuevo análisis" empieza en blanco
        vaciarFormularioAnalisis()
        setVista('guardado')
      }
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudo guardar el análisis.')
    } finally {
      setCargando(false)
    }
  }

  // El Excel (tabla con formato, resumen y gráficas con desviación estándar) lo arma el backend.
  const exportar = async (registrosAExportar = registrosFiltrados) => {
    setExportando(true)
    setErrorExportacion('')
    try {
      const filas = registrosAExportar.map((registro) => ({
        id: registro.id,
        etiqueta: registro.etiqueta ?? null,
        fruto: registro.fruto,
        tipo_tejido: registro.tipoTejido ?? null,
        tratamiento: registro.tratamientoNombre ?? null,
        comentario_tratamiento: registro.comentarioTratamiento ?? null,
        resultados: registro.resultados ?? null,
        temperatura_c: registro.temperaturaC ?? null,
        dias_almacenamiento: registro.diasAlmacenamiento ?? null,
        porcentaje: registro.porcentaje,
        grado: gradoDe(registro),
        fecha_ms: registro.fechaMs ?? null,
        fecha: registro.fecha,
      }))
      const archivo = await peticionConSesion<Blob>('/api/analisis/exportar', { metodo: 'POST', cuerpo: { filas }, formato: 'blob' })
      const nombre = `escala_${new Date().toISOString().slice(0, 10)}.xlsx`
      const url = URL.createObjectURL(archivo)
      const enlace = document.createElement('a')
      enlace.href = url
      enlace.download = nombre
      enlace.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
      setExportInfo({ nombre, cantidad: filas.length })
      setVista('exportacion')
    } catch (error) {
      setErrorExportacion(error instanceof Error ? error.message : 'No se pudo generar el archivo de Excel.')
    } finally {
      setExportando(false)
    }
  }

  // Deja el formulario de análisis en blanco (fotos, resultado y datos de almacenamiento)
  const vaciarFormularioAnalisis = () => {
    setVistaPrevia(null)
    setArchivos([])
    setVistasPrevias([])
    setResultado(null)
    setConfirmacionEdicion(null)
    setConfirmacionDuplicado(false)
    setConfirmacionVistas(false)
    setRegistroEnEdicion(null)
    setTratamientoId('')
    setTemperaturaC('')
    setDiasAlmacenamiento('')
    setEtiqueta('')
    setComentarioTratamiento('')
    setCalibraciones([{ cm: '', px: '' }, { cm: '', px: '' }])
    setUltimaVistaAnalisis('captura')
    setSeccionCaptura('preparacion')
  }

  // Empieza un análisis desde cero (descarta el que esté en curso)
  const iniciarAnalisis = () => {
    vaciarFormularioAnalisis()
    setAvisoAnalisis('')
    setMensajeError('')
    setVista('captura')
  }

  // Hay un análisis sin guardar si ya se cargó una foto o se escribió algún dato
  const hayAnalisisEnCurso = archivos.length > 0 || resultado !== null || registroEnEdicion !== null
    || Boolean(etiqueta.trim() || comentarioTratamiento.trim() || tratamientoId || temperaturaC || diasAlmacenamiento)

  // Si hay un análisis a medias (o se está procesando/guardando), el navegador pide confirmación
  // antes de recargar, cerrar la pestaña o salir a otra página.
  const proteccionSalida = estadoSesion !== 'anonimo' && (hayAnalisisEnCurso || vista === 'procesando' || cargando)
  useEffect(() => {
    if (!proteccionSalida) return
    const avisar = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      // Necesario para Chrome/Edge antiguos y Safari
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', avisar)
    return () => window.removeEventListener('beforeunload', avisar)
  }, [proteccionSalida])

  // Botones de navegación "Nuevo análisis": si hay uno a medias, regresa a él en lugar de borrarlo
  const abrirAnalisis = () => {
    if (!hayAnalisisEnCurso) {
      iniciarAnalisis()
      return
    }
    setVista(ultimaVistaAnalisis)
  }

  const validarDatosAlmacenamiento = () => {
    const temperatura = Number(temperaturaC)
    const dias = Number(diasAlmacenamiento)
    if (!etiqueta.trim()) {
      setMensajeError('Escribe la etiqueta del fruto para identificar la muestra.')
      return false
    }
    if (etiqueta.trim().length > 60 || comentarioTratamiento.trim().length > 1000) {
      setMensajeError('La etiqueta admite 60 caracteres y los comentarios 1000.')
      return false
    }
    if (!tratamientoId || !tratamientos.some((tratamiento) => tratamiento.id === Number(tratamientoId))) {
      setMensajeError('Selecciona un tratamiento antes de continuar.')
      return false
    }
    if (!temperaturaC.trim() || !Number.isFinite(temperatura) || temperatura < -273.15 || temperatura > 9999.99) {
      setMensajeError('Ingresa una temperatura válida entre -273.15 °C y 9999.99 °C.')
      return false
    }
    if (!/^\d+$/.test(diasAlmacenamiento) || !Number.isSafeInteger(dias) || dias > 2_147_483_647) {
      setMensajeError('Ingresa los días de almacenamiento como un entero no negativo.')
      return false
    }
    return true
  }

  const crearTratamiento = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setMensajeTratamientos('')
    try {
      const creado = await peticionConSesion<Tratamiento>('/api/tratamientos', {
        metodo: 'POST',
        cuerpo: { nombre: tratamientoNombreNuevo },
      })
      setTratamientos((actuales) => [...actuales, { usos: 0, ...creado }].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')))
      setTratamientoNombreNuevo('')
      setTratamientoId(String(creado.id))
      setMensajeTratamientos(`Tratamiento "${creado.nombre}" agregado.`)
    } catch (error) {
      setMensajeTratamientos(error instanceof Error ? error.message : 'No se pudo agregar el tratamiento.')
    }
  }

  const guardarEdicionTratamiento = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!tratamientoEditando) return
    setMensajeTratamientos('')
    try {
      const editado = await peticionConSesion<Tratamiento>(`/api/tratamientos/${tratamientoEditando.id}`, {
        metodo: 'PATCH',
        cuerpo: { nombre: tratamientoEditando.nombre },
      })
      setTratamientos((actuales) => actuales.map((t) => t.id === editado.id ? editado : t).sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')))
      // Los análisis que lo usan muestran el nombre corregido
      setRegistros((actuales) => actuales.map((r) => r.tratamientoId === editado.id ? { ...r, tratamientoNombre: editado.nombre } : r))
      setTratamientoEditando(null)
      setMensajeTratamientos(`Tratamiento "${editado.nombre}" actualizado.`)
    } catch (error) {
      setMensajeTratamientos(error instanceof Error ? error.message : 'No se pudo actualizar el tratamiento.')
    }
  }

  const eliminarTratamiento = async (tratamiento: Tratamiento) => {
    setMensajeTratamientos('')
    try {
      await peticionConSesion<null>(`/api/tratamientos/${tratamiento.id}`, { metodo: 'DELETE' })
      setTratamientos((actuales) => actuales.filter((t) => t.id !== tratamiento.id))
      if (tratamientoId === String(tratamiento.id)) setTratamientoId('')
      setMensajeTratamientos(`Tratamiento "${tratamiento.nombre}" eliminado.`)
    } catch (error) {
      setMensajeTratamientos(error instanceof Error ? error.message : 'No se pudo eliminar el tratamiento.')
    } finally {
      setTratamientoPorEliminar(null)
    }
  }

  // Resultados obtenidos tras el tratamiento: se guardan aparte, sin reenviar las fotos
  const guardarResultados = async (registro: Registro, texto: string) => {
    if (!registro.serverId) throw new Error('Este análisis no está guardado en el servidor.')
    const respuesta = await peticionConSesion<{ resultados: string | null; resultadosActualizadosEn: string | null }>(
      `/api/analisis/${registro.serverId}/resultados`,
      { metodo: 'PATCH', cuerpo: { resultados: texto } },
    )
    const actualizado: Registro = { ...registro, ...respuesta }
    setRegistros((actuales) => actuales.map((r) => r.id === registro.id ? actualizado : r))
    if (registroEnCacheLocal(registro)) await guardarHistorialLocal(actualizado)
  }

  const repetirCaptura = () => {
    if (registroEnEdicion) {
      setRegistroSeleccionado(registroEnEdicion)
      // Se abandona la edición: se limpian fotos y resultado para no dejar un "análisis en curso"
      vaciarFormularioAnalisis()
      setVista('detalle')
      return
    }
    setVistaPrevia(null)
    setArchivos([])
    setVistasPrevias([])
    setResultado(null)
    setMensajeError('')
    setVista('captura')
  }

  const reconstruirResaltadoLocal = async (registro: Registro): Promise<Registro> => {
    const resultadoGuardado = registro.resultadoCompleto
    if (!resultadoGuardado || !registro.fotos?.length) return registro
    const vistas = await Promise.all(resultadoGuardado.vistas.map(async (vista, index) => {
      const [original, mascaraDanio, mascaraFruto] = await Promise.all([
        cargarImagen(registro.fotos?.[index] ?? registro.imagen ?? ''),
        cargarImagen(vista.mascara_danio),
        cargarImagen(vista.mascara_fruto),
      ])
      const aCanvas = (imagen: HTMLImageElement) => {
        const canvas = document.createElement('canvas')
        canvas.width = imagen.naturalWidth
        canvas.height = imagen.naturalHeight
        const contexto = canvas.getContext('2d')
        if (!contexto) throw new Error('No se pudo reconstruir la vista del análisis.')
        contexto.drawImage(imagen, 0, 0)
        return canvas
      }
      return {
        ...vista,
        imagen_resaltada: await resaltarMascara(
          original.src,
          aCanvas(mascaraDanio),
          aCanvas(mascaraFruto),
        ),
      }
    }))
    const resultadoCompleto = {
      ...resultadoGuardado,
      vistas,
      imagen_resaltada: vistas[0]?.imagen_resaltada ?? resultadoGuardado.imagen_resaltada,
    }
    return {
      ...registro,
      imagenResaltada: resultadoCompleto.imagen_resaltada,
      resultadoCompleto,
    }
  }

  const irARegistro = async (registro: Registro, desdeHistorial = true) => {
    try {
      let seleccionado = registro
      if (registro.serverId && !registroEnCacheLocal(registro)) {
        seleccionado = await peticionConSesion<Registro>(`/api/analisis/${registro.serverId}`)
        setRegistros((actuales) => actuales.map((item) => item.id === seleccionado.id ? seleccionado : item))
      } else {
        seleccionado = await reconstruirResaltadoLocal(registro)
        await guardarHistorialLocal(seleccionado)
        setRegistros((actuales) => actuales.map((item) => item.id === seleccionado.id ? seleccionado : item))
      }
      setRegistroSeleccionado(seleccionado.id)
      setDetalleDesdeHistorial(desdeHistorial)
      setMensajeError('')
      setVista('detalle')
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudo abrir el análisis.')
    }
  }

  const editarRegistro = async (registro: Registro) => {
    try {
      const completo = registro.serverId && !registroEnCacheLocal(registro)
        ? await peticionConSesion<Registro>(`/api/analisis/${registro.serverId}`)
        : registro
      if (!completo.resultadoCompleto || !completo.fotos?.length) {
        setMensajeError('Este registro no tiene imágenes ni máscara editables.')
        return
      }
      const fotos = await Promise.all(completo.fotos.map(imagenComoDataUrl))
      const resultadoRegistro: Resultado = {
        ...completo.resultadoCompleto,
        imagen_resaltada: await imagenComoDataUrl(completo.resultadoCompleto.imagen_resaltada),
        vistas: await Promise.all(completo.resultadoCompleto.vistas.map(async (vista) => ({
          ...vista,
          imagen_resaltada: await imagenComoDataUrl(vista.imagen_resaltada),
          mascara_fruto: await imagenComoDataUrl(vista.mascara_fruto),
          mascara_danio: await imagenComoDataUrl(vista.mascara_danio),
        }))),
      }
      setFruto(completo.fruto)
      setTejido(completo.tipoTejido ?? (completo.fruto === 'jitomate' ? 'exterior' : 'cascara'))
      setTratamientoId(completo.tratamientoId ? String(completo.tratamientoId) : '')
      setTemperaturaC(completo.temperaturaC === null || completo.temperaturaC === undefined ? '' : String(completo.temperaturaC))
      setDiasAlmacenamiento(completo.diasAlmacenamiento === null || completo.diasAlmacenamiento === undefined ? '' : String(completo.diasAlmacenamiento))
      setEtiqueta(completo.etiqueta ?? '')
      setComentarioTratamiento(completo.comentarioTratamiento ?? '')
      setArchivos(fotos.map(dataUrlComoArchivo))
      setVistasPrevias(fotos)
      setVistaPrevia(fotos[0])
      setResultado(resultadoRegistro)
      setCalibraciones([{ cm: '', px: '' }, { cm: '', px: '' }])
      setRegistroSeleccionado(completo.id)
      setRegistroEnEdicion(completo.id)
      setConfirmacionDuplicado(false)
      setConfirmacionVistas(false)
      if (completo !== registro) {
        setRegistros((actuales) => actuales.map((item) => item.id === completo.id ? completo : item))
      }
      setVistaEditor(0)
      setObjetivoEditor('danio')
      setConfirmacionEdicion(null)
      setConfirmacionVistas(false)
      setVista('editor')
      setMensajeError('')
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudieron cargar las imágenes privadas.')
    }
  }

  const editarResultadoActual = () => {
    if (!resultado) return
    setVistaEditor(0)
    setObjetivoEditor('danio')
    setConfirmacionEdicion(null)
    setVista('editor')
  }

  const pintarMascara = (event: PointerEvent<HTMLCanvasElement>) => {
    if (!trazoActivo.current) return
    const canvas = event.currentTarget
    const rect = canvas.getBoundingClientRect()
    const contexto = canvas.getContext('2d')
    if (!contexto) return
    contexto.globalCompositeOperation = herramientaEditor === 'borrador'
      ? 'destination-out'
      : objetivoEditor === 'danio' ? 'destination-over' : 'source-over'
    contexto.fillStyle = objetivoEditor === 'danio' ? 'rgba(255, 0, 0, 0.78)' : '#1ac97a'
    contexto.beginPath()
    contexto.arc(
      (event.clientX - rect.left) * canvas.width / rect.width,
      (event.clientY - rect.top) * canvas.height / rect.height,
      tamanoPincel / 2,
      0,
      Math.PI * 2,
    )
    contexto.fill()
    if (objetivoEditor === 'danio' && mascaraRecorteDanio.current) {
      contexto.globalCompositeOperation = 'destination-in'
      contexto.drawImage(mascaraRecorteDanio.current, 0, 0, canvas.width, canvas.height)
    }
    contexto.globalCompositeOperation = 'source-over'
  }

  const comenzarTrazo = (event: PointerEvent<HTMLCanvasElement>) => {
    trazoActivo.current = true
    setConfirmacionEdicion(null)
    event.currentTarget.setPointerCapture(event.pointerId)
    pintarMascara(event)
  }

  const terminarTrazo = () => {
    if (!trazoActivo.current) return
    trazoActivo.current = false
    const canvas = canvasEditor.current
    if (!canvas) return
    const snapshot = canvas.toDataURL('image/png')
    const base = historialMascara.slice(0, posicionMascara + 1)
    if (base.at(-1) === snapshot) return
    const nuevoHistorial = [...base, snapshot]
    setHistorialMascara(nuevoHistorial)
    setPosicionMascara(nuevoHistorial.length - 1)
  }

  const restaurarMascara = async (posicion: number) => {
    const canvas = canvasEditor.current
    if (!canvas || !historialMascara[posicion]) return
    try {
      const imagen = await cargarImagen(historialMascara[posicion])
      const contexto = canvas.getContext('2d')
      contexto?.clearRect(0, 0, canvas.width, canvas.height)
      contexto?.drawImage(imagen, 0, 0)
      setPosicionMascara(posicion)
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudo restaurar la máscara.')
    }
  }

  const guardarMascaraEditada = async () => {
    const canvas = canvasEditor.current
    if (!canvas || !resultado) return
    try {
      const overlay = canvas.getContext('2d')?.getImageData(0, 0, canvas.width, canvas.height)
      if (!overlay) throw new Error('No se pudo leer la máscara editada.')
      const vistaActual = resultado.vistas[vistaEditor]
      const leerMascara = async (url: string) => {
        const imagen = await cargarImagen(url)
        const auxiliar = document.createElement('canvas')
        auxiliar.width = canvas.width
        auxiliar.height = canvas.height
        const contexto = auxiliar.getContext('2d')
        if (!contexto) throw new Error('No se pudo preparar una máscara.')
        contexto.drawImage(imagen, 0, 0, canvas.width, canvas.height)
        return contexto.getImageData(0, 0, canvas.width, canvas.height)
      }
      const [frutoExistente, danioExistente] = await Promise.all([
        leerMascara(vistaActual.mascara_fruto),
        leerMascara(vistaActual.mascara_danio),
      ])
      const cantidadPixeles = canvas.width * canvas.height
      const pixelesFruto = new Uint8Array(cantidadPixeles)
      const pixelesDanio = new Uint8Array(cantidadPixeles)
      for (let pixel = 0; pixel < cantidadPixeles; pixel += 1) {
        const indice = pixel * 4
        pixelesFruto[pixel] = objetivoEditor === 'fruto'
          ? Number(overlay.data[indice + 3] > 127)
          : Number(frutoExistente.data[indice] > 127 && frutoExistente.data[indice + 3] > 127)
        pixelesDanio[pixel] = objetivoEditor === 'danio'
          ? Number(overlay.data[indice + 3] > 127)
          : Number(danioExistente.data[indice] > 127 && danioExistente.data[indice + 3] > 127)
        if (!pixelesFruto[pixel]) pixelesDanio[pixel] = 0
      }

      const crearMascara = (pixeles: Uint8Array) => {
        const lienzo = document.createElement('canvas')
        lienzo.width = canvas.width
        lienzo.height = canvas.height
        const contexto = lienzo.getContext('2d')
        if (!contexto) throw new Error('No se pudo preparar una máscara.')
        const salida = contexto.createImageData(canvas.width, canvas.height)
        let area = 0
        let minimoX = canvas.width
        let minimoY = canvas.height
        let maximoX = -1
        let maximoY = -1
        for (let pixel = 0; pixel < cantidadPixeles; pixel += 1) {
          if (!pixeles[pixel]) continue
          const x = pixel % canvas.width
          const y = Math.floor(pixel / canvas.width)
          const indice = pixel * 4
          salida.data[indice] = 255
          salida.data[indice + 1] = 255
          salida.data[indice + 2] = 255
          salida.data[indice + 3] = 255
          area += 1
          minimoX = Math.min(minimoX, x)
          minimoY = Math.min(minimoY, y)
          maximoX = Math.max(maximoX, x)
          maximoY = Math.max(maximoY, y)
        }
        contexto.putImageData(salida, 0, 0)
        return {
          canvas: lienzo,
          area,
          ancho: maximoX >= minimoX ? maximoX - minimoX + 1 : 0,
          alto: maximoY >= minimoY ? maximoY - minimoY + 1 : 0,
        }
      }
      const mascaraFruto = crearMascara(pixelesFruto)
      const mascaraDanio = crearMascara(pixelesDanio)
      if (!mascaraFruto.area) throw new Error('El contorno del fruto no puede quedar vacío.')
      const resaltada = await resaltarMascara(vistasPrevias[vistaEditor], mascaraDanio.canvas, mascaraFruto.canvas)
      const vistas = resultado.vistas.map((vista, indice) => indice === vistaEditor
        ? {
          ...vista,
          area_total_px: mascaraFruto.area,
          area_danio_px: mascaraDanio.area,
          ancho_fruto_px: mascaraFruto.ancho,
          alto_fruto_px: mascaraFruto.alto,
          porcentaje: mascaraFruto.area ? mascaraDanio.area / mascaraFruto.area * 100 : 0,
          mascara_fruto: mascaraFruto.canvas.toDataURL('image/png'),
          mascara_danio: mascaraDanio.canvas.toDataURL('image/png'),
          imagen_resaltada: resaltada,
        }
        : vista)
      const contadas = resultado.vistas_contadas
      const areaTotalPx = contadas.reduce((total, indice) => total + vistas[indice].area_total_px, 0)
      const areaDaniadaPx = contadas.reduce((total, indice) => total + vistas[indice].area_danio_px, 0)
      let areaTotalCm2: number | null = null
      let areaDanioCm2: number | null = null
      let anchoCm: number | null = null
      let altoCm: number | null = null
      const areas = contadas.map((indice) => {
        const vista = vistas[indice]
        const cmPorPx = vista.cm_por_px ?? (
          resultado.calibracion_cm && resultado.calibracion_px
            ? resultado.calibracion_cm / (resultado.calibracion_px * vista.escala_imagen)
            : null
        )
        if (!cmPorPx) return null
        return {
          total: vista.area_total_px * cmPorPx ** 2,
          danio: vista.area_danio_px * cmPorPx ** 2,
          ancho: vista.ancho_fruto_px * cmPorPx,
          alto: vista.alto_fruto_px * cmPorPx,
        }
      })
      if (areas.every((area) => area !== null)) {
        const areasCalibradas = areas.filter((area) => area !== null)
        areaTotalCm2 = Number(areasCalibradas.reduce((total, area) => total + area.total, 0).toFixed(2))
        areaDanioCm2 = Number(areasCalibradas.reduce((total, area) => total + area.danio, 0).toFixed(2))
        anchoCm = Number(Math.max(...areasCalibradas.map((area) => area.ancho)).toFixed(2))
        altoCm = Number(Math.max(...areasCalibradas.map((area) => area.alto)).toFixed(2))
      }
      const porcentajesVista = contadas.map((indice) => (
        vistas[indice].area_danio_px / vistas[indice].area_total_px * 100
      ))
      const porcentaje = porcentajesVista.length
        ? Number((porcentajesVista.reduce((total, actual) => total + actual, 0) / porcentajesVista.length).toFixed(2))
        : 0
      const actualizado: Resultado = {
        ...resultado,
        vistas,
        porcentaje,
        grado: clasificarGrado(porcentaje, fruto),
        area_total_px: areaTotalPx,
        area_danio_px: areaDaniadaPx,
        area_total_cm2: areaTotalCm2,
        area_danio_cm2: areaDanioCm2,
        tamano_ancho_cm: anchoCm,
        tamano_alto_cm: altoCm,
        calibracion_disponible: areaTotalCm2 !== null,
        imagen_resaltada: vistas[0].imagen_resaltada,
      }
      setResultado(actualizado)
      setConfirmacionEdicion(actualizado)
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudieron guardar las zonas editadas.')
    }
  }

  const irA = (destino: Vista) => {
    // Salir de la edición de un registro guardado la descarta; si no, el menú seguiría
    // mostrando "Continuar análisis" con los datos de ese registro.
    if (registroEnEdicion && !VISTAS_EDICION.includes(destino)) {
      vaciarFormularioAnalisis()
    } else if (VISTAS_ANALISIS.includes(vista)) {
      setUltimaVistaAnalisis(vista)
    }
    if (destino !== 'recuperar-acceso') {
      setCodigoRecuperacionTelegramEnviado(false)
      setMetodoRecuperacion('correo')
    }
    if (destino !== 'inicio-sesion') {
      setCodigoLoginTelegramEnviado(false)
      setModoLogin('contrasena')
    }
    setVista(destino)
    setErrorAcceso('')
    setErroresCampo({})
    setContrasenaNueva('')
    setAvisoAcceso('')
  }

  const abrirTratamientos = () => {
    setTratamientoEditando(null)
    setTratamientoPorEliminar(null)
    irA('tratamientos')
    // Se recarga la lista para que el número de usos esté al día
    peticionConSesion<Tratamiento[]>('/api/tratamientos').then(setTratamientos).catch(() => undefined)
  }

  const salir = () => {
    cerrarSesion()
    setFotoPerfil(null)
    irA('inicio-sesion')
  }

  // Tras eliminar la cuenta se borra la copia local de este navegador (en el servidor se conservan: baja lógica)
  const cuentaEliminada = () => {
    registros.forEach((registro) => { void eliminarHistorialLocal(registro.id).catch(() => undefined) })
    setRegistros([])
    vaciarFormularioAnalisis()
    salir()
    setAvisoAcceso('Tu cuenta se eliminó. Gracias por usar Escala.')
  }

  const eliminarRegistro = async () => {
    if (!seleccionado) return
    try {
      if (seleccionado.serverId) {
        await peticionConSesion<void>(`/api/analisis/${seleccionado.serverId}`, { metodo: 'DELETE' })
      }
      await eliminarHistorialLocal(seleccionado.id)
      setRegistros((actuales) => actuales.filter((registro) => registro.id !== seleccionado.id))
      setRegistroSeleccionado('')
      setVista('historial')
    } catch (error) {
      setMensajeError(error instanceof Error ? error.message : 'No se pudo eliminar el análisis.')
    }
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
    setCorreoAcceso(correo.trim())
    setReenvioMensaje('')
    void enviarAcceso(validarLogin(correo, contrasena), () => iniciarSesion(correo, contrasena))
  }

  const entrarConGoogle = (credencial: string) => {
    setCorreoAcceso('')
    setReenvioMensaje('')
    void enviarAcceso({}, () => iniciarSesionConGoogle(credencial))
  }

  const enviarCodigoLoginTelegram = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const correo = String(new FormData(event.currentTarget).get('correo') ?? '').trim()
    const errorCorreo = validarCorreo(correo)
    if (errorCorreo) {
      setErroresCampo({ correo: errorCorreo })
      setErrorAcceso('')
      return
    }
    void enviarAcceso({}, () => solicitarCodigoLoginTelegram(correo), () => {
      setCorreoLoginTelegram(correo)
      setCodigoLoginTelegramEnviado(true)
      setAvisoAcceso('Si la cuenta tiene Telegram verificado, recibirás un código en ese chat.')
    })
  }

  const confirmarLoginTelegram = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const codigo = String(new FormData(event.currentTarget).get('codigo') ?? '').trim()
    if (!/^\d{6}$/.test(codigo)) {
      setErroresCampo({ codigo: 'Escribe el código de 6 dígitos.' })
      setErrorAcceso('')
      return
    }
    void enviarAcceso({}, async () => {
      const respuesta = await iniciarSesionTelegram(correoLoginTelegram, codigo)
      renovarSesion(respuesta)
    }, () => irA('inicio'))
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
    let creado: Awaited<ReturnType<typeof registrar>> | null = null
    void enviarAcceso(validarRegistro(campos), async () => { creado = await registrar(campos) }, () => {
      if (creado && !creado.verificado) {
        setCorreoAcceso(campos.correo.trim())
        setReenvioMensaje('')
        irA('verifica-correo')
      } else irA('inicio')
    })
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

  const enviarCodigoRecuperacionTelegram = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const correo = String(new FormData(event.currentTarget).get('correo') ?? '').trim()
    const errorCorreo = validarCorreo(correo)
    if (errorCorreo) {
      setErroresCampo({ correo: errorCorreo })
      setErrorAcceso('')
      return
    }
    void enviarAcceso({}, () => solicitarCodigoRecuperacionTelegram(correo), () => {
      setCorreoRecuperacionTelegram(correo)
      setCodigoRecuperacionTelegramEnviado(true)
      setAvisoAcceso('Si la cuenta tiene Telegram verificado, recibirás un código en ese chat.')
    })
  }

  const confirmarRecuperacionTelegram = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    const codigo = String(datos.get('codigo') ?? '').trim()
    const contrasena = String(datos.get('contrasena') ?? '')
    const confirmacion = String(datos.get('confirmacion') ?? '')
    const errores: ErroresFormulario<string> = validarNuevaContrasena(contrasena, confirmacion)
    if (!/^\d{6}$/.test(codigo)) errores.codigo = 'Escribe el código de 6 dígitos.'
    void enviarAcceso(errores, () => restablecerContrasenaTelegram(correoRecuperacionTelegram, codigo, contrasena), () => {
      cerrarSesion()
      irA('inicio-sesion')
      setAvisoAcceso('Tu contraseña se actualizó. Inicia sesión con la nueva.')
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
    || vista === 'verifica-correo'
    || vista === 'revisa-correo'
    || vista === 'nueva-contrasena'

  return (
    <main className={`app-shell${esAcceso ? ' app-shell--auth' : ''}`}>
      {!esAcceso && (
        <aside className="sidebar">
          <button className="brand" onClick={() => irA('inicio')} aria-label="Ir al inicio">
            <img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" />
            <span>escala</span>
          </button>
          <nav className="sidebar-nav" aria-label="Navegación principal">
            {/* Solo la opción de la pantalla actual se pinta en blanco (clase "active" + aria-current) */}
            <button className={vista === 'inicio' ? 'active' : ''} aria-current={vista === 'inicio' ? 'page' : undefined} onClick={() => irA('inicio')}><span aria-hidden="true">⌂</span>Inicio</button>
            <button className={VISTAS_NUEVO_ANALISIS.includes(vista) ? 'active' : ''} aria-current={VISTAS_NUEVO_ANALISIS.includes(vista) ? 'page' : undefined} onClick={abrirAnalisis}><span aria-hidden="true">＋</span>{hayAnalisisEnCurso ? 'Continuar análisis' : 'Nuevo análisis'}</button>
            <button className={vista === 'historial' || vista === 'detalle' || vista === 'exportacion' ? 'active' : ''} aria-current={vista === 'historial' || vista === 'detalle' || vista === 'exportacion' ? 'page' : undefined} onClick={() => irA('historial')}><span aria-hidden="true">▤</span>Historial</button>
            <button className={vista === 'estadisticas' ? 'active' : ''} aria-current={vista === 'estadisticas' ? 'page' : undefined} onClick={() => irA('estadisticas')}><span aria-hidden="true">▥</span>Estadísticas</button>
            <button className={vista === 'tratamientos' ? 'active' : ''} aria-current={vista === 'tratamientos' ? 'page' : undefined} onClick={abrirTratamientos}><span aria-hidden="true">≋</span>Tratamientos</button>
          </nav>
          {esAdministrador && (
            <nav className="sidebar-nav sidebar-admin" aria-label="Administración">
              <p className="sidebar-caption sidebar-caption--admin">ADMINISTRACIÓN</p>
              <button className={vista === 'administracion' ? 'active' : ''} aria-current={vista === 'administracion' ? 'page' : undefined} onClick={() => irA('administracion')}>
                <span aria-hidden="true">✓</span>Administración
                {pendientesAdmin > 0 && <span className="insignia insignia--lateral" aria-label={pendientesAdmin === 1 ? '1 solicitud pendiente' : `${pendientesAdmin} solicitudes pendientes`}>{pendientesAdmin}</span>}
              </button>
            </nav>
          )}
          <div className="sidebar-profile">
            <button className={`sidebar-profile__link${vista === 'perfil' ? ' active' : ''}`} onClick={() => irA('perfil')} title="Ver perfil">
              <Avatar nombre={usuario?.nombre ?? ''} foto={fotoPerfil} />
              <span><strong>{usuario?.nombre}</strong><small>{usuario?.correo}</small></span>
            </button>
            <button onClick={salir} aria-label="Cerrar sesión" title="Cerrar sesión">Salir</button>
          </div>
        </aside>
      )}

      <section className="workspace">
        {!esAcceso && (
          <header className="topbar">
            <button className="mobile-brand" onClick={() => irA('inicio')} aria-label="Ir al inicio">
              <img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" />
              <span>escala</span>
            </button>
            <div className="breadcrumbs"><span>Laboratorio</span><span aria-hidden="true">/</span><strong>Supervisión y calidad</strong></div>
            <div className="header-actions">
              {eventoInstalar && !instalada && (
                <button className="install-trigger" onClick={() => void instalarApp()}>Instalar app</button>
              )}
            </div>
            <div className="topbar-institutional">
              <img src={logosTec} alt="Tecnológico Nacional de México · Instituto Tecnológico de Tepic" width="798" height="202" />
            </div>
            <button className="perfil-movil" onClick={() => irA('perfil')} aria-label="Mi perfil" title="Mi perfil">
              <Avatar nombre={usuario?.nombre ?? ''} foto={fotoPerfil} />
            </button>
          </header>
        )}
        {!esAcceso && (
          <div className="support-row">
            <div className="help-wrap">
              <button className="help-trigger" onClick={() => setAyudaAbierta((abierta) => !abierta)} aria-expanded={ayudaAbierta}>Soporte</button>
              {ayudaAbierta && (
                <div className="help-popover" role="dialog" aria-label="Soporte">
                  <strong>Consejos para la fotografía</strong>
                  <ul>
                    <li>Luz difusa y uniforme, sin reflejos ni sombras.</li>
                    <li>El fruto completo dentro del marco, a unos 30 cm.</li>
                    <li>Celular quieto para que la imagen salga enfocada.</li>
                    <li>Fondo liso y claro.</li>
                  </ul>
                  {!instalada && (
                    <small className="help-install">
                      {eventoInstalar
                        ? 'Puedes instalar Escala en este dispositivo con el botón "Instalar app".'
                        : esIphone
                          ? 'Para instalar Escala en iPhone, abre Compartir y elige "Agregar a pantalla de inicio".'
                          : 'Para instalar Escala, usa la opción "Instalar" del menú del navegador.'}
                    </small>
                  )}
                  <a className="button button--secondary" href={enlaceReporte(usuario?.nombre ?? '', usuario?.correo ?? '', vista, mensajeError)}>Reportar un problema</a>
                  <small>También puedes escribirnos a <a href={`mailto:${CORREO_SOPORTE}`}>{CORREO_SOPORTE}</a></small>
                  <div className="help-equipo">
                    <strong>Equipo de desarrollo</strong>
                    <ul>{AUTORES.map((autor) => <li key={autor}>{autor}</li>)}</ul>
                    <small>Contacto: <a href={`mailto:${CORREO_SOPORTE}`}>{CORREO_SOPORTE}</a></small>
                    <img className="help-logos" src={logosTec} alt="Tecnológico Nacional de México · Instituto Tecnológico de Tepic" width="798" height="202" loading="lazy" />
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

      {esAcceso && (
        <header className="institutional-header">
          <img src={logosTec} alt="Tecnológico Nacional de México · Instituto Tecnológico de Tepic" width="798" height="202" />
        </header>
      )}

      <div className={`page-content page-content--${vista}`}>
      {vista === 'inicio-sesion' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
          <p className="eyebrow">Laboratorio / Escala</p>
          <PageHeading title="Inicia sesión" subtitle="Accede a tu laboratorio para continuar." />
          {modoLogin === 'contrasena' ? (
            <form onSubmit={confirmarLogin} onInput={limpiarErrorCampo} noValidate>
              {avisoAcceso && !errorAcceso && <div className="notice notice--success" role="status">{avisoAcceso}</div>}
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              {errorAcceso.startsWith(TEXTO_SIN_VERIFICAR) && (
                <>
                  <button className="button button--secondary" type="button" onClick={() => void reenviarEnlace(correoAcceso)}>Reenviar enlace de verificación</button>
                  {reenvioMensaje && <div className="notice notice--success" role="status">{reenvioMensaje}</div>}
                </>
              )}
              <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
                <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" />
              </CampoAcceso>
              <CampoAcceso etiqueta="Contraseña" error={erroresCampo.contrasena}>
                <InputContrasena name="contrasena" autoComplete="current-password" placeholder="Tu contraseña" />
              </CampoAcceso>
              <button className="text-button auth-link" type="button" onClick={() => irA('recuperar-acceso')}>¿Olvidaste tu contraseña?</button>
              <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                {enviandoAcceso ? 'Iniciando sesión…' : 'Iniciar sesión'}
              </button>
            </form>
          ) : codigoLoginTelegramEnviado ? (
            <form onSubmit={confirmarLoginTelegram} onInput={limpiarErrorCampo} noValidate>
              {avisoAcceso && <div className="notice notice--success" role="status">{avisoAcceso}</div>}
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              <p>Cuenta: <strong>{correoLoginTelegram}</strong></p>
              <CampoAcceso etiqueta="Código de Telegram" error={erroresCampo.codigo}>
                <input name="codigo" inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
              </CampoAcceso>
              <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                {enviandoAcceso ? 'Validando…' : 'Iniciar sesión'}
              </button>
              <button className="button button--secondary" type="button" onClick={() => {
                setCodigoLoginTelegramEnviado(false); setAvisoAcceso(''); setErrorAcceso('')
              }}>Cambiar correo o reenviar código</button>
              <button className="text-button auth-link" type="button" onClick={() => irA('recuperar-acceso')}>¿Olvidaste tu contraseña?</button>
            </form>
          ) : (
            <form onSubmit={enviarCodigoLoginTelegram} onInput={limpiarErrorCampo} noValidate>
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
                <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" defaultValue={correoLoginTelegram} />
              </CampoAcceso>
              <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                {enviandoAcceso ? 'Enviando…' : 'Enviar código por Telegram'}
              </button>
              <button className="text-button auth-link" type="button" onClick={() => irA('recuperar-acceso')}>¿Olvidaste tu contraseña?</button>
            </form>
          )}
          {modoLogin === 'contrasena' && <BotonGoogle alRecibir={entrarConGoogle} />}
          <BotonTelegram
            modo={modoLogin}
            alCambiar={() => {
              setModoLogin(modoLogin === 'contrasena' ? 'telegram' : 'contrasena')
              setCodigoLoginTelegramEnviado(false); setAvisoAcceso(''); setErrorAcceso(''); setErroresCampo({})
            }}
          />
          {modoLogin === 'telegram' && !codigoLoginTelegramEnviado && (
            <small className="auth-nota">Para usar esta opción, primero confirma tu correo y vincula y verifica Telegram desde tu perfil.</small>
          )}
          <p className="auth-switch">¿Aún no tienes cuenta? <button className="text-button" onClick={() => irA('registro')}>Crear cuenta</button></p>
        </section>
      )}

      {vista === 'registro' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
          <p className="eyebrow">Laboratorio / Escala</p>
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
              ayuda={<RequisitosContrasena contrasena={contrasenaNueva} />}
            >
              <InputContrasena name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
                onChange={(event) => setContrasenaNueva(event.target.value)} />
            </CampoAcceso>
            <CampoAcceso etiqueta="Confirmar contraseña" error={erroresCampo.confirmacion}>
              <InputContrasena name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
            </CampoAcceso>
            <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
              {enviandoAcceso ? 'Creando cuenta…' : 'Crear cuenta'}
            </button>
          </form>
          <BotonGoogle alRecibir={entrarConGoogle} texto="signup_with" />
          <p className="auth-switch">¿Ya tienes cuenta? <button className="text-button" onClick={() => irA('inicio-sesion')}>Iniciar sesión</button></p>
        </section>
      )}

      {vista === 'recuperar-acceso' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
          <p className="eyebrow">Laboratorio / Escala</p>
          <PageHeading title="Recupera tu acceso" subtitle="Elige cómo quieres restablecer tu contraseña." />
          {telegramHabilitado && (
            <div className="auth-switch">
              <button className="text-button" type="button" onClick={() => {
                setMetodoRecuperacion('correo'); setCodigoRecuperacionTelegramEnviado(false); setErrorAcceso(''); setErroresCampo({})
              }}>Por correo</button>
              <button className="text-button" type="button" onClick={() => {
                setMetodoRecuperacion('telegram'); setCodigoRecuperacionTelegramEnviado(false); setErrorAcceso(''); setErroresCampo({})
              }}>Por Telegram</button>
            </div>
          )}
          {metodoRecuperacion === 'correo' || !telegramHabilitado ? (
            <form onSubmit={confirmarRecuperacion} onInput={limpiarErrorCampo} noValidate>
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
                <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" defaultValue={correoAcceso} />
              </CampoAcceso>
              <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                {enviandoAcceso ? 'Enviando…' : 'Enviar enlace'}
              </button>
            </form>
          ) : (
            <>
              {codigoRecuperacionTelegramEnviado ? (
                <form onSubmit={confirmarRecuperacionTelegram} onInput={limpiarErrorCampo} noValidate>
                  {avisoAcceso && <div className="notice notice--success" role="status">{avisoAcceso}</div>}
                  {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
                  <p>Cuenta: <strong>{correoRecuperacionTelegram}</strong></p>
                  <CampoAcceso etiqueta="Código de Telegram" error={erroresCampo.codigo}>
                    <input name="codigo" inputMode="numeric" autoComplete="one-time-code" maxLength={6} />
                  </CampoAcceso>
                  <CampoAcceso etiqueta="Nueva contraseña" error={erroresCampo.contrasena} ayuda={<RequisitosContrasena contrasena={contrasenaNueva} />}>
                    <InputContrasena name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
                      onChange={(event) => setContrasenaNueva(event.target.value)} />
                  </CampoAcceso>
                  <CampoAcceso etiqueta="Confirmar contraseña" error={erroresCampo.confirmacion}>
                    <InputContrasena name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
                  </CampoAcceso>
                  <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                    {enviandoAcceso ? 'Guardando…' : 'Cambiar contraseña'}
                  </button>
                  <button className="button button--secondary" type="button" onClick={() => {
                    setCodigoRecuperacionTelegramEnviado(false); setAvisoAcceso(''); setErrorAcceso('')
                  }}>Cambiar correo o reenviar código</button>
                </form>
              ) : (
                <form onSubmit={enviarCodigoRecuperacionTelegram} onInput={limpiarErrorCampo} noValidate>
                  {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
                  <CampoAcceso etiqueta="Correo electrónico" error={erroresCampo.correo}>
                    <input type="email" name="correo" autoComplete="email" placeholder="nombre@laboratorio.com" defaultValue={correoRecuperacionTelegram} />
                  </CampoAcceso>
                  <button className="button button--primary" type="submit" disabled={enviandoAcceso}>
                    {enviandoAcceso ? 'Enviando…' : 'Enviar código por Telegram'}
                  </button>
                </form>
              )}
              <small>El correo debe estar confirmado y el código se envía al Telegram vinculado y verificado; vence en 10 minutos.</small>
            </>
          )}
          <button className="text-button auth-link" onClick={() => irA('inicio-sesion')}>Volver a iniciar sesión</button>
          {metodoRecuperacion === 'correo' && <small>Por seguridad, la respuesta será la misma exista o no una cuenta con ese correo.</small>}
        </section>
      )}

      {vista === 'verifica-correo' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
          <div className="auth-success-icon" aria-hidden="true">✓</div>
          <PageHeading title="Confirma tu correo" subtitle="Tu cuenta quedó registrada, falta un paso." />
          <div className="notice notice--success" role="status">
            Enviamos un enlace de confirmación a {correoAcceso || 'tu correo'}. Ábrelo para activar tu cuenta.
          </div>
          <p className="helper-text">El enlace vence en 24 horas. Revisa también la carpeta de correo no deseado. No podrás iniciar sesión hasta confirmarlo.</p>
          {reenvioMensaje && <div className="notice notice--success" role="status">{reenvioMensaje}</div>}
          <button className="button button--primary" onClick={() => { setAvisoAcceso(''); irA('inicio-sesion') }}>Ya lo confirmé, iniciar sesión</button>
          <button className="button button--secondary" onClick={() => void reenviarEnlace(correoAcceso)}>Reenviar enlace</button>
          <button className="text-button auth-link" onClick={() => { setCorreoAcceso(''); irA('registro') }}>Usar otro correo</button>
        </section>
      )}

      {vista === 'revisa-correo' && (
        <section className="card auth-card">
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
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
          <button className="brand auth-brand" onClick={() => irA('inicio')}><img className="brand-mark" src={logoFruta} alt="" aria-hidden="true" width="192" height="192" /><span>escala</span></button>
          <p className="eyebrow">Laboratorio / Escala</p>
          <PageHeading title="Elige una nueva contraseña" subtitle="Escríbela dos veces para confirmarla." />
          {TOKEN_RESTABLECER ? (
            <form onSubmit={confirmarNuevaContrasena} onInput={limpiarErrorCampo} noValidate>
              {errorAcceso && <div className="notice notice--error" role="alert">{errorAcceso}</div>}
              <CampoAcceso
                etiqueta="Nueva contraseña"
                error={erroresCampo.contrasena}
                ayuda={<RequisitosContrasena contrasena={contrasenaNueva} />}
              >
                <InputContrasena name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
                  onChange={(event) => setContrasenaNueva(event.target.value)} />
              </CampoAcceso>
              <CampoAcceso etiqueta="Confirmar contraseña" error={erroresCampo.confirmacion}>
                <InputContrasena name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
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
            <p className="eyebrow">Análisis segmentados con el servicio de visión</p>
          </section>
          <div className="home-overview">
            <div className="home-primary">
              <section className="card callout home-callout">
                <h2>Completa las vistas requeridas</h2>
                <p>Captura los lados del fruto y revisa sus daños superficiales.</p>
                <button className="button button--primary" onClick={abrirAnalisis}>{hayAnalisisEnCurso ? 'Continuar análisis' : '＋ Nuevo análisis'}</button>
              </section>
              <div className="action-stack home-actions">
                <button className="button button--secondary" onClick={() => irA('historial')}>Consultar historial</button>
                <button className="button button--secondary" onClick={() => irA('estadisticas')}>Ver estadísticas</button>
              </div>
            </div>
            <section className="metric-grid home-metrics">
              <article className="card metric-card">
                <span>Total de frutos analizados</span>
                <strong>{registros.length}</strong>
                <small>{registros.filter((registro) => registro.fruto === 'jitomate').length} jitomates · {registros.filter((registro) => registro.fruto === 'aguacate').length} aguacates</small>
              </article>
              <article className="card metric-card">
                <span>Promedio de daño superficial</span>
                <strong>{promedio.toFixed(1)} %</strong>
                <small>Promedio de tus análisis sincronizados</small>
              </article>
            </section>
          </div>
          <div className="home-history">
            <section className="section-block home-recent">
              <h2 className="section-title">Muestras recientes</h2>
              {registros.slice(0, 2).map((registro) => (
                <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} onEdit={() => editarRegistro(registro)} />
              ))}
              {!registros.length && <p>Aún no hay muestras guardadas.</p>}
            </section>
            <section className="card last-analysis home-last-analysis">
              <h2>Últimos análisis</h2>
              {registros.slice(0, 3).map((registro) => <p key={registro.id}>{etiquetaDe(registro)} · {registro.fruto} · {registro.porcentaje.toFixed(2)} %</p>)}
              {!registros.length && <p>Aún no hay resultados para mostrar.</p>}
            </section>
          </div>
        </>
      )}

      {vista === 'captura' && (
        <>
          <PageHeading title="Captura de muestra" subtitle="Selecciona fruto y tipo de tejido; carga las vistas requeridas para el análisis." />
          {hayAnalisisEnCurso && !registroEnEdicion && (
            <div className="draft-bar">
              <span>Tienes un análisis en curso; tus fotos y datos se conservan aunque cambies de sección.</span>
              <button className="button button--secondary" type="button" onClick={iniciarAnalisis}>Descartar y empezar de nuevo</button>
            </div>
          )}
          <FruitSelector fruto={fruto} setFruto={(nuevoFruto) => {
            setFruto(nuevoFruto)
            setTejido(nuevoFruto === 'jitomate' ? 'exterior' : 'cascara')
            setCalibraciones([{ cm: '', px: '' }, { cm: '', px: '' }])
            setArchivos([])
            setVistasPrevias([])
            setVistaPrevia(null)
          }} />
          {fruto === 'aguacate' && (
            <section className="card">
              <h2>Tipo de tejido</h2>
              <div className="fruit-selector tissue-selector" role="group" aria-label="Tipo de tejido">
                {([['cascara', 'Cáscara', 'Dos vistas exteriores'], ['pulpa', 'Pulpa', 'Una fotografía']] as const).map(([valor, titulo, detalle]) => (
                  <button
                    key={valor}
                    type="button"
                    className={tejido === valor ? 'selected' : ''}
                    aria-pressed={tejido === valor}
                    onClick={() => {
                      if (tejido === valor) return
                      setTejido(valor)
                      setCalibraciones([{ cm: '', px: '' }, { cm: '', px: '' }])
                      setArchivos([])
                      setVistasPrevias([])
                      setVistaPrevia(null)
                    }}
                  ><strong>{titulo}</strong><small>{detalle}</small></button>
                ))}
              </div>
            </section>
          )}
          <div className="notice notice--warning">
            {cantidadFotos === 2
              ? 'Se requieren dos fotografías del mismo fruto, de lados distintos y complementarios. Evita repetir o superponer la misma zona.'
              : 'Para la pulpa se requiere una fotografía.'}
          </div>
          <div className="capture-columns">
            <section className="card camera-card">
              <h2>Prepara el encuadre</h2>
              <div className="capture-frame"><Fruta fruto={fruto} alt="Guía visual para centrar el fruto" /></div>
              <p>El fruto completo debe quedar dentro del marco. Fotografías: {archivos.length} de {cantidadFotos}.</p>
              {vistasPrevias.map((preview, index) => (
                <FotoEditable
                  key={`capture-${archivos[index]?.name ?? index}-${index}`}
                  fruto={fruto}
                  src={preview}
                  alt={`Fotografía original, vista ${index + 1}`}
                  etiqueta={`Vista ${index + 1} · ${archivos[index]?.name ?? 'fotografía seleccionada'}`}
                  onRemove={() => quitarFoto(index)}
                  onReplace={(event) => void elegirArchivo(event, false, index)}
                />
              ))}
              {archivos.length >= cantidadFotos ? (
                <>
                  <button className="button button--primary" disabled={cargando} onClick={() => void analizar()}>{mensajeError ? 'Reintentar análisis' : 'Analizar muestra'}</button>
                  <button className="button button--secondary" onClick={repetirCaptura}>Cambiar fotografías</button>
                </>
              ) : (
                <>
                  <label className="button button--primary">
                    {archivos.length ? 'Capturar siguiente vista' : 'Capturar fotografía'}
                    <input hidden type="file" accept={FORMATOS_ACEPTADOS} capture="environment" onChange={(event) => void elegirArchivo(event, true)} />
                  </label>
                  {archivos.length === 0 ? (
                    <label className="button button--secondary">
                      Importar {cantidadFotos === 2 ? 'fotografías' : 'fotografía'}
                      <input hidden type="file" accept={FORMATOS_ACEPTADOS} multiple={cantidadFotos > 1} onChange={(event) => void elegirArchivo(event)} />
                    </label>
                  ) : (
                    <label className="button button--secondary">
                      Importar siguiente vista
                      <input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={(event) => void elegirArchivo(event, true)} />
                    </label>
                  )}
                  <button
                    type="button"
                    className="button button--secondary"
                    disabled={cargando}
                    onClick={() => void importarDesdeDrive(archivos.length > 0)}
                  >
                    {archivos.length === 0 ? 'Importar desde Google Drive' : 'Importar siguiente vista desde Drive'}
                  </button>
                </>
              )}
              {avisoAnalisis &&<div className="notice notice--warning" role="status">{avisoAnalisis}</div>}
              {mensajeError && <div className="notice notice--error" role="alert">{mensajeError}</div>}
            </section>
            <div className="capture-side">
              <section className="card capture-step-card">
                <div className="capture-step-tabs" role="group" aria-label="Secciones de captura">
                  <button type="button" className={seccionCaptura === 'preparacion' ? 'active' : ''} aria-pressed={seccionCaptura === 'preparacion'} onClick={() => setSeccionCaptura('preparacion')}>Preparación</button>
                  <button type="button" className={seccionCaptura === 'almacenamiento' ? 'active' : ''} aria-pressed={seccionCaptura === 'almacenamiento'} onClick={() => setSeccionCaptura('almacenamiento')}>Datos</button>
                  <button type="button" className={seccionCaptura === 'calibracion' ? 'active' : ''} aria-pressed={seccionCaptura === 'calibracion'} onClick={() => setSeccionCaptura('calibracion')}>Calibración</button>
                </div>
                <div className="capture-step-content">
                  {seccionCaptura === 'almacenamiento' && (
                    <CamposAlmacenamiento
                      tratamientos={tratamientos}
                      tratamientoId={tratamientoId}
                      onTratamiento={setTratamientoId}
                      temperaturaC={temperaturaC}
                      onTemperatura={setTemperaturaC}
                      diasAlmacenamiento={diasAlmacenamiento}
                      onDias={setDiasAlmacenamiento}
                      etiqueta={etiqueta}
                      onEtiqueta={setEtiqueta}
                      comentario={comentarioTratamiento}
                      onComentario={setComentarioTratamiento}
                      onAdministrar={abrirTratamientos}
                    />
                  )}
                  {seccionCaptura === 'calibracion' && (
                    <div className="calibration-fields">
                      <h2>Calibración física (opcional)</h2>
                      <p>Para medir en cm, incluye una regla u otra referencia de tamaño conocido en cada foto, en el mismo plano que el fruto. La distancia cámara-fruto, por sí sola, no calibra la imagen.</p>
                      {Array.from({ length: cantidadFotos }, (_, index) => {
                        const calibracion = calibraciones[index] ?? { cm: '', px: '' }
                        return (
                          <div className="calibration-view" key={`calibration-${index}`}>
                            <h3>Vista {index + 1}</h3>
                            <label>Tamaño real de la referencia (cm)
                              <input type="number" min="0" step="any" value={calibracion.cm} onChange={(event) => {
                                setCalibraciones((actuales) => actuales.map((valor, indice) => indice === index
                                  ? { ...valor, cm: event.target.value }
                                  : valor))
                              }} />
                            </label>
                            <label>Longitud de esa referencia en la imagen original (píxeles)
                              <input type="number" min="0" step="any" value={calibracion.px} onChange={(event) => {
                                setCalibraciones((actuales) => actuales.map((valor, indice) => indice === index
                                  ? { ...valor, px: event.target.value }
                                  : valor))
                              }} />
                            </label>
                          </div>
                        )
                      })}
                      <small>Ingresa ambos valores para cada vista que quieras medir. Si falta una vista contada, el resultado físico será “Sin calibrar”. La distancia cámara-fruto solo puede usarse con los parámetros ópticos de la cámara; no se usa como si fuera el tamaño de la referencia.</small>
                    </div>
                  )}
                  {seccionCaptura === 'preparacion' && (
                    <div className="prep-card">
                      <h2>Prepara la captura</h2>
                      <p className="eyebrow">Guía de preparación</p>
                      <h3>Distancia y perspectiva</h3>
                      <p>Coloca el fruto centrado y la cámara perpendicular. La distancia de 30 cm es solo una guía: la medida física se calcula con la referencia de cada fotografía, no con esa distancia estimada.</p>
                      <h3>Iluminación uniforme</h3>
                      <p>Evita sombras, reflejos y luz directa. El fruto debe ocupar la mayor parte del marco, sin quedar recortado.</p>
                      <button className="text-button" onClick={() => irA('camara-denegada')}>¿Problemas con la cámara?</button>
                    </div>
                  )}
                </div>
              </section>
            </div>
          </div>
        </>
      )}

      {vista === 'revision' && vistaPrevia && (
        <>
          <PageHeading title="Revisión de fotografías" subtitle={cantidadFotos === 1 ? 'Confirma la fotografía antes de analizar.' : `Confirma las ${cantidadFotos} vistas complementarias antes de analizar.`} />
          <div className="review-layout">
            <section className="card review-card">
              <div className="review-heading"><div><p className="eyebrow">MUESTRA SELECCIONADA</p><h2>{fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · {tejido === 'pulpa' ? 'Pulpa' : tejido === 'cascara' ? 'Cáscara' : 'Exterior'}</h2></div><span className="status-pill">{archivos.length} / {cantidadFotos} vistas</span></div>
              <div className="photo-grid">
                {vistasPrevias.map((preview, index) => (
                  <FotoEditable
                    key={`review-${archivos[index]?.name ?? index}-${index}`}
                    fruto={fruto}
                    src={preview}
                    alt={`Fotografía de vista ${index + 1}`}
                    etiqueta={`Vista ${index + 1} · ${archivos[index]?.name ?? 'fotografía seleccionada'}`}
                    onRemove={() => quitarFoto(index)}
                    onReplace={(event) => void elegirArchivo(event, false, index)}
                  />
                ))}
              </div>
            </section>
            <div className="review-side">
              <section className="card">
                <CamposAlmacenamiento
                  tratamientos={tratamientos}
                  tratamientoId={tratamientoId}
                  onTratamiento={setTratamientoId}
                  temperaturaC={temperaturaC}
                  onTemperatura={setTemperaturaC}
                  diasAlmacenamiento={diasAlmacenamiento}
                  onDias={setDiasAlmacenamiento}
                  etiqueta={etiqueta}
                  onEtiqueta={setEtiqueta}
                  comentario={comentarioTratamiento}
                  onComentario={setComentarioTratamiento}
                  onAdministrar={abrirTratamientos}
                />
              </section>
              {mensajeError && <div className="notice notice--error" role="alert">{mensajeError}</div>}
              <section className="card">
                <h2>Antes de continuar</h2>
                <ul className="check-list"><li>El fruto aparece completo y centrado.</li><li>La superficie tiene iluminación uniforme.</li><li>La imagen está enfocada y sin reflejos.</li></ul>
              </section>
              <div className="review-actions">
                <button className="button button--secondary" onClick={repetirCaptura}>Cambiar fotografías</button>
                <button className="button button--primary" disabled={cargando || archivos.length !== cantidadFotos} onClick={() => void analizar()}>Analizar muestra</button>
              </div>
              {archivos.length === cantidadFotos && avisoAnalisis && (
                <section className="card duplicate-confirmation" role="status">
                  <strong>{confirmacionDuplicado ? 'Fotos idénticas' : 'Antes de analizar'}</strong>
                  <p>{avisoAnalisis}</p>
                  {confirmacionDuplicado && <button className="button button--primary" onClick={() => { setConfirmacionDuplicado(true); void analizar(true) }}>Entiendo, analizar una sola vista</button>}
                </section>
              )}
            </div>
          </div>
        </>
      )}

      {vista === 'procesando' && (
        <>
          <PageHeading title="Procesando fotografía" subtitle="Tu muestra permanece visible mientras el servicio de visión calcula la máscara." />
          <section className="card">
            <h2>Fotografía de la muestra</h2>
            <Fruta fruto={fruto} src={vistaPrevia ?? undefined} alt="Fotografía que se está analizando" />
            <p>{fruto} · Fotografía seleccionada para análisis</p>
          </section>
          <section className="card progress-card">
            <h2>Análisis en curso</h2>
            <div className="notice notice--success"><strong>◌ Procesando la imagen</strong><br />El servicio de visión está segmentando fruto y zonas dañadas.</div>
            <div className="progress-track"><span /></div>
            <p>Espera en esta pantalla o cancela para volver a la revisión de fotografías.</p>
            <button className="button button--secondary" onClick={() => irA('revision')}>Cancelar y volver a revisión</button>
          </section>
        </>
      )}

      {vista === 'resultado' && resultado && vistaPrevia && (
        <>
          <PageHeading title="Resultado del análisis" subtitle="Resultado generado por el servicio de visión para las fotografías seleccionadas." />
          {mensajeError && <div className="notice notice--error" role="alert">{mensajeError}</div>}
          <div className="result-layout">
            <section className="card result-images">
              <h2>{fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · {tejido === 'pulpa' ? 'Pulpa' : tejido === 'cascara' ? 'Cáscara' : 'Exterior'}</h2>
              <small>{resultado.fecha} · {resultado.metodo === 'yolo-seg' ? 'YOLO-seg' : 'OpenCV'}</small>
              <div className="analysis-view-list">
                {resultado.vistas.map((vista, index) => (
                  <div className="analysis-view-row" key={`resultado-${index}`}>
                    <div className="analysis-view-cell">
                      <h3 className="image-label">Vista {index + 1} · original</h3>
                      <Fruta fruto={fruto} src={vistasPrevias[index]} alt={`Vista original ${index + 1}`} />
                    </div>
                    <div className="analysis-view-cell">
                      <h3 className="image-label">Vista {index + 1} · daño en rojo, contorno en verde</h3>
                      <Fruta fruto={fruto} src={vista.imagen_resaltada} alt={`Contorno y zonas dañadas de la vista ${index + 1}`} />
                    </div>
                  </div>
                ))}
              </div>
              {resultado.posible_duplicado && (
                <section className="card duplicate-confirmation" role="status">
                  <strong>Vistas posiblemente similares</strong>
                  <p>Confirma que sean lados complementarios del mismo fruto y no muestren zonas superpuestas. Cada vista aporta la mitad del porcentaje; las áreas físicas se suman por separado.</p>
                  {confirmacionVistas ? (
                    <div className="confirmation-actions">
                      <button className="button button--primary" onClick={() => setConfirmacionVistas(false)}>Confirmo que son lados complementarios</button>
                      <button className="button button--secondary" onClick={editarResultadoActual}>Reemplazar fotografías</button>
                    </div>
                  ) : (
                    <small>Confirmación registrada; revisa visualmente que no haya superposición.</small>
                  )}
                </section>
              )}
            </section>
            <div className="result-summary">
              <section className="card result-metric">
                <span>Porcentaje de daño superficial</span>
                <strong>{resultado.porcentaje.toFixed(2)} %</strong>
                <div className="result-bar"><span style={{ width: `${Math.min(resultado.porcentaje, 100)}%` }} /></div>
                <small>Área segmentada acumulada: {resultado.area_danio_px?.toLocaleString()} / {resultado.area_total_px?.toLocaleString()} px</small>
                <small>El porcentaje se calcula dentro del contorno de cada vista y promedia sus resultados; con dos vistas, cada una aporta el 50 %. Las áreas en píxeles se muestran acumuladas por separado. No reconstruye la superficie 3D ni compensa zonas superpuestas.</small>
              </section>
              <section className="card">
                <strong>{etiquetaGrado(clasificarGrado(resultado.porcentaje, fruto))}</strong>
                <small>Escala del {fruto}: {gradosDisponibles(fruto).map((grado) => `${etiquetaGrado(grado)} = ${rangoGrado(grado, fruto)}`).join(' · ')}.</small>
              </section>
              <section className="card">
                <h2>Áreas físicas</h2>
                <p>Tamaño estimado: {resultado.calibracion_disponible ? `${resultado.tamano_ancho_cm} × ${resultado.tamano_alto_cm} cm` : 'Sin calibrar'}</p>
                <p>Área total: {resultado.calibracion_disponible ? `${resultado.area_total_cm2} cm²` : 'Sin calibrar'}</p>
                <p>Área dañada: {resultado.calibracion_disponible ? `${resultado.area_danio_cm2} cm²` : 'Sin calibrar'}</p>
              </section>
              {confirmacionEdicion && (
                <section className="card save-confirmation" role="alertdialog" aria-labelledby="save-analysis-title" aria-describedby="save-analysis-description">
                  <h2 id="save-analysis-title">Confirmar cambios del análisis</h2>
                  <p id="save-analysis-description">Se guardarán las máscaras, las áreas y el grado recalculados en tu historial. Las fotografías originales no se modifican.</p>
                  <p><strong>{confirmacionEdicion.porcentaje.toFixed(2)} % · Grado {confirmacionEdicion.grado}</strong></p>
                  <div className="confirmation-actions">
                    <button className="button button--primary" disabled={cargando || confirmacionVistas} onClick={() => void guardarAnalisis(confirmacionEdicion)}>{cargando ? 'Guardando…' : 'Confirmar y guardar'}</button>
                    <button className="button button--secondary" disabled={cargando} onClick={() => setConfirmacionEdicion(null)}>Volver al editor</button>
                  </div>
                </section>
              )}
              {!confirmacionEdicion && <button className="button button--secondary button--wide" onClick={editarResultadoActual}>Editar análisis</button>}
              {!confirmacionEdicion && <button
                className="button button--primary button--wide"
                disabled={cargando || confirmacionVistas}
                onClick={() => registroEnEdicion
                  ? setConfirmacionEdicion(resultado)
                  : void guardarAnalisis()}
              >{cargando ? 'Guardando…' : registroEnEdicion ? 'Revisar y guardar cambios' : 'Guardar análisis'}</button>}
              <button className="button button--secondary button--wide" onClick={iniciarAnalisis}>Nuevo análisis</button>
            </div>
          </div>
        </>
      )}

      {vista === 'editor' && resultado && (
        <>
          <PageHeading title="Editar análisis" subtitle="Ajusta manualmente las máscaras y guarda avances en el historial sin salir del editor." />
          {mensajeError && <div className="notice notice--error" role="alert">{mensajeError}</div>}
          {confirmacionVistas && (
            <section className="card duplicate-confirmation" role="alertdialog">
              <strong>Confirma que las dos vistas son complementarias</strong>
              <p>Se detectó similitud entre las imágenes. El porcentaje promedia el daño dentro del contorno de cada vista; confirma que muestran lados complementarios y no zonas superpuestas.</p>
              <div className="confirmation-actions">
                <button className="button button--primary" onClick={() => setConfirmacionVistas(false)}>Confirmar vistas complementarias</button>
                <button className="button button--secondary" onClick={() => { setConfirmacionEdicion(null); setResultado(null); setVista('captura') }}>Reemplazar fotografías</button>
              </div>
            </section>
          )}
          <div className="editor-layout">
            <section className="card editor-workspace">
            <h2>Editor manual · Vista {vistaEditor + 1}</h2>
            <div className="editor-target" role="group" aria-label="Selecciona qué máscara editar">
              <button className={`button ${objetivoEditor === 'fruto' ? 'button--primary' : 'button--secondary'}`} onClick={() => { setConfirmacionEdicion(null); setObjetivoEditor('fruto') }}>Editar contorno del fruto</button>
              <button className={`button ${objetivoEditor === 'danio' ? 'button--primary' : 'button--secondary'}`} onClick={() => { setConfirmacionEdicion(null); setObjetivoEditor('danio') }}>Editar zonas dañadas</button>
            </div>
            {resultado.vistas.length > 1 && (
              <div className="action-stack">
                {resultado.vistas.map((_, index) => (
                  <button className={`button ${vistaEditor === index ? 'button--primary' : 'button--secondary'}`} key={index} onClick={() => { setConfirmacionEdicion(null); setVistaEditor(index) }}>Editar vista {index + 1}</button>
                ))}
              </div>
            )}
            <p>{objetivoEditor === 'fruto'
              ? 'El pincel agrega contorno y el borrador lo quita. El área de daño se recorta automáticamente al nuevo contorno.'
              : 'El pincel agrega daño y el borrador lo quita. La edición queda limitada al contorno del fruto.'}</p>
            <div className="editor-canvas-wrap" style={{ width: `${zoomEditor}%` }}>
              <img src={vistasPrevias[vistaEditor]} alt="Original sin modificar" style={{ display: 'block', width: '100%', height: 'auto' }} />
              <canvas ref={canvasContorno} aria-hidden="true" className="editor-canvas-outline" />
              <canvas
                ref={canvasEditor}
                onPointerDown={comenzarTrazo}
                onPointerMove={pintarMascara}
                onPointerUp={terminarTrazo}
                onPointerCancel={terminarTrazo}
                onLostPointerCapture={terminarTrazo}
                className={`editor-canvas editor-canvas--${objetivoEditor}`}
              />
            </div>
            <label>Zoom {zoomEditor}%
              <input type="range" min="100" max="250" value={zoomEditor} onChange={(event) => setZoomEditor(Number(event.target.value))} />
            </label>
            <label>Tamaño del pincel {tamanoPincel}px
              <input type="range" min="4" max="80" value={tamanoPincel} onChange={(event) => setTamanoPincel(Number(event.target.value))} />
            </label>
            <div className="action-stack">
              <button className={`button ${herramientaEditor === 'pincel' ? 'button--primary' : 'button--secondary'}`} onClick={() => setHerramientaEditor('pincel')}>{objetivoEditor === 'fruto' ? 'Agregar al contorno' : 'Agregar daño'}</button>
              <button className={`button ${herramientaEditor === 'borrador' ? 'button--primary' : 'button--secondary'}`} onClick={() => setHerramientaEditor('borrador')}>{objetivoEditor === 'fruto' ? 'Quitar del contorno' : 'Borrar daño'}</button>
              <button className="button button--secondary" disabled={posicionMascara <= 0} onClick={() => void restaurarMascara(posicionMascara - 1)}>Deshacer</button>
              <button className="button button--secondary" disabled={posicionMascara >= historialMascara.length - 1} onClick={() => void restaurarMascara(posicionMascara + 1)}>Rehacer</button>
            </div>
            </section>
            <div className="editor-side">
                <CamposAlmacenamiento
                  tratamientos={tratamientos}
                  tratamientoId={tratamientoId}
                  onTratamiento={setTratamientoId}
                  temperaturaC={temperaturaC}
                  onTemperatura={setTemperaturaC}
                  diasAlmacenamiento={diasAlmacenamiento}
                  onDias={setDiasAlmacenamiento}
                  etiqueta={etiqueta}
                  onEtiqueta={setEtiqueta}
                  comentario={comentarioTratamiento}
                  onComentario={setComentarioTratamiento}
                  onAdministrar={abrirTratamientos}
                />
                <section className="card editor-photos">
                <h2>Fotografías del análisis</h2>
                <p>Las fotografías originales no se alteran. Si quitas o reemplazas una vista, deberás completar las fotos requeridas y volver a analizar antes de guardar.</p>
                <div className="photo-grid">
                  {vistasPrevias.map((preview, index) => (
                    <FotoEditable
                      key={`editor-photo-${archivos[index]?.name ?? index}-${index}`}
                      fruto={fruto}
                      src={preview}
                      alt={`Foto original para vista ${index + 1}`}
                      etiqueta={`Vista ${index + 1}`}
                      onRemove={() => quitarFoto(index)}
                      onReplace={(event) => void elegirArchivo(event, false, index)}
                    />
                  ))}
                </div>
                {archivos.length < cantidadFotos && (
                  <label className="button button--secondary">
                    Agregar fotografía faltante
                    <input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={(event) => void elegirArchivo(event, true)} />
                  </label>
                )}
              </section>
              {confirmacionEdicion && (
                <section className="card save-confirmation" role="alertdialog" aria-labelledby="editor-save-title" aria-describedby="editor-save-description">
                  <h2 id="editor-save-title">¿Aplicar estos cambios?</h2>
                  <p id="editor-save-description">Se guardarán el nuevo contorno, las zonas dañadas y las métricas recalculadas en el historial. La imagen original permanecerá intacta.</p>
                  <p><strong>{confirmacionEdicion.porcentaje.toFixed(2)} % · Grado {confirmacionEdicion.grado}</strong></p>
                  <div className="confirmation-actions">
                    <button className="button button--primary" disabled={cargando || confirmacionVistas} onClick={() => void guardarAnalisis(confirmacionEdicion)}>{cargando ? 'Guardando…' : 'Confirmar y guardar'}</button>
                    <button className="button button--secondary" disabled={cargando || confirmacionVistas} onClick={() => void guardarAnalisis(confirmacionEdicion, true)}>{cargando ? 'Guardando…' : 'Guardar y seguir editando'}</button>
                    <button className="button button--secondary" disabled={cargando} onClick={() => setConfirmacionEdicion(null)}>Seguir editando</button>
                  </div>
                </section>
              )}
              {!confirmacionEdicion && <button className="button button--primary button--wide" disabled={cargando} onClick={() => void guardarMascaraEditada()}>Recalcular y revisar cambios</button>}
              <button className="button button--secondary button--wide" disabled={cargando} onClick={() => irA(registroEnEdicion ? 'detalle' : 'resultado')}>Salir sin guardar</button>
            </div>
          </div>
        </>
      )}

      {vista === 'guardado' && seleccionado && (
        <>
          <PageHeading title="Análisis guardado" subtitle="La muestra se agregó al historial de tu laboratorio." />
          <section className="card saved-card">
            <div className="auth-success-icon" aria-hidden="true">✓</div>
            <h2>Guardado correcto</h2>
            <p>La muestra “{etiquetaDe(seleccionado)}” está disponible en tu historial.</p>
            <ResultMetric registro={seleccionado} />
          </section>
          <button className="button button--primary button--wide" onClick={() => irARegistro(seleccionado, false)}>Ver detalle y registrar resultados</button>
          <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Ir al historial</button>
          <button className="button button--secondary button--wide" onClick={iniciarAnalisis}>Nuevo análisis</button>
        </>
      )}

      {vista === 'historial' && (
        <>
          <PageHeading title={registrosFiltrados.length ? 'Historial de análisis' : 'Historial vacío'} subtitle="Consulta y edita tus análisis guardados." />
          {mensajeError && <div className="notice notice--warning" role="status">{mensajeError}</div>}
          <div className="page-toolbar">
            {errorExportacion && <div className="notice notice--error" role="alert">{errorExportacion}</div>}
            <button className="button button--primary" onClick={() => void exportar()} disabled={!registrosFiltrados.length || exportando}>{exportando ? 'Generando Excel…' : 'Exportar a Excel'}</button>
          </div>
          <section className="card filter-card">
            <FiltrosRegistros
              busqueda={busquedaHistorial} onBusqueda={setBusquedaHistorial}
              fruto={filtroFruto} desde={fechaDesde} hasta={fechaHasta} grado={filtroGrado}
              onFruto={(valor) => { setFiltroFruto(valor); setFiltroGrado((actual) => gradoValidoPara(actual, valor)); setPaginaHistorial(0) }}
              onGrado={(valor) => { setFiltroGrado(valor); setPaginaHistorial(0) }}
              onDesde={(valor) => { setFechaDesde(valor); setPaginaHistorial(0) }}
              onHasta={(valor) => { setFechaHasta(valor); setPaginaHistorial(0) }}
              onLimpiar={() => { setBusquedaHistorial(''); setFiltroFruto('todos'); setFiltroGrado('todos'); setFechaDesde(''); setFechaHasta(''); setPaginaHistorial(0) }}
            />
          </section>
          <div className="history-results">
            {registrosFiltrados.length ? (
              <section className="record-list">
                {registrosPagina.map((registro) => <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} onEdit={() => editarRegistro(registro)} />)}
                <Paginador
                  pagina={paginaHistorial}
                  total={registrosFiltrados.length}
                  porPagina={REGISTROS_POR_PAGINA}
                  onCambiar={(pagina) => {
                    setPaginaHistorial(pagina)
                    document.querySelector('.history-results')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                  }}
                />
              </section>
            ) : (
              <section className="card empty-card">
                <h2>{registros.length ? 'Sin resultados con estos filtros' : 'Tu primera muestra empieza aquí'}</h2>
                <p>◉ {registros.length ? 'Ningún análisis coincide' : 'Sin análisis guardados'}</p>
                <p>{registros.length ? 'Cambia o limpia los filtros para ver más análisis.' : 'Los resultados reales que guardes aparecerán en este historial.'}</p>
              </section>
            )}
          </div>
        </>
      )}

      {vista === 'tratamientos' && (
        <>
          <PageHeading title="Tratamientos" subtitle="Administra las opciones compartidas que se seleccionan al registrar una muestra." />
          {hayAnalisisEnCurso && (
            <div className="draft-bar">
              <span>Tu análisis en curso se conserva. Al agregar un tratamiento quedará seleccionado en él.</span>
              <button className="button button--primary" type="button" onClick={() => setVista(ultimaVistaAnalisis)}>← Volver al análisis</button>
            </div>
          )}
          {mensajeTratamientos && <div className={`notice ${mensajeTratamientos.startsWith('Tratamiento "') ? 'notice--success' : 'notice--error'}`} role="status">{mensajeTratamientos}</div>}
          <section className="card treatment-create">
            <h2>Agregar tratamiento</h2>
            <form onSubmit={(event) => void crearTratamiento(event)}>
              <label className="form-field" htmlFor="nombre-tratamiento">Nombre del tratamiento
                <input
                  id="nombre-tratamiento"
                  name="nombre"
                  type="text"
                  maxLength={100}
                  required
                  value={tratamientoNombreNuevo}
                  onChange={(event) => setTratamientoNombreNuevo(event.target.value)}
                  placeholder="Ej. Refrigeración"
                />
              </label>
              <button className="button button--primary" type="submit" disabled={!tratamientoNombreNuevo.trim()}>Agregar tratamiento</button>
            </form>
            <small>Los nombres deben ser únicos. Un tratamiento usado en algún análisis se puede editar, pero no eliminar, para no alterar el historial.</small>
          </section>
          <section className="card treatment-table-card">
            <div className="treatment-table-heading">
              <label className="search-field">Buscar tratamiento
                <input type="search" value={busquedaTratamientos} onChange={(event) => setBusquedaTratamientos(event.target.value)} placeholder="Nombre del tratamiento" />
              </label>
              <div><h2>Tratamientos registrados</h2><small>{tratamientos.length} opciones disponibles</small></div>
            </div>
            {tratamientosFiltrados.length ? (
              <div className="responsive-table">
                <table>
                  <thead><tr><th>Nombre</th><th title="Análisis (de todos los usuarios) que usan este tratamiento">Usos</th><th>Acciones</th></tr></thead>
                  <tbody>
                    {tratamientosFiltrados.map((tratamiento) => {
                      const usos = tratamiento.usos ?? 0
                      if (tratamientoEditando?.id === tratamiento.id) {
                        return (
                          <tr key={tratamiento.id}>
                            <td colSpan={3}>
                              <form className="treatment-edit" onSubmit={(event) => void guardarEdicionTratamiento(event)}>
                                <label className="form-field">Nombre del tratamiento
                                  <input type="text" maxLength={100} required autoFocus value={tratamientoEditando.nombre}
                                    onChange={(event) => setTratamientoEditando({ id: tratamiento.id, nombre: event.target.value })} />
                                </label>
                                <button className="button button--primary" type="submit" disabled={!tratamientoEditando.nombre.trim()}>Guardar</button>
                                <button className="button button--secondary" type="button" onClick={() => setTratamientoEditando(null)}>Cancelar</button>
                              </form>
                              {usos > 0 && <small className="field-message">El nombre nuevo se verá en los {usos} análisis que lo usan.</small>}
                            </td>
                          </tr>
                        )
                      }
                      return (
                        <tr key={tratamiento.id}>
                          <td>{tratamiento.nombre}</td>
                          <td>{usos}</td>
                          <td>
                            {tratamientoPorEliminar === tratamiento.id ? (
                              <div className="treatment-actions">
                                <span>¿Eliminar?</span>
                                <button className="button button--danger" type="button" onClick={() => void eliminarTratamiento(tratamiento)}>Sí, eliminar</button>
                                <button className="button button--secondary" type="button" onClick={() => setTratamientoPorEliminar(null)}>Cancelar</button>
                              </div>
                            ) : (
                              <div className="treatment-actions">
                                <button className="button button--secondary" type="button" onClick={() => { setTratamientoPorEliminar(null); setTratamientoEditando({ id: tratamiento.id, nombre: tratamiento.nombre }) }}>Editar</button>
                                <button className="button button--danger" type="button" disabled={usos > 0}
                                  title={usos > 0 ? `No se puede eliminar: se usa en ${usos} análisis` : undefined}
                                  onClick={() => { setTratamientoEditando(null); setTratamientoPorEliminar(tratamiento.id) }}>Eliminar</button>
                              </div>
                            )}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>{tratamientos.length ? 'No hay tratamientos que coincidan con la búsqueda.' : 'Aún no hay tratamientos. Agrega el primero para poder seleccionarlo en un análisis.'}</p>
            )}
          </section>
        </>
      )}

      {vista === 'detalle' && seleccionado && (
        <>
          <PageHeading title="Detalle del registro" subtitle={`Muestra ${etiquetaDe(seleccionado)} · ${fechaLegible(seleccionado)}`} />
          <div className="detail-layout">
            <section className="card detail-images">
              <h2>{seleccionado.fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'} · {seleccionado.tipoTejido === 'pulpa' ? 'Pulpa' : seleccionado.tipoTejido === 'cascara' ? 'Cáscara' : 'Exterior'}</h2>
              <small>Método: {seleccionado.metodo === 'yolo-seg' ? 'YOLO-seg' : 'OpenCV'}</small>
              <div className="analysis-view-list">
                {(seleccionado.fotos ?? [seleccionado.imagen ?? '']).map((foto, index) => (
                  <div className="analysis-view-row" key={`detail-${index}`}>
                    <div className="analysis-view-cell">
                      <h3 className="image-label">Vista {index + 1} · original</h3>
                      <Fruta fruto={seleccionado.fruto} src={foto || undefined} alt={`Fotografía original vista ${index + 1}`} />
                    </div>
                    <div className="analysis-view-cell">
                      <h3 className="image-label">Vista {index + 1} · daño en rojo, contorno en verde</h3>
                      <Fruta fruto={seleccionado.fruto} src={seleccionado.resultadoCompleto?.vistas[index]?.imagen_resaltada ?? seleccionado.imagenResaltada} alt={`Contorno y zonas dañadas de la vista ${index + 1}`} />
                    </div>
                  </div>
                ))}
              </div>
            </section>
            <div className="detail-summary">
              <ResultMetric registro={seleccionado} />
              <section className="card">
                <h2>Mediciones físicas</h2>
                <p>Tamaño: {seleccionado.calibracionDisponible ? `${seleccionado.tamanoAnchoCm} × ${seleccionado.tamanoAltoCm} cm` : 'Sin calibrar'}</p>
                <p>Área total: {seleccionado.calibracionDisponible ? `${seleccionado.areaTotalCm2} cm²` : 'Sin calibrar'}</p>
                <p>Área dañada: {seleccionado.calibracionDisponible ? `${seleccionado.areaDanioCm2} cm²` : 'Sin calibrar'}</p>
              </section>
              <section className="card">
                <h2>Datos de almacenamiento</h2>
                <p>Etiqueta del fruto: {etiquetaDe(seleccionado)}</p>
                <p>Tratamiento: {seleccionado.tratamientoNombre ?? 'Sin especificar'}</p>
                {seleccionado.comentarioTratamiento && <p className="multiline-text">Comentarios: {seleccionado.comentarioTratamiento}</p>}
                <p>Temperatura del fruto: {seleccionado.temperaturaC === null || seleccionado.temperaturaC === undefined ? 'Sin especificar' : `${seleccionado.temperaturaC} °C`}</p>
                <p>Días de almacenamiento: {seleccionado.diasAlmacenamiento ?? 'Sin especificar'}</p>
              </section>
              <ResultadosObtenidos key={seleccionado.id} registro={seleccionado} onGuardar={(texto) => guardarResultados(seleccionado, texto)} />
              <button className="button button--primary button--wide" onClick={() => editarRegistro(seleccionado)}>Editar análisis</button>
              {detalleDesdeHistorial && <button className="button button--secondary button--wide" onClick={() => irA('historial')}>Volver al historial</button>}
              <button className="button button--primary button--wide" onClick={abrirAnalisis}>{hayAnalisisEnCurso ? 'Continuar análisis' : 'Nuevo análisis'}</button>
              <button className="button button--danger button--wide" onClick={() => irA('confirmar-eliminacion')}>Eliminar registro</button>
            </div>
          </div>
        </>
      )}

      {vista === 'confirmar-eliminacion' && seleccionado && (
        <section className="card confirmation-card">
          <span className="confirmation-icon" aria-hidden="true">!</span>
          <PageHeading title="¿Eliminar este registro?" subtitle={`Se eliminará la muestra ${etiquetaDe(seleccionado)} del historial.`} />
          <p>Esta acción no se puede deshacer.</p>
          <button className="button button--danger" onClick={eliminarRegistro}>Eliminar registro</button>
          <button className="button button--secondary" onClick={() => irA('detalle')}>Cancelar</button>
        </section>
      )}

      {vista === 'estadisticas' && (
        <>
          <PageHeading title="Estadísticas" subtitle="Resumen de tus análisis guardados, según los filtros que elijas." />
          <div className="page-toolbar">
            {errorExportacion && <div className="notice notice--error" role="alert">{errorExportacion}</div>}
            <button className="button button--primary" onClick={() => void exportar(registrosEstadisticas)} disabled={!registrosEstadisticas.length || exportando}>{exportando ? 'Generando Excel…' : 'Exportar a Excel'}</button>
          </div>
          <section className="card filter-card">
            <FiltrosRegistros
              busqueda={busquedaEstadisticas} onBusqueda={setBusquedaEstadisticas}
              fruto={estFruto} desde={estDesde} hasta={estHasta} grado={estGrado}
              onFruto={(valor) => { setEstFruto(valor); setEstGrado((actual) => gradoValidoPara(actual, valor)) }}
              onGrado={setEstGrado} onDesde={setEstDesde} onHasta={setEstHasta}
              onLimpiar={() => { setBusquedaEstadisticas(''); setEstFruto('todos'); setEstGrado('todos'); setEstDesde(''); setEstHasta('') }}
            />
          </section>
          {estadisticas.total ? (
            <>
              <section className="metric-grid">
                <article className="card metric-card"><span>Muestras analizadas</span><strong>{estadisticas.total}</strong><small>Con los filtros aplicados</small></article>
                <article className="card metric-card"><span>Promedio de daño</span><strong>{estadisticas.promedio.toFixed(2)} %</strong><small>Mayor daño: {estadisticas.mayor.toFixed(2)} %</small></article>
              </section>
              <div className="stats-grid">
                <section className="card">
                  <h2>Muestras por grado de daño</h2>
                  <GradoDonut porGrado={estadisticas.porGrado} total={estadisticas.total} fruto={estFruto} />
                </section>
                <section className="card">
                  <h2>Daño promedio por fruto</h2>
                  {estadisticas.porFruto.map(({ tipo, cantidad, promedio }) => {
                    const grado = clasificarGrado(promedio, tipo)
                    const tono = tonoGrado(grado, tipo)
                    return (
                      <div className="stat-row" key={tipo}>
                        <span>{tipo === 'jitomate' ? '🍅 Jitomate' : '🥑 Aguacate'} · {cantidad} {cantidad === 1 ? 'muestra' : 'muestras'}</span>
                        <strong>{cantidad ? <>{promedio.toFixed(2)} % <span className={`grade-pill grade-pill--tono-${tono}`} title={rangoGrado(grado, tipo)}>{etiquetaGrado(grado)}</span></> : 'Sin datos'}</strong>
                        <div className={`result-bar${cantidad ? ` tono-${tono}` : ''}`}><span style={{ width: `${cantidad ? Math.min(promedio, 100) : 0}%`, minWidth: cantidad ? undefined : 0 }} /></div>
                      </div>
                    )
                  })}
                </section>
              </div>
              <section className="card">
                <h2>Evolución del daño</h2>
                <p className="helper-text">Porcentaje de daño de cada muestra en orden cronológico (últimas {Math.min(estadisticas.total, 40)}). Pasa el cursor sobre una barra para ver el detalle.</p>
                <EvolucionDanio registros={registrosEstadisticas} />
              </section>
              <section className="card">
                <h2>Uso de tratamientos</h2>
                <p className="helper-text">Cantidad de veces que se ha usado cada tratamiento en las muestras filtradas.</p>
                {estadisticas.porTratamiento.map(({ nombre, cantidad }) => (
                  <div className="stat-row" key={nombre}>
                    <span>{nombre}</span>
                    <strong>{cantidad} {cantidad === 1 ? 'vez' : 'veces'}</strong>
                    <div className="result-bar result-bar--marca"><span style={{ width: `${100 * cantidad / estadisticas.total}%` }} /></div>
                  </div>
                ))}
              </section>
            </>
          ) : (
            <section className="card empty-card">
              <h2>{registros.length ? 'Sin datos con estos filtros' : 'Aún no hay estadísticas'}</h2>
              <p>{registros.length ? 'Cambia o limpia los filtros.' : 'Guarda tu primer análisis para ver el resumen aquí.'}</p>
            </section>
          )}
        </>
      )}

      {vista === 'camara-denegada' && (
        <>
          <PageHeading title="Cámara denegada" subtitle={`Captura de muestra · Paso 1 de 3 · ${fruto} seleccionado.`} />
          <FruitSelector fruto={fruto} setFruto={setFruto} />
          <section className="card camera-card">
            <h2>Vista de cámara</h2>
            <div className="camera-unavailable"><span>⊘</span><strong>Cámara sin permiso</strong><small>No hay una vista previa disponible.</small></div>
            <label className="button button--secondary">Importar imagen<input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={elegirArchivo} /></label>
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
          <PageHeading title="Imagen inválida" subtitle={`Importación de fotografía · ${fruto} seleccionado.`} />
          <section className="card">
            <h2>No se puede abrir la imagen</h2>
            <div className="notice notice--error"><strong>Formato de archivo no compatible</strong><br />{mensajeError || 'La imagen no pudo abrirse. No hay una previsualización ni un análisis disponible.'}</div>
            <p>Selecciona una imagen JPG, PNG, WEBP o HEIF de hasta 10 MB. Comprueba que el archivo pueda abrirse y que el fruto sea visible.</p>
            <label className="button button--primary">Capturar fotografía<input hidden type="file" accept="image/*" capture="environment" onChange={elegirArchivo} /></label>
            <label className="button button--secondary">Importar otra imagen<input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={elegirArchivo} /></label>
            <button type="button" className="button button--secondary" disabled={cargando} onClick={() => void importarDesdeDrive()}>Importar otra imagen desde Google Drive</button>
            <button className="button button--secondary" onClick={() => irA('captura')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'poca-luz' && (
        <>
          <PageHeading title="Iluminación insuficiente" subtitle={`Revisión de fotografía · ${fruto} · Mejora la luz de la muestra.`} />
          <section className="card"><h2>Fotografía con poca luz</h2>{fotosConError('Fotografía con iluminación insuficiente')}<small>Fotografía conservada para revisión.</small></section>
          <section className="card"><h2>Ajusta la iluminación</h2><div className="notice notice--warning"><strong>La superficie no se distingue bien</strong><br />Hay zonas oscuras que dificultan revisar el fruto. No se ha iniciado el análisis.</div><p>Usa luz difusa y uniforme. Evita sombras de la cámara, reflejos y focos directos. Mantén el fruto completo a unos 30 cm.</p><button className="button button--primary" onClick={repetirCaptura}>Repetir captura</button><label className="button button--secondary">Importar otra imagen<input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={elegirArchivo} /></label><button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button></section>
        </>
      )}

      {vista === 'encuadre-incompleto' && (
        <>
          <PageHeading title="Encuadre incompleto" subtitle="No se pudo identificar la superficie completa del fruto." />
          <section className="card">
            <h2>Revisa la fotografía</h2>
            {fotosConError('Fotografía que requiere un nuevo encuadre')}
            <div className="notice notice--warning"><strong>El fruto no aparece completo o no se distingue con claridad.</strong><br />No se generó ni guardó un resultado.</div>
            <p>Centra el fruto completo, acércate hasta que ocupe la mayor parte del encuadre y utiliza un fondo liso.</p>
            <button className="button button--primary" onClick={repetirCaptura}>Repetir captura</button>
            <label className="button button--secondary">Importar otra imagen<input hidden type="file" accept={FORMATOS_ACEPTADOS} onChange={elegirArchivo} /></label>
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
            <p>Comprueba que tu dispositivo siga conectado a internet; si el problema continúa, el servidor de Escala podría no estar disponible.</p>
            <button className="button button--primary" disabled={cargando} onClick={() => void analizar()}>Reintentar análisis</button>
            <button className="button button--secondary" onClick={() => irA('revision')}>Volver a revisar la fotografía</button>
            <button className="button button--secondary" onClick={() => irA('inicio')}>Cancelar</button>
          </section>
        </>
      )}

      {vista === 'error-analisis' && (
        <>
          <PageHeading
            title={mensajeError.includes('seleccionaste') ? 'La fotografía no coincide' : 'Error de análisis'}
            subtitle={mensajeError.includes('seleccionaste') ? `Elegiste ${fruto}, pero ${vistasPrevias.length > 1 ? (vistasConError.length > 1 ? 'las vistas ' + vistasConError.map((i) => i + 1).join(' y ') + ' parecen' : 'la vista ' + ((vistasConError[0] ?? 0) + 1) + ' parece') : 'la foto parece'} de otro fruto.` : 'No hay un resultado disponible para esta muestra.'}
          />
          <section className="card"><h2>{mensajeError.includes('seleccionaste') ? (vistasConError.length > 1 ? 'Fotografías que no coinciden' : 'Fotografía que no coincide') : 'Fotografía disponible'}</h2>{fotosConError('Fotografía disponible para reintentar')}<small>La imagen se conserva en esta vista.</small></section>
          <section className="card"><h2>No se pudo procesar</h2><div className="notice notice--error"><strong>{mensajeError.includes('seleccionaste') ? 'El fruto no coincide con la selección' : 'El análisis no se completó'}</strong><br />{mensajeError || 'Intenta analizarla de nuevo o revisa que la imagen tenga buena iluminación.'}</div><small>No se muestran porcentajes ni grados porque no hay un resultado. No se guardó un análisis.</small>{mensajeError.includes('seleccionaste') ? (<><button className="button button--primary" onClick={() => irA('captura')}>Cambiar de fruto</button><button className="button button--secondary" onClick={repetirCaptura}>Repetir captura</button></>) : (<><button className="button button--primary" disabled={cargando} onClick={() => void analizar()}>Reintentar análisis</button><button className="button button--secondary" onClick={() => irA('captura')}>Volver a revisión</button><button className="button button--secondary" onClick={() => irA('captura')}>Repetir captura</button></>)}</section>
        </>
      )}

      {vista === 'exportacion' && (
        <>
          <PageHeading title="Exportación completada" subtitle="El historial guardado se exportó en este dispositivo." />
          <div className="export-summary">
            <div className="notice notice--success"><strong>✓ Archivo de Excel preparado</strong><br />{exportInfo?.nombre ?? 'escala.xlsx'} contiene {exportInfo?.cantidad ?? registrosFiltrados.length} análisis guardados.</div>
            <p className="helper-text">Incluye la hoja Análisis con los datos y la hoja Resumen con el daño promedio por tratamiento y por grado, sus desviaciones estándar y sus gráficas.</p>
            <section className="card"><button className="button button--secondary" onClick={() => irA('historial')}>Volver al historial</button></section>
          </div>
          <section className="record-list">{registrosFiltrados.map((registro) => <RecordCard key={registro.id} registro={registro} onClick={() => irARegistro(registro)} />)}</section>
        </>
      )}

      {vista === 'administracion' && esAdministrador && <Administracion pendientes={pendientesAdmin} alCambiar={() => void actualizarPendientes()} />}

      {vista === 'perfil' && (
        <Perfil
          key={usuario?.id}
          foto={fotoPerfil}
          onFoto={setFotoPerfil}
          totalAnalisis={registros.filter((registro) => registro.serverId).length}
          onCuentaEliminada={cuentaEliminada}
          onSalir={salir}
        />
      )}
      </div>

      <footer className={`institutional-footer${esAcceso ? ' institutional-footer--acceso' : ''}`}>
        <small className="credits"><strong>Escala</strong> · Desarrollado por {AUTORES.join(' · ')} · <a href="/privacidad.html" target="_blank" rel="noopener">Aviso de privacidad</a></small>
        {!esAcceso && (
          <div className="footer-institucion">
            <small>Proyecto Escala · Instituto Tecnológico de Tepic</small>
            <a href={`mailto:${CORREO_SOPORTE}`}>{CORREO_SOPORTE}</a>
          </div>
        )}
      </footer>

      </section>

      {!esAcceso && (
        <nav className="mobile-nav" aria-label="Navegación principal">
          <button className={vista === 'inicio' ? 'active' : ''} onClick={() => irA('inicio')}><span aria-hidden="true">⌂</span>Inicio</button>
          <button className={vista === 'captura' || vista === 'revision' ? 'active' : ''} onClick={abrirAnalisis}><span aria-hidden="true">＋</span>Capturar</button>
          <button className={vista === 'historial' || vista === 'detalle' || vista === 'guardado' ? 'active' : ''} onClick={() => irA('historial')}><span aria-hidden="true">▤</span>Historial</button>
          <button className={vista === 'estadisticas' ? 'active' : ''} onClick={() => irA('estadisticas')}><span aria-hidden="true">▥</span>Datos</button>
          <button className={vista === 'tratamientos' ? 'active' : ''} onClick={abrirTratamientos}><span aria-hidden="true">≋</span>Tratam.</button>
          {esAdministrador && (
            <button className={vista === 'administracion' ? 'active' : ''} aria-current={vista === 'administracion' ? 'page' : undefined} onClick={() => irA('administracion')}>
              <span aria-hidden="true">✓</span>Admin{pendientesAdmin > 0 && <span className="insignia insignia--movil" aria-hidden="true">{pendientesAdmin}</span>}
            </button>
          )}
        </nav>
      )}
    </main>
  )
}

// Filtra por fruto y por rango de fechas (inclusive); las fechas llegan como AAAA-MM-DD
type FiltroGrado = 'todos' | number

// Si el grado elegido no existe en la escala del fruto nuevo (p. ej. Grado 5 al pasar a Aguacate), vuelve a "Todos"
function gradoValidoPara(grado: FiltroGrado, fruto: 'todos' | Fruto): FiltroGrado {
  return grado === 'todos' || gradosDisponibles(fruto).includes(grado) ? grado : 'todos'
}

function filtrarRegistros(registros: Registro[], fruto: 'todos' | Fruto, desde: string, hasta: string, busqueda: string, grado: FiltroGrado = 'todos') {
  const inicio = desde ? new Date(`${desde}T00:00:00`).getTime() : 0
  const fin = hasta ? new Date(`${hasta}T23:59:59.999`).getTime() : Infinity
  const consulta = busqueda.trim().toLocaleLowerCase()
  return registros.filter((registro) => (
    (fruto === 'todos' || registro.fruto === fruto)
    && (grado === 'todos' || gradoDe(registro) === grado)
    && (!registro.fechaMs || (registro.fechaMs >= inicio && registro.fechaMs <= fin))
    && (!consulta || [
      registro.etiqueta,
      registro.fruto,
      registro.tipoTejido,
      registro.tratamientoNombre,
      registro.temperaturaC,
      registro.diasAlmacenamiento,
    ].some((valor) => String(valor ?? '').toLocaleLowerCase().includes(consulta)))
  ))
}

function FiltrosRegistros({ busqueda, onBusqueda, fruto, grado, desde, hasta, onFruto, onGrado, onDesde, onHasta, onLimpiar }: {
  busqueda: string
  onBusqueda: (valor: string) => void
  fruto: 'todos' | Fruto
  grado: FiltroGrado
  onGrado: (valor: FiltroGrado) => void
  desde: string
  hasta: string
  onFruto: (valor: 'todos' | Fruto) => void
  onDesde: (valor: string) => void
  onHasta: (valor: string) => void
  onLimpiar: () => void
}) {
  const rangoInvalido = Boolean(desde && hasta && desde > hasta)
  const hayFiltros = Boolean(busqueda || fruto !== 'todos' || grado !== 'todos' || desde || hasta)
  return (
    <div className="filters-row">
      <label>Etiqueta del fruto
        <input type="search" value={busqueda} onChange={(e) => onBusqueda(e.target.value)} placeholder="Etiqueta, fruto o tratamiento…" aria-label="Buscar por etiqueta del fruto" />
      </label>
      <label>Fecha inicial <input type="date" value={desde} max={hasta || undefined} onChange={(e) => onDesde(e.target.value)} aria-label="Fecha inicial" /></label>
      <label>Fecha final <input type="date" value={hasta} min={desde || undefined} onChange={(e) => onHasta(e.target.value)} aria-label="Fecha final" /></label>
      {rangoInvalido && <small className="field-message field-message--error">La fecha inicial no puede ser posterior a la final.</small>}
      <label>Fruto <select value={fruto} onChange={(e) => onFruto(e.target.value as 'todos' | Fruto)} aria-label="Filtrar por fruto"><option value="todos">Todos los frutos</option><option value="jitomate">Jitomate</option><option value="aguacate">Aguacate</option></select></label>
      <label>Grado de daño
        <select value={grado} onChange={(e) => onGrado(e.target.value === 'todos' ? 'todos' : Number(e.target.value))} aria-label="Filtrar por grado de daño">
          <option value="todos">Todos los grados</option>
          {gradosDisponibles(fruto).map((opcion) => (
            <option key={opcion} value={opcion} title={fruto === 'todos' ? undefined : rangoGrado(opcion, fruto)}>
              {etiquetaGrado(opcion)}{fruto === 'todos' ? '' : ` (${rangoGrado(opcion, fruto)})`}
            </option>
          ))}
        </select>
      </label>
      {hayFiltros && <button className="button button--secondary" type="button" onClick={onLimpiar}>Limpiar filtros</button>}
    </div>
  )
}

// Resultados obtenidos tras aplicar el tratamiento. Vive en el detalle de la muestra porque
// los resultados se conocen después del análisis y se escriben viendo las fotos y el daño.
function ResultadosObtenidos({ registro, onGuardar }: { registro: Registro; onGuardar: (texto: string) => Promise<void> }) {
  const [editando, setEditando] = useState(false)
  const [texto, setTexto] = useState(registro.resultados ?? '')
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState('')
  const guardar = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setGuardando(true)
    setError('')
    try {
      await onGuardar(texto)
      setEditando(false)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudieron guardar los resultados.')
    } finally {
      setGuardando(false)
    }
  }
  const actualizado = registro.resultadosActualizadosEn
    ? new Date(registro.resultadosActualizadosEn).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
    : null
  return (
    <section className="card results-card">
      <h2>Resultados obtenidos</h2>
      {editando ? (
        <form onSubmit={(event) => void guardar(event)}>
          <label className="form-field">Describe lo observado después del tratamiento
            <textarea rows={6} maxLength={5000} autoFocus value={texto} onChange={(event) => setTexto(event.target.value)}
              placeholder="Ej. Tras 7 días a 4 °C, las manchas no avanzaron; la firmeza se mantuvo frente al control." />
            <small className="field-message">{texto.length}/5000</small>
          </label>
          {error && <div className="notice notice--error" role="alert">{error}</div>}
          <div className="treatment-actions">
            <button className="button button--primary" type="submit" disabled={guardando}>{guardando ? 'Guardando…' : 'Guardar resultados'}</button>
            <button className="button button--secondary" type="button" disabled={guardando} onClick={() => { setTexto(registro.resultados ?? ''); setError(''); setEditando(false) }}>Cancelar</button>
          </div>
        </form>
      ) : registro.resultados ? (
        <>
          <p className="multiline-text">{registro.resultados}</p>
          {actualizado && <small className="field-message">Actualizado el {actualizado}</small>}
          <button className="button button--secondary" type="button" onClick={() => setEditando(true)}>Editar resultados</button>
        </>
      ) : (
        <>
          <p className="helper-text">Aún no has registrado resultados para esta muestra. Escribe aquí lo que observaste después de aplicar el tratamiento.</p>
          <button className="button button--primary" type="button" onClick={() => setEditando(true)} disabled={!registro.serverId}>Registrar resultados</button>
          {!registro.serverId && <small className="field-message">Disponible cuando el análisis esté guardado en el servidor.</small>}
        </>
      )}
    </section>
  )
}

function Paginador({ pagina, total, porPagina, onCambiar }: { pagina: number, total: number, porPagina: number, onCambiar: (pagina: number) => void }) {
  const paginas = Math.max(1, Math.ceil(total / porPagina))
  const desde = pagina * porPagina + 1
  const hasta = Math.min((pagina + 1) * porPagina, total)
  const flecha = (d: string) => <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true"><path d={d} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" /></svg>
  return (
    <nav className="pager" aria-label="Paginación del historial">
      <button type="button" className="pager__button" onClick={() => onCambiar(pagina - 1)} disabled={pagina === 0} aria-label="Página anterior" title="Página anterior">{flecha('M15 6l-6 6 6 6')}</button>
      <div className="pager__info">
        <strong>Página {pagina + 1} de {paginas}</strong>
        <small>{desde}–{hasta} de {total} muestras</small>
      </div>
      <button type="button" className="pager__button" onClick={() => onCambiar(pagina + 1)} disabled={pagina >= paginas - 1} aria-label="Página siguiente" title="Página siguiente">{flecha('M9 6l6 6-6 6')}</button>
    </nav>
  )
}

function CamposAlmacenamiento({
  tratamientos, tratamientoId, onTratamiento, temperaturaC, onTemperatura,
  diasAlmacenamiento, onDias, etiqueta, onEtiqueta, comentario, onComentario, onAdministrar,
}: {
  tratamientos: Tratamiento[]
  tratamientoId: string
  onTratamiento: (valor: string) => void
  temperaturaC: string
  onTemperatura: (valor: string) => void
  diasAlmacenamiento: string
  onDias: (valor: string) => void
  etiqueta: string
  onEtiqueta: (valor: string) => void
  comentario: string
  onComentario: (valor: string) => void
  onAdministrar: () => void
}) {
  return (
    <div className="storage-fields">
      <h2>Datos de almacenamiento</h2>
      <label>Etiqueta del fruto
        <input type="text" maxLength={60} required value={etiqueta} onChange={(event) => onEtiqueta(event.target.value)} placeholder="Ej. J-014 o Lote 3 · fruto 2" />
        <small className="field-message">Así identificarás la muestra en el historial, las estadísticas y el Excel.</small>
      </label>
      <label>Temperatura del fruto (°C)
        <input type="number" min="-273.15" max="9999.99" step="any" required value={temperaturaC} onChange={(event) => onTemperatura(event.target.value)} />
      </label>
      <label>Tratamiento
        <select required value={tratamientoId} onChange={(event) => onTratamiento(event.target.value)}>
          <option value="">Selecciona un tratamiento</option>
          {tratamientos.map((tratamiento) => <option key={tratamiento.id} value={tratamiento.id}>{tratamiento.nombre}</option>)}
        </select>
      </label>
      <label>Comentarios
        <textarea rows={3} maxLength={1000} value={comentario} onChange={(event) => onComentario(event.target.value)} placeholder="Cantidades, porciones, tiempos de aplicación…" />
        <small className="field-message">Opcional · {comentario.length}/1000</small>
      </label>
      <label>Días de almacenamiento
        <input type="number" min="0" max="2147483647" step="1" required value={diasAlmacenamiento} onChange={(event) => onDias(event.target.value)} />
      </label>
      {!tratamientos.length && <small>Aún no hay tratamientos registrados.</small>}
      <button className="button button--secondary" type="button" onClick={onAdministrar}>Administrar tratamientos</button>
    </div>
  )
}

function FruitSelector({ fruto, setFruto }: { fruto: Fruto; setFruto: (fruto: Fruto) => void }) {
  return (
    <div className="fruit-selector" aria-label="Selecciona el fruto">
      <button className={fruto === 'jitomate' ? 'selected' : ''} onClick={() => setFruto('jitomate')}>{fruto === 'jitomate' ? '●' : '○'} Jitomate</button>
      <button className={fruto === 'aguacate' ? 'selected' : ''} onClick={() => setFruto('aguacate')}>{fruto === 'aguacate' ? '●' : '○'} Aguacate</button>
    </div>
  )
}

// Las fechas del servidor llegan en ISO con microsegundos; se muestran en hora local y legibles
function fechaLegible(registro: Registro) {
  const instante = registro.fechaMs ?? Date.parse(registro.fecha)
  if (Number.isNaN(instante)) return registro.fecha
  return new Date(instante).toLocaleString('es-MX', { dateStyle: 'medium', timeStyle: 'short' })
}

function RecordCard({
  registro,
  onClick,
  onEdit,
}: {
  registro: Registro
  onClick: () => void
  onEdit?: () => void
}) {
  const grado = gradoDe(registro)
  const tono = tonoGrado(grado, registro.fruto)
  return (
    <article className="card record-card">
      <button className="record-main" onClick={onClick}>
        <Fruta fruto={registro.fruto} src={registro.imagen} alt="" />
        <span className="record-copy"><strong>{registro.fruto === 'jitomate' ? 'Jitomate' : 'Aguacate'}</strong><span className="record-badges"><span className={`damage-badge damage-badge--tono-${tono}`}>Daño {registro.porcentaje.toFixed(2)} %</span><span className={`grade-pill grade-pill--tono-${tono}`} title={rangoGrado(grado, registro.fruto)}>{etiquetaGrado(grado)}</span></span><small>{registro.tipoTejido === 'pulpa' ? 'Pulpa' : registro.tipoTejido === 'cascara' ? 'Cáscara' : 'Exterior'}</small><small><strong>Etiqueta:</strong> {etiquetaDe(registro)}</small><small>Tratamiento: {registro.tratamientoNombre ?? 'Sin especificar'} · {registro.temperaturaC === null || registro.temperaturaC === undefined ? 'Temperatura no registrada' : `${registro.temperaturaC} °C`} · {registro.diasAlmacenamiento === null || registro.diasAlmacenamiento === undefined ? 'Días no registrados' : `${registro.diasAlmacenamiento} días`}</small><small>{fechaLegible(registro)}</small></span>
      </button>
      <div className="record-actions">
        <button className="button button--detail" onClick={onClick}>Ver detalle</button>
        {onEdit && <button className="button button--edit" onClick={onEdit}>Editar análisis</button>}
      </div>
      <div className={`record-progress tono-${tono}`} aria-hidden="true">
        <span style={{ width: `${Math.max(0, Math.min(registro.porcentaje, 100))}%` }} />
      </div>
    </article>
  )
}

// Tono de color de un grado en estadísticas: con "Todos" se usa el grado tal cual (0–5)
function tonoEstadistica(grado: number, fruto: Fruto | 'todos') {
  return fruto === 'todos' ? Math.min(grado, 5) : tonoGrado(grado, fruto)
}

// Gráfica de dona en SVG puro: cada segmento es un círculo con stroke-dasharray (circunferencia = 100)
function GradoDonut({ porGrado, total, fruto }: { porGrado: { grado: number; cantidad: number }[]; total: number; fruto: Fruto | 'todos' }) {
  const conDatos = porGrado.filter((n) => n.cantidad > 0)
  const hueco = conDatos.length > 1 ? 1.2 : 0
  let acumulado = 0
  return (
    <div className="donut-chart">
      <svg viewBox="0 0 42 42" className="donut-chart__svg" role="img" aria-label={porGrado.map((n) => `${etiquetaGrado(n.grado)}: ${n.cantidad}`).join(', ')}>
        <circle cx="21" cy="21" r="15.9155" className="donut-chart__track" />
        {conDatos.map(({ grado, cantidad }) => {
          const pct = (100 * cantidad) / total
          const largo = Math.max(pct - hueco, 0.01)
          const offset = 25 - acumulado
          acumulado += pct
          return (
            <circle key={grado} cx="21" cy="21" r="15.9155" className={`donut-chart__seg tono-${tonoEstadistica(grado, fruto)}`}
              strokeDasharray={`${largo} ${100 - largo}`} strokeDashoffset={offset}>
              <title>{`${etiquetaGrado(grado)}: ${cantidad} (${pct.toFixed(1)} %)`}</title>
            </circle>
          )
        })}
        <text x="21" y="20.5" className="donut-chart__total">{total}</text>
        <text x="21" y="25.5" className="donut-chart__caption">{total === 1 ? 'muestra' : 'muestras'}</text>
      </svg>
      <ul className="donut-chart__legend">
        {porGrado.map(({ grado, cantidad }) => {
          const pct = total ? (100 * cantidad) / total : 0
          const tono = tonoEstadistica(grado, fruto)
          return (
            <li key={grado} title={fruto === 'todos' ? `Jitomate: ${rangoGrado(grado, 'jitomate')}${grado <= GRADO_MAXIMO.aguacate ? ` · Aguacate: ${rangoGrado(grado, 'aguacate')}` : ''}` : rangoGrado(grado, fruto)}>
              <span className={`legend-dot tono-${tono}`} aria-hidden="true" />
              <span>{etiquetaGrado(grado)}</span>
              <strong>{cantidad}</strong>
              <small>{pct.toFixed(0)} %</small>
              <div className={`result-bar tono-${tono}`}><span style={{ width: `${pct}%`, minWidth: cantidad ? undefined : 0 }} /></div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}

// Columnas con divs (sin librerías): altura = % de daño, color = grado de la muestra
function EvolucionDanio({ registros }: { registros: Registro[] }) {
  const ordenados = [...registros]
    .sort((a, b) => (a.fechaMs ?? Date.parse(a.fecha)) - (b.fechaMs ?? Date.parse(b.fecha)))
    .slice(-40)
  return (
    <div className="column-chart">
      <div className="column-chart__axis" aria-hidden="true">
        <span>100 %</span><span>75 %</span><span>50 %</span><span>25 %</span><span>0 %</span>
      </div>
      <div className="column-chart__plot" role="img" aria-label="Porcentaje de daño por muestra en orden cronológico">
        {ordenados.map((r) => {
          const grado = gradoDe(r)
          return (
            <div key={r.id} className="column-chart__col" data-tip={`${etiquetaDe(r)} · ${r.porcentaje.toFixed(2)} % · ${etiquetaGrado(grado)}\n${fechaLegible(r)}`}>
              <span className={`column-chart__bar tono-${tonoGrado(grado, r.fruto)}`} style={{ height: `${Math.max(Math.min(r.porcentaje, 100), 0.8)}%` }} />
            </div>
          )
        })}
      </div>
    </div>
  )
}

function ResultMetric({ registro }: { registro: Registro }) {
  return <section className="card result-metric"><span>Daño sobre superficie visible</span><strong>{registro.porcentaje.toFixed(2)} %</strong><div className="result-bar"><span style={{ width: `${Math.min(registro.porcentaje, 100)}%` }} /></div><p title={rangoGrado(gradoDe(registro), registro.fruto)}>{etiquetaGrado(gradoDe(registro))}</p></section>
}

export default App
