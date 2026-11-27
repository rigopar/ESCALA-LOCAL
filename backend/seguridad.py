"""Contraseñas (bcrypt), tokens JWT y la dependencia que protege rutas (RF-02, RNF-06).

Configuración en .env (ver .env.example):
    JWT_SECRETO              cadena aleatoria de al menos 32 caracteres
    JWT_EXPIRACION_MINUTOS   vida del token (por defecto 60)

Para proteger una ruta:
    def endpoint(usuario: Usuario = Depends(get_usuario_actual)): ...
"""
import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario

ALGORITMO = "HS256"
MIN_LARGO_SECRETO = 32
MAX_BYTES_BCRYPT = 72

esquema_bearer = HTTPBearer(
    auto_error=False,
    description="Pegue el access_token que devuelve POST /api/auth/login",
)


# --- Contraseñas -------------------------------------------------------------

def cifrar_contrasena(contrasena: str) -> str:
    return bcrypt.hashpw(contrasena.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verificar_contrasena(contrasena: str, contrasena_hash: str) -> bool:
    datos = contrasena.encode("utf-8")
    if len(datos) > MAX_BYTES_BCRYPT:   # nunca pudo registrarse una así
        return False
    return bcrypt.checkpw(datos, contrasena_hash.encode("ascii"))


# Hash de una contraseña cualquiera. Se compara contra él cuando el correo no existe,
# para que esa respuesta tarde lo mismo y no delate qué correos están registrados.
HASH_FICTICIO = cifrar_contrasena("contrasena-ficticia")


# --- Tokens ------------------------------------------------------------------

def _secreto() -> str:
    secreto = os.getenv("JWT_SECRETO", "").strip()
    # El texto de ejemplo de .env.example es público: no sirve como secreto
    if len(secreto) < MIN_LARGO_SECRETO or secreto.startswith("cambie-esto"):
        raise HTTPException(
            503,
            "La autenticación no está configurada: falta JWT_SECRETO en .env "
            f"(mínimo {MIN_LARGO_SECRETO} caracteres).",
        )
    return secreto


def minutos_expiracion() -> int:
    return int(os.getenv("JWT_EXPIRACION_MINUTOS", "60"))


def crear_token(usuario: Usuario) -> str:
    ahora = datetime.now(timezone.utc)
    datos = {
        "sub": str(usuario.id),
        "rol": usuario.rol,
        "iat": ahora,
        "exp": ahora + timedelta(minutes=minutos_expiracion()),
    }
    return jwt.encode(datos, _secreto(), algorithm=ALGORITMO)


HORAS_VERIFICACION = 24
PROPOSITO_VERIFICAR = "verificar_correo"


def crear_token_verificacion(usuario: Usuario) -> str:
    """Token firmado del enlace de verificación. Lleva el correo: si cambia, el enlace deja de valer."""
    ahora = datetime.now(timezone.utc)
    datos = {
        "sub": str(usuario.id),
        "prp": PROPOSITO_VERIFICAR,
        "correo": usuario.correo,
        "iat": ahora,
        "exp": ahora + timedelta(hours=HORAS_VERIFICACION),
    }
    return jwt.encode(datos, _secreto(), algorithm=ALGORITMO)


def leer_token_verificacion(token: str) -> tuple[int, str] | None:
    """Devuelve (id de usuario, correo) o None si el enlace es inválido o venció."""
    try:
        datos = jwt.decode(token, _secreto(), algorithms=[ALGORITMO], options={"require": ["exp", "sub"]})
        if datos.get("prp") != PROPOSITO_VERIFICAR:
            return None
        return int(datos["sub"]), str(datos["correo"])
    except (jwt.InvalidTokenError, ValueError, KeyError):
        return None


CUENTA_ELIMINADA = "Esta cuenta fue eliminada. Si fue un error, escribe a soporte para reactivarla."


def mensaje_cuenta_inactiva(usuario: Usuario) -> str:
    """Mensaje para una cuenta con activo = false: dada de baja por la persona o desactivada."""
    return CUENTA_ELIMINADA if usuario.eliminado_en is not None else "La cuenta está desactivada."


def _no_autorizado(mensaje: str) -> HTTPException:
    return HTTPException(401, mensaje, headers={"WWW-Authenticate": "Bearer"})


def get_usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
    db: Session = Depends(get_db),
) -> Usuario:
    """Dependencia: devuelve el usuario dueño del token o responde 401."""
    if credenciales is None:
        raise _no_autorizado("Falta el token. Inicia sesión y envía 'Authorization: Bearer <token>'.")
    try:
        datos = jwt.decode(
            credenciales.credentials, _secreto(), algorithms=[ALGORITMO],
            options={"require": ["exp", "sub"]},
        )
        usuario_id = int(datos["sub"])
        if datos.get("prp"):   # un token de verificación no sirve como sesión
            raise jwt.InvalidTokenError
    except jwt.ExpiredSignatureError:
        raise _no_autorizado("La sesión expiró. Inicia sesión de nuevo.")
    except (jwt.InvalidTokenError, ValueError):
        raise _no_autorizado("El token no es válido.")

    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise _no_autorizado("La cuenta no existe.")
    # Baja lógica: los tokens emitidos antes de eliminar la cuenta dejan de valer de inmediato
    if not usuario.activo:
        raise _no_autorizado(mensaje_cuenta_inactiva(usuario))
    if usuario.estado != "aprobada":   # cuenta pendiente o rechazada: la sesión no sirve
        raise _no_autorizado("Tu cuenta no está aprobada.")
    # Tras restablecer la contraseña, las sesiones abiertas antes quedan cerradas (RF-03)
    cambio = usuario.contrasena_actualizada
    if cambio is not None and cambio.tzinfo is None:   # SQLite no guarda la zona; siempre es UTC
        cambio = cambio.replace(tzinfo=timezone.utc)
    if cambio is not None and int(datos.get("iat", 0)) < int(cambio.timestamp()):
        raise _no_autorizado("La contraseña cambió. Inicia sesión de nuevo.")
    return usuario


def requiere_administrador(usuario: Usuario = Depends(get_usuario_actual)) -> Usuario:
    """Dependencia para rutas solo de administrador (RNF-08)."""
    if usuario.rol != "administrador":
        raise HTTPException(403, "Esta acción solo la puede realizar un administrador.")
    return usuario
