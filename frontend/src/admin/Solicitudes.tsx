// Pantalla "Solicitudes" (solo administradores): aprobar o rechazar cuentas nuevas.
import { useCallback, useEffect, useState } from 'react'
import { ErrorApi } from '../api/cliente'
import { useAuth } from '../auth/contexto'

type Estado = 'pendiente' | 'aprobada' | 'rechazada'
type Solicitud = {
  id: number, nombre: string, correo: string, estado: Estado, rol?: string, verificado: boolean,
  fecha_registro: string,
  // Cuándo se aprobó o rechazó (null si está pendiente o si se decidió antes de que se registrara)
  estado_actualizado_en?: string | null
}

const FILTROS: { valor: Estado, texto: string }[] = [
  { valor: 'pendiente', texto: 'Pendientes' },
  { valor: 'aprobada', texto: 'Aprobadas' },
  { valor: 'rechazada', texto: 'Rechazadas' },
]

// El encabezado de la fecha de resolución cambia según la pestaña para que no haya dudas
const ENCABEZADO_RESOLUCION: Record<Estado, string> = {
  pendiente: 'Fecha de aceptación',
  aprobada: 'Fecha de aceptación',
  rechazada: 'Fecha de rechazo',
}
const ESTADO_TEXTO: Record<Estado, string> = { pendiente: 'Pendiente', aprobada: 'Aprobada', rechazada: 'Rechazada' }

function fecha(valor: string) {
  const instante = new Date(valor)
  return Number.isNaN(instante.getTime()) ? '—' : instante.toLocaleDateString('es-MX', { dateStyle: 'medium' })
}

function fechaResolucion(s: Solicitud) {
  if (s.estado === 'pendiente') return 'Pendiente'
  return s.estado_actualizado_en ? fecha(s.estado_actualizado_en) : '—'
}

export function Solicitudes({ alCambiar }: { alCambiar?: () => void }) {
  const { peticionConSesion } = useAuth()
  const [filtro, setFiltro] = useState<Estado>('pendiente')
  const [lista, setLista] = useState<Solicitud[]>([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [ocupado, setOcupado] = useState<number | null>(null)

  const cargar = useCallback(async () => {
    setCargando(true)
    setError('')
    try {
      setLista(await peticionConSesion<Solicitud[]>(`/api/admin/solicitudes?estado=${filtro}`))
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudieron cargar las solicitudes.')
    } finally {
      setCargando(false)
    }
  }, [filtro, peticionConSesion])

  useEffect(() => { void cargar() }, [cargar])

  const decidir = async (id: number, accion: 'aprobar' | 'rechazar') => {
    setOcupado(id)
    setError('')
    try {
      await peticionConSesion(`/api/admin/usuarios/${id}/${accion}`, { metodo: 'POST' })
      setLista((actual) => actual.filter((s) => s.id !== id))
      alCambiar?.()
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo guardar la decisión.')
    } finally {
      setOcupado(null)
    }
  }

  return (
    <>
      <section className="card">
        <div className="filtros-solicitudes" role="tablist" aria-label="Estado de la solicitud">
          {FILTROS.map((f) => (
            <button key={f.valor} role="tab" aria-selected={filtro === f.valor}
              className={`button ${filtro === f.valor ? 'button--primary' : 'button--secondary'}`}
              onClick={() => setFiltro(f.valor)}>{f.texto}</button>
          ))}
        </div>
        {error && <div className="notice notice--error" role="alert">{error}</div>}
        {cargando ? <p>Cargando…</p> : lista.length === 0 ? (
          <p>{filtro === 'pendiente' ? 'No hay solicitudes pendientes.' : 'No hay cuentas en esta lista.'}</p>
        ) : (
          <div className="tabla-archivo tabla-solicitudes">
            <table>
              <thead>
                <tr>
                  <th scope="col">Usuario</th>
                  <th scope="col">Correo electrónico</th>
                  <th scope="col">Fecha de solicitud</th>
                  <th scope="col">{ENCABEZADO_RESOLUCION[filtro]}</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {lista.map((s) => (
                  <tr key={s.id}>
                    <td><strong>{s.nombre}</strong>{s.rol === 'administrador' && <small className="tabla-solicitudes__rol">Administrador</small>}</td>
                    <td className="tabla-solicitudes__correo">{s.correo}</td>
                    <td>{fecha(s.fecha_registro)}</td>
                    <td title={s.estado !== 'pendiente' && !s.estado_actualizado_en ? 'Se decidió antes de que Escala registrara esta fecha' : undefined}>{fechaResolucion(s)}</td>
                    <td><span className={`estado-solicitud estado-solicitud--${s.estado}`}>{ESTADO_TEXTO[s.estado]}</span></td>
                    <td>
                      <span className="acciones-solicitud">
                        {s.estado !== 'aprobada' && (
                          <button className="button button--primary" disabled={ocupado === s.id} onClick={() => void decidir(s.id, 'aprobar')}>Aprobar</button>
                        )}
                        {s.estado === 'pendiente' && (
                          <button className="button button--secondary" disabled={ocupado === s.id} onClick={() => void decidir(s.id, 'rechazar')}>Rechazar</button>
                        )}
                        {s.estado === 'aprobada' && s.rol !== 'administrador' && (
                          <button className="button button--secondary" disabled={ocupado === s.id}
                            onClick={() => { if (window.confirm(`¿Quitar el acceso a ${s.nombre}? Sus análisis no se borran.`)) void decidir(s.id, 'rechazar') }}>Revocar acceso</button>
                        )}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  )
}
