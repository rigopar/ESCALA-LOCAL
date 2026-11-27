-- CC-041 · Baja lógica de cuentas, fecha de aprobación de solicitudes y recálculo de grados.
-- Ejecutar una sola vez en Supabase -> SQL Editor ANTES de desplegar la API nueva.
-- Es seguro ejecutarlo más de una vez. No borra ningún dato.

-- 1) Fecha en que un administrador aprobó o rechazó la solicitud.
--    Las cuentas anteriores quedan con NULL: la pantalla muestra "—" porque no se registró esa fecha.
ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS estado_actualizado_en TIMESTAMPTZ;

-- 2) Baja lógica: "Eliminar cuenta" ya no borra el registro; pone activo = false y esta fecha.
ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS eliminado_en TIMESTAMPTZ;

-- 3) Grados de análisis antiguos. La API ya calcula el grado desde el porcentaje y el fruto, así que
--    este paso solo deja la columna guardada igual a lo que se muestra (por ejemplo, análisis de
--    aguacate guardados antes de que tuviera su propia escala de 5 grados).
--    Mismos límites continuos que backend/clasificacion.py, sobre el porcentaje de 2 decimales.
UPDATE public.analisis_detalles AS d
SET grado = CASE
    WHEN a.porcentaje_danio <= 0 THEN 0
    WHEN a.tipo_fruto = 'aguacate' THEN
        CASE WHEN a.porcentaje_danio <= 25 THEN 1
             WHEN a.porcentaje_danio <= 50 THEN 2
             WHEN a.porcentaje_danio <= 75 THEN 3
             ELSE 4 END
    ELSE
        CASE WHEN a.porcentaje_danio <= 10 THEN 1
             WHEN a.porcentaje_danio <= 25 THEN 2
             WHEN a.porcentaje_danio <= 50 THEN 3
             WHEN a.porcentaje_danio <= 75 THEN 4
             ELSE 5 END
END
FROM public.analisis AS a
WHERE a.id = d.analisis_id
  AND d.grado IS DISTINCT FROM (CASE
    WHEN a.porcentaje_danio <= 0 THEN 0
    WHEN a.tipo_fruto = 'aguacate' THEN
        CASE WHEN a.porcentaje_danio <= 25 THEN 1 WHEN a.porcentaje_danio <= 50 THEN 2
             WHEN a.porcentaje_danio <= 75 THEN 3 ELSE 4 END
    ELSE
        CASE WHEN a.porcentaje_danio <= 10 THEN 1 WHEN a.porcentaje_danio <= 25 THEN 2
             WHEN a.porcentaje_danio <= 50 THEN 3 WHEN a.porcentaje_danio <= 75 THEN 4 ELSE 5 END
END);
