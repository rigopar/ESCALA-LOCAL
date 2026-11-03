# Control de cambios · Proyecto Escala

Registro de los cambios solicitados al producto: qué se pidió, qué se modificó, quién lo revisó y cuándo se desplegó.
Cada cambio se hace en una rama propia, pasa por pull request y lo revisa otro integrante antes de entrar a `main` (política P-02).

| ID | Fecha | Solicitó | Implementó | PR | Estado |
|---|---|---|---|---|---|
| CC-001 | 2026-11-03 | Equipo (vía Omar) | Omar con Claude | #17 | En revisión · pendiente de despliegue |

## CC-001 · Ajustes de interfaz: contraseña, historial y estadísticas

**Rama:** `feature/ajustes-ui` · **Commit:** `d9330e1`

| # | Cambio | Dónde | Motivo |
|---|---|---|---|
| 1 | La contraseña exige 8 caracteres, mayúscula, minúscula y número; los requisitos se marcan en vivo | Frontend (`auth/validacion.ts`) y backend (`schemas.py`) | Contraseñas más seguras; la API aplica la misma regla que la pantalla |
| 2 | Botón Mostrar/Ocultar en todos los campos de contraseña | Login, registro y nueva contraseña | Evitar errores al escribir |
| 3 | Se quita "Volver al historial" de la pantalla de resultado | Resultado del análisis | Flujo más claro: guardar o hacer un nuevo análisis |
| 4 | Filtro por fecha inicial y final en lugar de "últimos 7/30 días" | Historial | Consultar cualquier periodo |
| 5 | Se quita "Nuevo análisis" del historial | Historial y estado vacío | Ya existe en el menú; evita botones repetidos |
| 6 | Daño resaltado con etiqueta de color por nivel | Tarjetas del historial | Identificar rápido los casos graves |
| 7 | Estadísticas con filtros de fruto y fechas, daño promedio por fruto y muestras por nivel; se quita "Consultar historial" | Estadísticas | La sección mostraba solo conteos; ahora responde a los filtros |

**Impacto:** cambia la regla de contraseña para cuentas nuevas y restablecimientos; las cuentas existentes siguen entrando igual. No cambia la base de datos.
**Verificación:** compilación y lint del frontend sin errores; 84 pruebas del backend pasan; revisión manual del formulario de registro.
**Pendiente:** revisión de otro integrante y capturas de evidencia en la demo desplegada.
**Fuera de este cambio:** filtro por nivel en el historial (issue #7).
