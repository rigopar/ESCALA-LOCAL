"""Aprobación de cuentas por un administrador.

Con `ESCALA_REQUIERE_APROBACION=true`, las cuentas nuevas (por registro o por Google) nacen
"pendiente" y no pueden entrar hasta que un administrador las apruebe. Las cuentas que ya
existían quedan "aprobada" (valor por defecto de la columna), así que nadie pierde el acceso.
"""
from __future__ import annotations

import html as html_lib
import logging
import os

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from correo import enviar_correo
from database import get_db
from models import Usuario
from schemas import Error, SolicitudSalida
from seguridad import requiere_administrador

log = logging.getLogger("escala.administracion")

router = APIRouter(prefix="/api/admin", tags=["Administración"])

ESTADOS_LISTA = ("pendiente", "aprobada", "rechazada")


def requiere_aprobacion() -> bool:
    return os.getenv("ESCALA_REQUIERE_APROBACION", "").strip().lower() in ("1", "true", "si", "sí", "yes", "on")


def _url_frontend() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def correos_administradores(db: Session) -> list[str]:
    """Correos de los administradores activos, más los de ADMIN_CORREOS (separados por coma)."""
    de_la_base = db.scalars(
        select(Usuario.correo).where(Usuario.rol == "administrador", Usuario.activo.is_(True))
    ).all()
    extra = [c.strip() for c in os.getenv("ADMIN_CORREOS", "").split(",") if c.strip()]
    vistos: dict[str, str] = {}
    for correo in [*de_la_base, *extra]:
        vistos.setdefault(correo.lower(), correo)
    return list(vistos.values())


def avisar_solicitud(tareas: BackgroundTasks, db: Session, usuario: Usuario) -> None:
    """Avisa por correo a los administradores que hay una solicitud nueva (si hay servidor de correo)."""
    enlace = f"{_url_frontend()}/"
    asunto = "Nueva solicitud de cuenta en Escala"
    texto = (
        f"{usuario.nombre} ({usuario.correo}) pidió una cuenta en Escala.\n\n"
        f"Revísala en la pantalla \"Solicitudes\" para aprobarla o rechazarla:\n{enlace}\n"
    )
    html = (
        f"<p><strong>{html_lib.escape(usuario.nombre)}</strong> ({html_lib.escape(usuario.correo)}) "
        "pidió una cuenta en Escala.</p>"
        f'<p>Revísala en la pantalla "Solicitudes" para aprobarla o rechazarla: '
        f'<a href="{html_lib.escape(enlace)}">abrir Escala</a></p>'
    )
    for destino in correos_administradores(db):
        tareas.add_task(enviar_correo, destino, asunto, texto, html)


def _avisar_decision(tareas: BackgroundTasks, usuario: Usuario, aprobada: bool) -> None:
    if aprobada:
        asunto = "Tu cuenta de Escala fue aprobada"
        texto = f"Hola, {usuario.nombre}.\n\nTu cuenta fue aprobada. Ya puedes iniciar sesión:\n\n{_url_frontend()}/\n"
        html = (
            f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
            f'<p>Tu cuenta fue aprobada. Ya puedes <a href="{html_lib.escape(_url_frontend())}/">iniciar sesión en Escala</a>.</p>'
        )
    else:
        asunto = "Tu solicitud de cuenta en Escala"
        texto = (
            f"Hola, {usuario.nombre}.\n\nTu solicitud de cuenta no fue aprobada. "
            "Si crees que es un error, escribe al equipo de soporte de Escala.\n"
        )
        html = (
            f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
            "<p>Tu solicitud de cuenta no fue aprobada. Si crees que es un error, escribe al equipo de soporte de Escala.</p>"
        )
    tareas.add_task(enviar_correo, usuario.correo, asunto, texto, html)


@router.get(
    "/solicitudes",
    response_model=list[SolicitudSalida],
    summary="Solicitudes de cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error, "description": "No es administrador"}},
)
def listar_solicitudes(
    estado: str = Query("pendiente", description="pendiente, aprobada o rechazada"),
    _admin: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    if estado not in ESTADOS_LISTA:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El estado debe ser pendiente, aprobada o rechazada.")
    return db.scalars(
        select(Usuario).where(Usuario.estado == estado).order_by(Usuario.fecha_registro.desc(), Usuario.id.desc())
    ).all()


def _decidir(db: Session, tareas: BackgroundTasks, usuario_id: int, estado: str) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if usuario is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa cuenta.")
    if usuario.rol == "administrador" and estado != "aprobada":
        raise HTTPException(status.HTTP_409_CONFLICT, "No se puede rechazar a un administrador.")
    cambio = usuario.estado != estado
    usuario.estado = estado
    db.commit()
    db.refresh(usuario)
    if cambio:
        _avisar_decision(tareas, usuario, aprobada=estado == "aprobada")
    return usuario


@router.post(
    "/usuarios/{usuario_id}/aprobar",
    response_model=SolicitudSalida,
    summary="Aprobar una cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}, 404: {"model": Error}},
)
def aprobar(usuario_id: int, tareas: BackgroundTasks, _admin: Usuario = Depends(requiere_administrador),
            db: Session = Depends(get_db)):
    return _decidir(db, tareas, usuario_id, "aprobada")


@router.post(
    "/usuarios/{usuario_id}/rechazar",
    response_model=SolicitudSalida,
    summary="Rechazar una cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}, 404: {"model": Error}, 409: {"model": Error}},
)
def rechazar(usuario_id: int, tareas: BackgroundTasks, _admin: Usuario = Depends(requiere_administrador),
             db: Session = Depends(get_db)):
    return _decidir(db, tareas, usuario_id, "rechazada")
