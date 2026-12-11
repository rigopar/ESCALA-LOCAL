"""Prepara la base de datos de Escala en el PostgreSQL local (el que se administra con pgAdmin 4).

Qué hace:
  1. Se conecta como superusuario (postgres) con la contraseña que se eligió al instalar PostgreSQL.
  2. Crea (o actualiza) el usuario de base de datos "escala" con una contraseña aleatoria.
  3. Crea la base de datos "escala" si no existe y le aplica schema_local.sql.
  4. Actualiza backend/.env: DATABASE_URL local, FRONTEND_URL, TELEGRAM_MODO=polling, y
     desactiva las variables SUPABASE_*. Antes guarda una copia en backend/.env.respaldo-supabase.

Es seguro ejecutarlo varias veces: no borra tablas ni datos.

Uso (desde la carpeta backend):
    python configurar_bd_local.py
    python configurar_bd_local.py --host localhost --puerto 5432 --admin postgres
"""
import argparse
import getpass
import os
import re
import secrets
import shutil
import sys
from pathlib import Path

import psycopg
from psycopg import sql

CARPETA = Path(__file__).resolve().parent
ARCHIVO_ENV = CARPETA / ".env"
RESPALDO_ENV = CARPETA / ".env.respaldo-supabase"
ESQUEMA = CARPETA / "schema_local.sql"
URL_LOCAL = "http://localhost:8000"


def _secreto_debil(valor: str) -> bool:
    """Vacío, corto o el texto de ejemplo de .env.example (público en el repositorio)."""
    return len(valor) < 32 or valor.startswith("cambie-esto")


def _actualizar_env(database_url: str) -> None:
    if ARCHIVO_ENV.exists() and not RESPALDO_ENV.exists():
        shutil.copyfile(ARCHIVO_ENV, RESPALDO_ENV)
        print(f"Copia del .env anterior: {RESPALDO_ENV.name}")
    if not ARCHIVO_ENV.exists():
        shutil.copyfile(CARPETA / ".env.example", ARCHIVO_ENV)

    lineas = ARCHIVO_ENV.read_text(encoding="utf-8").splitlines()
    valores = {
        "DATABASE_URL": database_url,
        "FRONTEND_URL": URL_LOCAL,
        "TELEGRAM_MODO": "polling",
    }
    vistos: set[str] = set()
    salida: list[str] = []
    for linea in lineas:
        clave = linea.split("=", 1)[0].strip() if "=" in linea and not linea.lstrip().startswith("#") else None
        if clave in valores:
            salida.append(f"{clave}={valores[clave]}")
            vistos.add(clave)
        elif clave and clave.startswith("SUPABASE_"):
            salida.append(f"# (ya no se usa: servidor local) {linea}")
        elif clave == "JWT_SECRETO" and _secreto_debil(linea.split("=", 1)[1].strip()):
            salida.append(f"JWT_SECRETO={secrets.token_urlsafe(48)}")
        else:
            salida.append(linea)
    faltantes = [c for c in valores if c not in vistos]
    if faltantes:
        salida.append("")
        salida.append("# Servidor local")
        salida.extend(f"{c}={valores[c]}" for c in faltantes)
    if not any(re.match(r"\s*JWT_SECRETO\s*=", l) for l in salida):
        salida.append(f"JWT_SECRETO={secrets.token_urlsafe(48)}")
    ARCHIVO_ENV.write_text("\n".join(salida) + "\n", encoding="utf-8")
    print("backend/.env actualizado para el servidor local.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--puerto", type=int, default=5432)
    parser.add_argument("--admin", default="postgres", help="Superusuario de PostgreSQL (por defecto postgres)")
    parser.add_argument("--base", default="escala", help="Nombre de la base de datos")
    parser.add_argument("--usuario", default="escala", help="Usuario dueño de la base")
    parser.add_argument("--sin-env", action="store_true", help="No modifica backend/.env (solo muestra DATABASE_URL)")
    args = parser.parse_args()

    contrasena_admin = os.getenv("PGPASSWORD") or getpass.getpass(
        f"Contraseña del usuario '{args.admin}' de PostgreSQL (la que pusiste al instalarlo): "
    )
    contrasena_app = secrets.token_urlsafe(24)

    try:
        with psycopg.connect(
            host=args.host, port=args.puerto, user=args.admin, password=contrasena_admin,
            dbname="postgres", autocommit=True, connect_timeout=5,
        ) as conexion:
            existe_rol = conexion.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (args.usuario,)).fetchone()
            orden = "ALTER ROLE {} WITH LOGIN PASSWORD {}" if existe_rol else "CREATE ROLE {} WITH LOGIN PASSWORD {}"
            conexion.execute(sql.SQL(orden).format(sql.Identifier(args.usuario), sql.Literal(contrasena_app)))
            print(f"Usuario '{args.usuario}' {'actualizado' if existe_rol else 'creado'}.")

            existe_base = conexion.execute("SELECT 1 FROM pg_database WHERE datname = %s", (args.base,)).fetchone()
            if not existe_base:
                conexion.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(args.base), sql.Identifier(args.usuario)))
                print(f"Base de datos '{args.base}' creada.")
            else:
                conexion.execute(sql.SQL("ALTER DATABASE {} OWNER TO {}").format(
                    sql.Identifier(args.base), sql.Identifier(args.usuario)))
                print(f"La base de datos '{args.base}' ya existía; se conserva.")
    except psycopg.OperationalError as error:
        print(f"\nNo se pudo conectar a PostgreSQL en {args.host}:{args.puerto} como '{args.admin}'.")
        print("Revisa que el servicio de PostgreSQL esté encendido y que la contraseña sea correcta.")
        print(f"Detalle: {str(error).strip()}")
        return 1

    # El esquema público de PostgreSQL 15+ solo permite crear tablas a su dueño
    with psycopg.connect(
        host=args.host, port=args.puerto, user=args.admin, password=contrasena_admin,
        dbname=args.base, autocommit=True, connect_timeout=5,
    ) as conexion:
        conexion.execute(sql.SQL("ALTER SCHEMA public OWNER TO {}").format(sql.Identifier(args.usuario)))

    with psycopg.connect(
        host=args.host, port=args.puerto, user=args.usuario, password=contrasena_app,
        dbname=args.base, autocommit=True, connect_timeout=5,
    ) as conexion:
        conexion.execute(ESQUEMA.read_text(encoding="utf-8"))
        tablas = [fila[0] for fila in conexion.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")]
    print("Esquema aplicado. Tablas:", ", ".join(tablas))

    database_url = f"postgresql://{args.usuario}:{contrasena_app}@{args.host}:{args.puerto}/{args.base}"
    if args.sin_env:
        print(f"DATABASE_URL={database_url}")
    else:
        _actualizar_env(database_url)
    print("\nListo. La base de datos local está preparada.")
    print("En pgAdmin 4 la verás en Servers -> PostgreSQL -> Databases -> escala.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
