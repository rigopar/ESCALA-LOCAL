// Pantalla "Usuarios" (solo administradores): no hay registro público, así que aquí se
// dan de alta las cuentas. Entran de inmediato, sin verificar el correo ni esperar aprobación.
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { ErrorApi } from '../api/cliente'
import type { Usuario } from '../api/auth'
import { useAuth } from '../auth/contexto'
import { validarNuevaContrasena, validarRegistro, type ErroresFormulario } from '../auth/validacion'
import { CampoAcceso, InputContrasena, RequisitosContrasena } from '../componentes/Comunes'

function fecha(valor: string) {
  const instante = new Date(valor)
  return Number.isNaN(instante.getTime()) ? '—' : instante.toLocaleDateString('es-MX', { dateStyle: 'medium' })
}

function mensaje(error: unknown, alterno: string) {
  return error instanceof ErrorApi ? error.message : alterno
}

export function Usuarios() {
  const { usuario: yo, peticionConSesion } = useAuth()
  const [lista, setLista] = useState<Usuario[]>([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [ocupado, setOcupado] = useState<number | null>(null)
  const [creando, setCreando] = useState(false)
  const [errores, setErrores] = useState<ErroresFormulario<string>>({})
  const [contrasenaNueva, setContrasenaNueva] = useState('')
  const [cambiandoClave, setCambiandoClave] = useState<number | null>(null)

  const cargar = useCallback(async () => {
    setCargando(true)
    setError('')
    try {
      setLista(await peticionConSesion<Usuario[]>('/api/admin/usuarios'))
    } catch (e) {
      setError(mensaje(e, 'No se pudieron cargar las cuentas.'))
    } finally {
      setCargando(false)
    }
  }, [peticionConSesion])

  useEffect(() => { void cargar() }, [cargar])

  const crear = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const formulario = event.currentTarget
    const datos = new FormData(formulario)
    const campos = {
      nombre: String(datos.get('nombre') ?? '').trim(),
      correo: String(datos.get('correo') ?? '').trim(),
      contrasena: String(datos.get('contrasena') ?? ''),
    }
    const encontrados = validarRegistro({ ...campos, confirmacion: campos.contrasena })
    setErrores(encontrados)
    setAviso('')
    setError('')
    if (Object.keys(encontrados).length) return
    setCreando(true)
    try {
      const nuevo = await peticionConSesion<Usuario>('/api/admin/usuarios', {
        metodo: 'POST', cuerpo: { nombre: campos.nombre, correo: campos.correo, contrasena: campos.contrasena },
      })
      setLista((actual) => [...actual, nuevo].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es')))
      formulario.reset()
      setContrasenaNueva('')
      setAviso(`Usuario creado. ${nuevo.nombre} ya puede iniciar sesión con ${nuevo.correo} y la contraseña que le asignaste.`)
    } catch (e) {
      setError(mensaje(e, 'No se pudo crear la cuenta.'))
    } finally {
      setCreando(false)
    }
  }

  const cambiarActivo = async (u: Usuario) => {
    if (u.activo && !window.confirm(`¿Desactivar la cuenta de ${u.nombre}? No podrá iniciar sesión; sus análisis se conservan.`)) return
    setOcupado(u.id)
    setError('')
    setAviso('')
    try {
      const actualizado = await peticionConSesion<Usuario>(`/api/admin/usuarios/${u.id}/activo`, {
        metodo: 'POST', cuerpo: { activo: !u.activo },
      })
      setLista((actual) => actual.map((x) => (x.id === u.id ? actualizado : x)))
    } catch (e) {
      setError(mensaje(e, 'No se pudo cambiar el estado de la cuenta.'))
    } finally {
      setOcupado(null)
    }
  }

  const asignarContrasena = async (event: FormEvent<HTMLFormElement>, u: Usuario) => {
    event.preventDefault()
    const datos = new FormData(event.currentTarget)
    const contrasena = String(datos.get('contrasena') ?? '')
    const encontrados = validarNuevaContrasena(contrasena, String(datos.get('confirmacion') ?? ''))
    setErrores(encontrados)
    if (Object.keys(encontrados).length) return
    setOcupado(u.id)
    setError('')
    setAviso('')
    try {
      await peticionConSesion(`/api/admin/usuarios/${u.id}/contrasena`, { metodo: 'POST', cuerpo: { contrasena } })
      setCambiandoClave(null)
      setAviso(`Contraseña de ${u.nombre} actualizada. Sus sesiones abiertas se cerraron.`)
    } catch (e) {
      setError(mensaje(e, 'No se pudo cambiar la contraseña.'))
    } finally {
      setOcupado(null)
    }
  }

  return (
    <>
      <section className="card">
        <h3>Crear usuario</h3>
        <p className="helper-text">La persona podrá iniciar sesión de inmediato con este correo y contraseña.</p>
        <form onSubmit={(e) => void crear(e)} noValidate>
          <CampoAcceso etiqueta="Nombre completo" error={errores.nombre}>
            <input name="nombre" autoComplete="off" placeholder="Nombre de la persona" />
          </CampoAcceso>
          <CampoAcceso etiqueta="Correo electrónico" error={errores.correo}>
            <input type="email" name="correo" autoComplete="off" placeholder="nombre@laboratorio.com" />
          </CampoAcceso>
          <CampoAcceso etiqueta="Contraseña" error={errores.contrasena} ayuda={<RequisitosContrasena contrasena={contrasenaNueva} />}>
            <InputContrasena name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres"
              onChange={(event) => setContrasenaNueva(event.target.value)} />
          </CampoAcceso>
          <button className="button button--primary" type="submit" disabled={creando}>
            {creando ? 'Creando usuario…' : 'Crear usuario'}
          </button>
        </form>
      </section>

      <section className="card">
        <h3>Usuarios</h3>
        {aviso && <div className="notice notice--success" role="status">{aviso}</div>}
        {error && <div className="notice notice--error" role="alert">{error}</div>}
        {cargando ? <p>Cargando…</p> : lista.length === 0 ? <p>No hay cuentas.</p> : (
          <div className="tabla-archivo tabla-solicitudes">
            <table>
              <thead>
                <tr>
                  <th scope="col">Usuario</th>
                  <th scope="col">Correo electrónico</th>
                  <th scope="col">Alta</th>
                  <th scope="col">Estado</th>
                  <th scope="col"><span className="visually-hidden">Acciones</span></th>
                </tr>
              </thead>
              <tbody>
                {lista.map((u) => (
                  <tr key={u.id}>
                    <td><strong>{u.nombre}</strong>{u.rol === 'administrador' && <small className="tabla-solicitudes__rol">Administrador</small>}</td>
                    <td className="tabla-solicitudes__correo">{u.correo}</td>
                    <td>{fecha(u.fecha_registro)}</td>
                    <td>
                      <span className={`estado-solicitud estado-solicitud--${u.activo ? 'aprobada' : 'rechazada'}`}>
                        {u.activo ? 'Activa' : 'Desactivada'}
                      </span>
                    </td>
                    <td>
                      {cambiandoClave === u.id ? (
                        <form onSubmit={(e) => void asignarContrasena(e, u)} noValidate>
                          <CampoAcceso etiqueta="Contraseña nueva" error={errores.contrasena}>
                            <InputContrasena name="contrasena" autoComplete="new-password" placeholder="Mínimo 8 caracteres" />
                          </CampoAcceso>
                          <CampoAcceso etiqueta="Confirmar" error={errores.confirmacion}>
                            <InputContrasena name="confirmacion" autoComplete="new-password" placeholder="Repite la contraseña" />
                          </CampoAcceso>
                          <span className="acciones-solicitud">
                            <button className="button button--primary" type="submit" disabled={ocupado === u.id}>Guardar</button>
                            <button className="button button--secondary" type="button" onClick={() => { setCambiandoClave(null); setErrores({}) }}>Cancelar</button>
                          </span>
                        </form>
                      ) : (
                        <span className="acciones-solicitud">
                          <button className="button button--secondary" disabled={ocupado === u.id}
                            onClick={() => { setCambiandoClave(u.id); setErrores({}); setAviso('') }}>Cambiar contraseña</button>
                          {u.id !== yo?.id && (
                            <button className={`button ${u.activo ? 'button--secondary' : 'button--primary'}`} disabled={ocupado === u.id}
                              onClick={() => void cambiarActivo(u)}>{u.activo ? 'Desactivar' : 'Activar'}</button>
                          )}
                        </span>
                      )}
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
