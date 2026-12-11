"""Aprobación de cuentas por un administrador.

Con `ESCALA_REQUIERE_APROBACION=true`, las cuentas nuevas nacen
"pendiente" y no pueden entrar hasta que un administrador las apruebe. Las cuentas que ya
existían quedan "aprobada" (valor por defecto de la columna), así que nadie pierde el acceso.
"""
from __future__ import annotations

import html as html_lib
import logging
import os
import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from correo import enviar_correo
from database import get_db
from clasificacion import clasificar_grado
from exportacion import MIME_XLSX, ZONA, FilaExportacion, generar_libro
from models import Analisis, Usuario
from schemas import (
    ActivoEntrada, AnalisisArchivo, ArchivoSalida, ContrasenaAdminEntrada, Error, NuevoUsuarioEntrada,
    ResumenAdmin, SolicitudSalida, UsuarioPublico,
)
from seguridad import cifrar_contrasena, requiere_administrador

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
    "/resumen",
    response_model=ResumenAdmin,
    summary="Contador de solicitudes pendientes (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}},
)
def resumen(_admin: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    pendientes = db.scalar(
        select(func.count()).select_from(Usuario)
        .where(Usuario.estado == "pendiente", Usuario.eliminado_en.is_(None))
    ) or 0
    return ResumenAdmin(pendientes=pendientes)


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
        # Las cuentas dadas de baja no son solicitudes: se ocultan de las tres listas
        select(Usuario).where(
            Usuario.estado == estado,
            Usuario.eliminado_en.is_(None),
            func.lower(Usuario.correo) != CORREO_ARCHIVO,
        ).order_by(Usuario.fecha_registro.desc(), Usuario.id.desc())
    ).all()


def _decidir(db: Session, tareas: BackgroundTasks, usuario_id: int, estado: str) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if usuario is None or usuario.eliminado_en is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa cuenta.")
    if usuario.rol == "administrador" and estado != "aprobada":
        raise HTTPException(status.HTTP_409_CONFLICT, "No se puede rechazar a un administrador.")
    cambio = usuario.estado != estado
    usuario.estado = estado
    if cambio:
        usuario.estado_actualizado_en = datetime.now(timezone.utc)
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


# --- Usuarios -------------------------------------------------------------------
# No hay registro público: el administrador crea las cuentas y estas entran directo
# (sin verificación de correo ni aprobación).

CORREO_REPETIDO_ADMIN = "Ya existe una cuenta con ese correo."


def _usuario_gestionable(db: Session, usuario_id: int) -> Usuario:
    usuario = db.get(Usuario, usuario_id)
    if usuario is None or usuario.eliminado_en is not None or usuario.correo.lower() == CORREO_ARCHIVO:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa cuenta.")
    return usuario


@router.get(
    "/usuarios",
    response_model=list[UsuarioPublico],
    summary="Cuentas de Escala (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}},
)
def listar_usuarios(_admin: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    return db.scalars(
        select(Usuario).where(
            Usuario.eliminado_en.is_(None),
            func.lower(Usuario.correo) != CORREO_ARCHIVO,
        ).order_by(Usuario.nombre, Usuario.id)
    ).all()


@router.post(
    "/usuarios",
    status_code=status.HTTP_201_CREATED,
    response_model=UsuarioPublico,
    summary="Crear una cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}, 409: {"model": Error}, 422: {"model": Error}},
)
def crear_usuario(datos: NuevoUsuarioEntrada, _admin: Usuario = Depends(requiere_administrador),
                  db: Session = Depends(get_db)):
    """La cuenta queda activa, aprobada y con el correo confirmado: puede iniciar sesión de inmediato."""
    if db.scalar(select(Usuario.id).where(func.lower(Usuario.correo) == datos.correo)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO_ADMIN)
    ahora = datetime.now(timezone.utc)
    usuario = Usuario(
        nombre=datos.nombre,
        correo=datos.correo,
        contrasena_hash=cifrar_contrasena(datos.contrasena),
        rol=datos.rol,
        estado="aprobada",
        estado_actualizado_en=ahora,
        correo_verificado_en=ahora,
    )
    db.add(usuario)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO_ADMIN)
    db.refresh(usuario)
    return usuario


