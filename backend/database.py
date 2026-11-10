"""Conexión a la base de datos (PostgreSQL en Supabase) con SQLAlchemy.

La cadena de conexión se lee de la variable de entorno DATABASE_URL, que se
define en el archivo .env (nunca se sube a GitHub; ver .env.example).

El motor se crea la primera vez que se necesita. Así el servidor arranca aunque
todavía no exista la base de datos, y la demo de /api/analizar sigue funcionando.
"""
import logging
import os
from functools import lru_cache

from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, Engine, make_url
from sqlalchemy.orm import DeclarativeBase, Session

load_dotenv()

log = logging.getLogger("escala.bd")

TABLAS_ESPERADAS = ("usuarios", "analisis", "tratamientos", "tokens_recuperacion")
HOSTS_LOCALES = {None, "", "localhost", "127.0.0.1", "::1"}


class Base(DeclarativeBase):
    """Clase base de todos los modelos (ver models.py)."""


def preparar_url(cadena: str) -> tuple[URL, dict]:
    """Convierte la cadena que da Supabase en una URL para SQLAlchemy + psycopg 3.

    - Acepta postgres://, postgresql:// o postgresql+psycopg://.
    - Exige SSL cuando el servidor no es local (RNF-05).
    - Con el pooler en modo transacción (puerto 6543) desactiva las sentencias
      preparadas, que ese modo no soporta.
    """
    url = make_url(cadena.strip())
    if url.drivername in ("postgres", "postgresql"):
        url = url.set(drivername="postgresql+psycopg")

    connect_args: dict = {"connect_timeout": 5}
    if url.host not in HOSTS_LOCALES and "sslmode" not in url.query:
        connect_args["sslmode"] = "require"
    if url.port == 6543:
        connect_args["prepare_threshold"] = None
    return url, connect_args


@lru_cache(maxsize=1)
def obtener_engine() -> Engine | None:
    """Devuelve el motor de conexión, o None si DATABASE_URL no está definida."""
    cadena = os.getenv("DATABASE_URL", "").strip()
    if not cadena:
        return None
    url, connect_args = preparar_url(cadena)
    return create_engine(
        url,
        connect_args=connect_args,
        pool_pre_ping=True,   # detecta conexiones cortadas por el servidor
        pool_size=5,          # capas gratuitas: pocas conexiones
        max_overflow=5,
        pool_recycle=1800,
    )


def get_db():
    """Dependencia de FastAPI: entrega una sesión y la cierra al terminar.

    Uso:  def endpoint(db: Session = Depends(get_db)): ...
    """
    engine = obtener_engine()
    if engine is None:
        raise HTTPException(503, "La base de datos no está configurada.")
    with Session(engine) as sesion:
        yield sesion


def estado_bd() -> dict:
    """Estado de la conexión a la base de datos, para /api/salud."""
    engine = obtener_engine()
    if engine is None:
        return {
            "estado": "sin_configurar",
            "detalle": "Falta la variable DATABASE_URL en el archivo .env",
        }
    try:
        with engine.connect() as conexion:
            conexion.execute(text("SELECT 1"))
            existentes = set(inspect(conexion).get_table_names())
    except Exception:
        # El detalle va al registro del servidor; al cliente no se le expone.
        log.exception("No se pudo conectar a la base de datos")
        return {
            "estado": "error",
            "detalle": "No se pudo conectar. Revise DATABASE_URL y los registros del servidor.",
        }
    return {
        "estado": "conectada",
        "tablas_faltantes": [t for t in TABLAS_ESPERADAS if t not in existentes],
    }
