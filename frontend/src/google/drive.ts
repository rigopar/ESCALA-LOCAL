// Agrega un <script> a la página y avisa cuando terminó de cargar.
function cargarScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = src
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => reject(new Error(`No se pudo cargar ${src}`))
    document.head.appendChild(script)
  })
}

// Guarda la carga en curso para no repetirla si se llama dos veces.
let cargaGoogle: Promise<void> | null = null

export function cargarGoogle(): Promise<void> {
  if (!cargaGoogle) {
    cargaGoogle = Promise.all([
      cargarScript('https://accounts.google.com/gsi/client'),
      cargarScript('https://apis.google.com/js/api.js').then(
        () => new Promise<void>((resolve) => gapi.load('picker', () => resolve())),
      ),
    ])
      .then(() => undefined)
      .catch((error) => {
        cargaGoogle = null // si falla (por ejemplo, sin internet), se puede reintentar
        throw error
      })
  }
  return cargaGoogle
}

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID
const PERMISO = 'https://www.googleapis.com/auth/drive.file'

// Error especial: el usuario cerró o canceló la ventana de permiso de Google.
// No es una falla, así que quien lo reciba debe simplemente no hacer nada.
export class CanceladoPorUsuario extends Error {
  constructor() {
    super('El usuario canceló el acceso a Google Drive.')
    this.name = 'CanceladoPorUsuario'
  }
}

// El token se guarda en memoria para no pedirle permiso al usuario cada vez.
let token: string | null = null
let venceEn = 0

export async function pedirToken(): Promise<string> {
  if (token && Date.now() < venceEn) return token

  await cargarGoogle()

  return new Promise((resolve, reject) => {
    const cliente = google.accounts.oauth2.initTokenClient({
      client_id: CLIENT_ID,
      scope: PERMISO,
      callback: (respuesta) => {
        if (respuesta.error === 'access_denied') {
          reject(new CanceladoPorUsuario()) // pulsó "Cancelar" en la pantalla de permiso
          return
        }
        if (respuesta.error) {
          reject(new Error(respuesta.error_description ?? respuesta.error))
          return
        }
        token = respuesta.access_token
        // Se le resta un minuto para renovarlo antes de que expire.
        venceEn = Date.now() + (Number(respuesta.expires_in) - 60) * 1000
        resolve(token)
      },
      error_callback: (error) => {
        if (error.type === 'popup_closed') {
          reject(new CanceladoPorUsuario()) // cerró la ventana de permiso
          return
        }
        reject(new Error(error.message))
      },
    })
    cliente.requestAccessToken()
  })
}
const API_KEY = import.meta.env.VITE_GOOGLE_API_KEY
const APP_ID = import.meta.env.VITE_GOOGLE_APP_ID

// Lo que nos interesa de cada foto elegida.
export type FotoDrive = { id: string; nombre: string; tipo: string }

export async function elegirFotosDrive(maximo: number): Promise<FotoDrive[]> {
  const tokenAcceso = await pedirToken()

  return new Promise((resolve) => {
    // Qué se muestra: solo imágenes, en los formatos que acepta ESCALA.
    const vista = new google.picker.DocsView(google.picker.ViewId.DOCS_IMAGES)
      .setIncludeFolders(true)
      .setSelectFolderEnabled(false)
      .setMimeTypes('image/jpeg,image/png,image/webp,image/heic,image/heif')

    const constructor = new google.picker.PickerBuilder()
      .addView(vista)
      .setOAuthToken(tokenAcceso)
      .setDeveloperKey(API_KEY)
      .setAppId(APP_ID)
      .setLocale('es')
      .setTitle('Elige las fotos del fruto')
      .setCallback((datos) => {
        const accion = datos[google.picker.Response.ACTION]
        if (accion === google.picker.Action.PICKED) {
          const docs = datos[google.picker.Response.DOCUMENTS] ?? []
          resolve(docs.map((doc) => ({
            id: doc[google.picker.Document.ID],
            nombre: doc[google.picker.Document.NAME] ?? 'foto-drive.jpg',
            tipo: doc[google.picker.Document.MIME_TYPE] ?? '',
          })))
        } else if (accion === google.picker.Action.CANCEL) {
          resolve([])
        }
      })

    if (maximo > 1) {
      constructor.enableFeature(google.picker.Feature.MULTISELECT_ENABLED).setMaxItems(maximo)
    }

    constructor.build().setVisible(true)
  })
}

export async function descargarFotoDrive(foto: FotoDrive): Promise<File> {
  const tokenAcceso = await pedirToken()

  const respuesta = await fetch(
    `https://www.googleapis.com/drive/v3/files/${encodeURIComponent(foto.id)}?alt=media`,
    { headers: { Authorization: `Bearer ${tokenAcceso}` } },
  )
  if (!respuesta.ok) {
    throw new Error(`No se pudo descargar "${foto.nombre}" de Google Drive (error ${respuesta.status}).`)
  }

  const contenido = await respuesta.blob()
  return new File([contenido], foto.nombre, { type: foto.tipo || contenido.type })
}