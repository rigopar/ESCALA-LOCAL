// Pantalla "Archivo" (solo administradores): análisis de cuentas dadas de baja (baja lógica, CC-041)
// y los que se dejaron al laboratorio antes de ese cambio. No muestra nombre ni correo.
import { useCallback, useEffect, useState } from 'react'
import { ErrorApi } from '../api/cliente'
import { useAuth } from '../auth/contexto'
import { clasificarGrado, etiquetaGrado, type Fruto } from '../dominio/grados'

type Fila = {
  id: number, fecha: string, fruto: Fruto, grado: number | null, tipo_tejido: string | null, cuenta_eliminada?: boolean,
  porcentaje: number, tratamiento: string | null, etiqueta: string | null,
  temperatura_c: number | null, dias_almacenamiento: number | null,
}
type Pagina = { total: number, pagina: number, elementos: Fila[] }

const POR_PAGINA = 50

export function Archivo() {
  const { peticionConSesion } = useAuth()
  const [pagina, setPagina] = useState(1)
  const [datos, setDatos] = useState<Pagina | null>(null)
  const [error, setError] = useState('')
  const [descargando, setDescargando] = useState(false)

  const cargar = useCallback(async () => {
    setError('')
    try {
      setDatos(await peticionConSesion<Pagina>(`/api/admin/archivo?pagina=${pagina}&por_pagina=${POR_PAGINA}`))
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo cargar el archivo.')
    }
  }, [pagina, peticionConSesion])

  useEffect(() => { void cargar() }, [cargar])

  const descargar = async () => {
    setDescargando(true)
    setError('')
    try {
      const archivo = await peticionConSesion<Blob>('/api/admin/archivo/excel', { formato: 'blob' })
      const enlace = document.createElement('a')
      enlace.href = URL.createObjectURL(archivo)
      enlace.download = `escala_archivo_${new Date().toISOString().slice(0, 10)}.xlsx`
      enlace.click()
      URL.revokeObjectURL(enlace.href)
    } catch (e) {
      setError(e instanceof ErrorApi ? e.message : 'No se pudo descargar el Excel.')
    } finally {
      setDescargando(false)
    }
  }

  const total = datos?.total ?? 0
  const paginas = Math.max(1, Math.ceil(total / POR_PAGINA))
  return (
    <>
      <section className="card">
        <div className="filtros-solicitudes">
          <button className="button button--primary" disabled={descargando || total === 0} onClick={() => void descargar()}>
            {descargando ? 'Preparando…' : 'Descargar Excel'}
          </button>
          <span className="archivo-total">{total === 1 ? '1 análisis' : `${total} análisis`}</span>
        </div>
        {error && <div className="notice notice--error" role="alert">{error}</div>}
        {!datos ? <p>Cargando…</p> : total === 0 ? <p>Todavía no hay análisis en el archivo.</p> : (
          <div className="tabla-archivo">
            <table>
              <thead><tr><th>Fecha</th><th>Fruto</th><th>Etiqueta</th><th>Tratamiento</th><th>Daño</th><th>Grado</th><th>Días</th><th>Origen</th></tr></thead>
              <tbody>
                {datos.elementos.map((f) => (
                  <tr key={f.id}>
                    <td>{new Date(f.fecha).toLocaleDateString('es-MX')}</td>
                    <td>{f.fruto === 'aguacate' ? 'Aguacate' : 'Jitomate'}</td>
                    <td>{f.etiqueta ?? '—'}</td>
                    <td>{f.tratamiento ?? 'Sin tratamiento'}</td>
                    <td>{f.porcentaje.toFixed(2)} %</td>
                    <td>{etiquetaGrado(clasificarGrado(f.porcentaje, f.fruto))}</td>
                    <td>{f.dias_almacenamiento ?? '—'}</td>
                    <td>{f.cuenta_eliminada ? 'Cuenta eliminada' : 'Dejado al laboratorio'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {paginas > 1 && (
          <div className="filtros-solicitudes">
            <button className="button button--secondary" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
            <span className="archivo-total">Página {pagina} de {paginas}</span>
            <button className="button button--secondary" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Siguiente</button>
          </div>
        )}
      </section>
    </>
  )
}
