-- Etiqueta del fruto, comentarios del tratamiento y resultados obtenidos (CC-019).
-- Cambios aditivos: solo agrega columnas opcionales a public.analisis; no modifica datos.
-- Ejecutar una sola vez desde el SQL Editor de Supabase ANTES de desplegar la API nueva.
-- Es seguro ejecutarlo más de una vez.

ALTER TABLE public.analisis ADD COLUMN IF NOT EXISTS etiqueta VARCHAR(60);
ALTER TABLE public.analisis ADD COLUMN IF NOT EXISTS comentario_tratamiento VARCHAR(1000);
ALTER TABLE public.analisis ADD COLUMN IF NOT EXISTS resultados VARCHAR(5000);
ALTER TABLE public.analisis ADD COLUMN IF NOT EXISTS resultados_actualizado_en TIMESTAMPTZ;

-- Búsqueda por etiqueta dentro del historial de cada usuario
CREATE INDEX IF NOT EXISTS ix_analisis_usuario_etiqueta ON public.analisis (usuario_id, lower(etiqueta));
