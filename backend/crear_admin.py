"""Crea (o restablece) la cuenta de administrador de Escala.

No hay registro público: el administrador entra con estas credenciales y desde
Administración -> Usuarios da de alta a las demás personas.

Uso (desde la carpeta backend, con DATABASE_URL en .env):
    python crear_admin.py --correo admin@escala.local --nombre "Administrador"
        (pide la contraseña sin mostrarla)
    python crear_admin.py --correo admin@escala.local --contrasena "..."

Si ya existe una cuenta con ese correo, la convierte en administrador activo y le
asigna la contraseña indicada. Opcional: --solo-admin desactiva todas las demás cuentas.
"""
import argparse
import getpass
import sys
from datetime import datetime, timezone

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from database import obtener_engine
from models import Usuario
from schemas import validar_contrasena_nueva, validar_correo
from seguridad import cifrar_contrasena


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--correo", required=True)
    parser.add_argument("--nombre", default="Administrador")
    parser.add_argument("--contrasena")
    parser.add_argument("--solo-admin", action="store_true", help="Desactiva las demás cuentas")
    args = parser.parse_args()

    correo = args.correo.strip().lower()
    contrasena = args.contrasena or getpass.getpass("Contraseña del administrador: ")
    try:
        validar_correo(correo)
        if len(contrasena) < 8:
            raise ValueError("La contraseña debe tener al menos 8 caracteres")
        validar_contrasena_nueva(contrasena)
    except ValueError as error:
        print(f"Error: {error}.")
        return 1

    engine = obtener_engine()
    if engine is None:
        print("Falta DATABASE_URL en backend/.env. Ejecuta primero configurar_servidor_local.bat.")
        return 1

    ahora = datetime.now(timezone.utc)
    with Session(engine) as db:
        admin = db.scalar(select(Usuario).where(func.lower(Usuario.correo) == correo))
        if admin is None:
            admin = Usuario(nombre=args.nombre, correo=correo, contrasena_hash="")
            db.add(admin)
            accion = "creada"
        else:
            accion = "actualizada"
        admin.nombre = args.nombre
        admin.contrasena_hash = cifrar_contrasena(contrasena)
        admin.contrasena_actualizada = ahora.replace(microsecond=0)
        admin.rol = "administrador"
        admin.activo = True
        admin.estado = "aprobada"
        admin.estado_actualizado_en = ahora
        admin.correo_verificado_en = ahora
        admin.eliminado_en = None
        admin.intentos_fallidos = 0
        admin.bloqueado_hasta = None
        db.flush()
        desactivadas = 0
        if args.solo_admin:
            desactivadas = db.execute(
                update(Usuario).where(Usuario.id != admin.id, Usuario.activo.is_(True)).values(activo=False)
            ).rowcount
        db.commit()
    print(f"Cuenta de administrador {accion}: {correo}")
    if args.solo_admin:
        print(f"Cuentas desactivadas: {desactivadas} (se pueden reactivar desde Administración -> Usuarios).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