@router.post(
    "/usuarios/{usuario_id}/contrasena",
    response_model=UsuarioPublico,
    summary="Asignar una contraseña nueva a una cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}, 404: {"model": Error}, 422: {"model": Error}},
)
def asignar_contrasena(usuario_id: int, datos: ContrasenaAdminEntrada,
                       _admin: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    """Cierra las sesiones abiertas de esa cuenta y quita un posible bloqueo por intentos fallidos."""
    usuario = _usuario_gestionable(db, usuario_id)
    usuario.contrasena_hash = cifrar_contrasena(datos.contrasena)
    usuario.contrasena_actualizada = datetime.now(timezone.utc).replace(microsecond=0)
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    db.commit()
    db.refresh(usuario)
    return usuario


@router.post(
    "/usuarios/{usuario_id}/activo",
    response_model=UsuarioPublico,
    summary="Activar o desactivar una cuenta (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}, 404: {"model": Error}, 409: {"model": Error}},
)
def cambiar_activo(usuario_id: int, datos: ActivoEntrada,
                   admin: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    usuario = _usuario_gestionable(db, usuario_id)
    if usuario.id == admin.id and not datos.activo:
        raise HTTPException(status.HTTP_409_CONFLICT, "No puedes desactivar tu propia cuenta.")
    usuario.activo = datos.activo
    db.commit()
    db.refresh(usuario)
    return usuario


# --- Archivo del laboratorio ---------------------------------------------------
# Cuando alguien elimina su cuenta puede dejar sus análisis para el laboratorio. Pasan a una cuenta
# interna que no puede iniciar sesión y no guarda nombre ni correo de la persona.

CORREO_ARCHIVO = "archivo@escala.interno"
NOMBRE_ARCHIVO = "Archivo del laboratorio"


def obtener_o_crear_archivo(db: Session) -> Usuario:
    archivo = db.scalar(select(Usuario).where(func.lower(Usuario.correo) == CORREO_ARCHIVO))
    if archivo is not None:
        return archivo
    archivo = Usuario(
        nombre=NOMBRE_ARCHIVO,
        correo=CORREO_ARCHIVO,
        contrasena_hash=cifrar_contrasena(secrets.token_urlsafe(32)),
        activo=False,
        estado="aprobada",
        correo_verificado_en=datetime.now(timezone.utc),
    )
    db.add(archivo)
    try:
        db.commit()
    except IntegrityError:   # dos eliminaciones a la vez
        db.rollback()
        archivo = db.scalar(select(Usuario).where(func.lower(Usuario.correo) == CORREO_ARCHIVO))
        if archivo is None:
            raise
    else:
        db.refresh(archivo)
    return archivo


def _filtro_archivo(db: Session):
    """Análisis del archivo: los que se dejaron al laboratorio antes de CC-041 y los de cuentas
    dadas de baja (baja lógica), que conservan sus análisis."""
    archivo = db.scalar(select(Usuario.id).where(func.lower(Usuario.correo) == CORREO_ARCHIVO))
    de_bajas = select(Usuario.id).where(Usuario.eliminado_en.is_not(None))
    return or_(Analisis.usuario_id == (archivo if archivo is not None else -1), Analisis.usuario_id.in_(de_bajas))


def _opciones():
    return (selectinload(Analisis.detalle), selectinload(Analisis.tratamiento), selectinload(Analisis.usuario))


@router.get(
    "/archivo",
    response_model=ArchivoSalida,
    summary="Análisis conservados de cuentas eliminadas (administrador)",
    responses={401: {"model": Error}, 403: {"model": Error}},
)
def listar_archivo(
    pagina: int = Query(1, ge=1),
    por_pagina: int = Query(50, ge=1, le=200),
    _admin: Usuario = Depends(requiere_administrador),
    db: Session = Depends(get_db),
):
    filtro = _filtro_archivo(db)
    total = db.scalar(select(func.count()).select_from(Analisis).where(filtro)) or 0
    registros = db.scalars(
        select(Analisis).where(filtro).order_by(Analisis.fecha.desc(), Analisis.id.desc())
        .offset((pagina - 1) * por_pagina).limit(por_pagina).options(*_opciones())
    ).all()
    return ArchivoSalida(total=total, pagina=pagina, elementos=[
        AnalisisArchivo(
            id=r.id, fecha=r.fecha, fruto=r.tipo_fruto, nivel=r.nivel,
            grado=clasificar_grado(float(r.porcentaje_danio), r.tipo_fruto),
            cuenta_eliminada=r.usuario is not None and r.usuario.eliminado_en is not None,
            tipo_tejido=r.detalle.tipo_tejido if r.detalle else None,
            porcentaje=float(r.porcentaje_danio),
            tratamiento=r.tratamiento.nombre if r.tratamiento else None,
            etiqueta=r.etiqueta,
            temperatura_c=float(r.temperatura_c) if r.temperatura_c is not None else None,
            dias_almacenamiento=r.dias_almacenamiento,
        ) for r in registros
    ])


@router.get(
    "/archivo/excel",
    summary="Exportar el archivo del laboratorio a Excel (administrador)",
    response_class=Response,
    responses={200: {"content": {MIME_XLSX: {}}, "description": "Archivo .xlsx"}, 401: {"model": Error}, 403: {"model": Error}},
)
def exportar_archivo(_admin: Usuario = Depends(requiere_administrador), db: Session = Depends(get_db)):
    registros = db.scalars(
        select(Analisis).where(_filtro_archivo(db)).order_by(Analisis.fecha.desc(), Analisis.id.desc())
        .limit(10_000).options(*_opciones())
    ).all()
    filas = [
        FilaExportacion(
            id=str(r.id), etiqueta=r.etiqueta, fruto=r.tipo_fruto,
            tipo_tejido=r.detalle.tipo_tejido if r.detalle else None,
            tratamiento=r.tratamiento.nombre if r.tratamiento else None,
            comentario_tratamiento=r.comentario_tratamiento, resultados=r.resultados,
            temperatura_c=float(r.temperatura_c) if r.temperatura_c is not None else None,
            dias_almacenamiento=r.dias_almacenamiento, porcentaje=float(r.porcentaje_danio),
            grado=clasificar_grado(float(r.porcentaje_danio), r.tipo_fruto),
            fecha_ms=int(r.fecha.astimezone(timezone.utc).timestamp() * 1000),
        ) for r in registros
    ]
    nombre = f"escala_archivo_{datetime.now(ZONA):%Y-%m-%d}.xlsx"
    return Response(content=generar_libro(filas), media_type=MIME_XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"'})
