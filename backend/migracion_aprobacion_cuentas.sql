-- Aprobación de cuentas por un administrador (CC-023).
-- Ejecutar una sola vez en Supabase -> SQL Editor ANTES de desplegar la API nueva.
-- Es seguro ejecutarlo más de una vez. Las cuentas que ya existen quedan APROBADAS: nadie pierde el acceso.

ALTER TABLE public.usuarios ADD COLUMN IF NOT EXISTS estado VARCHAR(12) NOT NULL DEFAULT 'aprobada';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_usuarios_estado' AND conrelid = 'public.usuarios'::regclass
    ) THEN
        ALTER TABLE public.usuarios
            ADD CONSTRAINT ck_usuarios_estado CHECK (estado IN ('pendiente', 'aprobada', 'rechazada'));
    END IF;
END
$$;

-- Para tener al menos un administrador que apruebe solicitudes, cambia el rol de TU cuenta
-- (reemplaza el correo por el de tu cuenta de Escala):
-- UPDATE public.usuarios SET rol = 'administrador' WHERE lower(correo) = lower('tu-correo@ejemplo.com');
