// Pantalla "Solicitudes" (solo administradores): aprobar o rechazar cuentas nuevas.
import { useCallback, useEffect, useState } from 'react'
import { ErrorApi } from '../api/cliente'
import { useAuth } from '../auth/contexto'
import { PageHeading } from '../componentes/Comunes'

type Estado = 'pendiente' | 'aprobada' | 'rechazada'
type Solicitud = { id: number, nombre: string, correo: string, estado: Estado, rol?: string, verificado: boolean, fecha_registro: string }

const FILTROS: { valor: Estado, texto: string }[] = [
  { valor: 'pendiente', texto: 'Pendientes' },
  { valor: 'aprobada', texto: 'Aprobadas' },
  { valor: 'rechazada', texto: 'Rechazadas' },
]

export function Solicitudes() {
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
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo guardar la decisión.')
    } finally {
      setOcupado(null)
    }
  }

  return (
    <>
      <PageHeading title="Solicitudes de cuenta" subtitle="Aprueba o rechaza a las personas que piden acceso a Escala." />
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
          <ul className="lista-solicitudes">
            {lista.map((s) => (
              <li key={s.id}>
                <span><strong>{s.nombre}</strong><small>{s.correo} · {new Date(s.fecha_registro).toLocaleDateString('es-MX')}</small></span>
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
              </li>
            ))}
          </ul>
        )}
      </section>
    </>
  )
}
