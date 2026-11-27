// Pantalla "Administración" (solo administradores): pestañas para Solicitudes y Archivo.
import { useState } from 'react'
import { PageHeading } from '../componentes/Comunes'
import { Archivo } from './Archivo'
import { Solicitudes } from './Solicitudes'

type Pestana = 'solicitudes' | 'archivo'

export function Administracion({ pendientes, alCambiar }: { pendientes: number, alCambiar: () => void }) {
  const [pestana, setPestana] = useState<Pestana>('solicitudes')
  return (
    <>
      <PageHeading
        title="Administración"
        subtitle={pestana === 'solicitudes'
          ? 'Aprueba o rechaza a las personas que piden acceso a Escala.'
          : 'Análisis de cuentas eliminadas y los que se dejaron al laboratorio, sin nombre ni correo.'}
      />
      <div className="admin-pestanas" role="tablist" aria-label="Secciones de administración">
        <button role="tab" aria-selected={pestana === 'solicitudes'} className={pestana === 'solicitudes' ? 'active' : ''} onClick={() => setPestana('solicitudes')}>
          Solicitudes{pendientes > 0 && <span className="insignia" aria-label={`${pendientes} pendientes`}>{pendientes}</span>}
        </button>
        <button role="tab" aria-selected={pestana === 'archivo'} className={pestana === 'archivo' ? 'active' : ''} onClick={() => setPestana('archivo')}>Archivo</button>
      </div>
      {pestana === 'solicitudes' ? <Solicitudes alCambiar={alCambiar} /> : <Archivo />}
    </>
  )
}
