"""Endpoints de autenticación: registro, inicio de sesión y usuario actual (RF-01, RF-02)."""
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario
from schemas import Error, LoginEntrada, RegistroEntrada, TokenSalida, UsuarioPublico
from seguridad import (
    HASH_FICTICIO, cifrar_contrasena, crear_token, get_usuario_actual,
    minutos_expiracion, verificar_contrasena,
)

MAX_INTENTOS = 5           # intentos fallidos consecutivos antes del bloqueo (RNF-12)
MINUTOS_BLOQUEO = 15

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

CORREO_REPETIDO = "Ya existe una cuenta con ese correo."
CREDENCIALES_INCORRECTAS = "Correo o contraseña incorrectos."


def _buscar_por_correo(db: Session, correo: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(func.lower(Usuario.correo) == correo))


def _bloqueado(minutos: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Demasiados intentos fallidos. Intente de nuevo en {minutos} minuto(s).",
        headers={"Retry-After": str(minutos * 60)},
    )


@router.post(
    "/registro",
    status_code=status.HTTP_201_CREATED,
    response_model=UsuarioPublico,
    summary="Crear una cuenta",
    responses={409: {"model": Error, "description": "Correo repetido"},
               422: {"model": Error, "description": "Datos inválidos"}},
)
def registro(datos: RegistroEntrada, db: Session = Depends(get_db)):
    """Crea una cuenta con rol `usuario`. La contraseña se guarda cifrada con bcrypt."""
    if _buscar_por_correo(db, datos.correo) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)

    usuario = Usuario(
        nombre=datos.nombre,
        correo=datos.correo,
        contrasena_hash=cifrar_contrasena(datos.contrasena),
    )
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError:   # dos registros simultáneos con el mismo correo
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
    db.refresh(usuario)
    return usuario


@router.post(
    "/login",
    response_model=TokenSalida,
    summary="Iniciar sesión",
    responses={401: {"model": Error, "description": "Credenciales incorrectas"},
               403: {"model": Error, "description": "Cuenta desactivada"},
               429: {"model": Error, "description": "Bloqueado por intentos fallidos"}},
)
def login(datos: LoginEntrada, db: Session = Depends(get_db)):
    """Devuelve un token JWT. Tras 5 intentos fallidos seguidos la cuenta se bloquea 15 minutos."""
    usuario = _buscar_por_correo(db, datos.correo)
    if usuario is None:
        verificar_contrasena(datos.contrasena, HASH_FICTICIO)   # mismo tiempo de respuesta
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CREDENCIALES_INCORRECTAS)

    ahora = datetime.now(timezone.utc)
    if usuario.bloqueado_hasta is not None and usuario.bloqueado_hasta > ahora:
        restante = usuario.bloqueado_hasta - ahora
        raise _bloqueado(max(1, -(-int(restante.total_seconds()) // 60)))

    if not verificar_contrasena(datos.contrasena, usuario.contrasena_hash):
        # Incremento en la BD (no en Python) para que dos intentos simultáneos cuenten ambos
        intentos = db.scalar(
            update(Usuario).where(Usuario.id == usuario.id)
            .values(intentos_fallidos=Usuario.intentos_fallidos + 1)
            .returning(Usuario.intentos_fallidos)
        )
        if intentos >= MAX_INTENTOS:
            db.execute(
                update(Usuario).where(Usuario.id == usuario.id)
                .values(intentos_fallidos=0,
                        bloqueado_hasta=ahora + timedelta(minutes=MINUTOS_BLOQUEO))
            )
            db.commit()
            raise _bloqueado(MINUTOS_BLOQUEO)
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, CREDENCIALES_INCORRECTAS)

    if not usuario.activo:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "La cuenta está desactivada.")

    if usuario.intentos_fallidos or usuario.bloqueado_hasta:
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        db.commit()

    return TokenSalida(
        access_token=crear_token(usuario),
        expira_en=minutos_expiracion() * 60,
        usuario=UsuarioPublico.model_validate(usuario),
    )


@router.get(
    "/yo",
    response_model=UsuarioPublico,
    summary="Usuario de la sesión actual",
    responses={401: {"model": Error, "description": "Sin token, token inválido o expirado"}},
)
def yo(usuario: Usuario = Depends(get_usuario_actual)):
    """Ruta protegida: requiere el token en el botón **Authorize**."""
    return usuario
