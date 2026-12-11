// Pantalla "Administración" (solo administradores): pestañas para Usuarios y Archivo.
// No hay registro público: las cuentas se crean en la pestaña Usuarios.
import { useState } from 'react'
import { PageHeading } from '../componentes/Comunes'
import { Archivo } from './Archivo'
import { Usuarios } from './Usuarios'

type Pestana = 'usuarios' | 'archivo'

// Se conservan las props para no cambiar a quien la usa; ya no hay solicitudes pendientes
export function Administracion(_props: { pendientes: number, alCambiar: () => void }) {
  const [pestana, setPestana] = useState<Pestana>('usuarios')
  return (
    <>
      <PageHeading
        title="Accesos"
        subtitle={pestana === 'usuarios'
          ? 'Crea los usuarios que podrán entrar a Escala con su correo y contraseña.'
          : 'Análisis de cuentas eliminadas y los que se dejaron al laboratorio, sin nombre ni correo.'}
      />
      <div className="admin-pestanas" role="tablist" aria-label="Secciones de accesos">
        <button role="tab" aria-selected={pestana === 'usuarios'} className={pestana === 'usuarios' ? 'active' : ''} onClick={() => setPestana('usuarios')}>Usuarios</button>
        <button role="tab" aria-selected={pestana === 'archivo'} className={pestana === 'archivo' ? 'active' : ''} onClick={() => setPestana('archivo')}>Archivo</button>
      </div>
      {pestana === 'usuarios' ? <Usuarios /> : <Archivo />}
    </>
  )
}
