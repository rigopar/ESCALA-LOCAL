-- Verificación de correo al registrarse. Ejecutar UNA SOLA VEZ en Supabase -> SQL Editor,
-- ANTES de desplegar la API que la usa.
-- Las cuentas que ya existen quedan como verificadas para que sigan entrando.
-- No lo vuelva a ejecutar después: marcaría como verificadas las cuentas nuevas que aún no confirman.

ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS correo_verificado_en TIMESTAMPTZ;
UPDATE usuarios SET correo_verificado_en = COALESCE(fecha_registro, now()) WHERE correo_verificado_en IS NULL;
