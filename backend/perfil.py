"""Perfil del usuario de la sesión: nombre, correo, contraseña, foto y eliminación de la cuenta.

Las acciones sensibles (correo, contraseña y eliminar la cuenta) piden la contraseña actual.
Los intentos fallidos cuentan para el mismo bloqueo temporal del inicio de sesión (RNF-12),
así que una sesión abierta no sirve para adivinar la contraseña.
"""
import html as html_lib
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import PurePath

import cv2
import numpy as np
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from administracion import obtener_o_crear_archivo
from analisis import _rutas_objetos
from auth import CORREO_REPETIDO, MAX_INTENTOS, MINUTOS_BLOQUEO, _bloqueado, _buscar_por_correo, _enviar_verificacion
from correo import enviar_correo, smtp_configurado
from database import get_db
from models import Analisis, TokenRecuperacion, Usuario, VerificacionCelular, VerificacionTelegram
from schemas import (
    CambioContrasenaEntrada, CambioCorreoEntrada, CambioCorreoSalida, CanalCelularEntrada,
    CodigoCelularSalida, ConfirmarVerificacionCelularEntrada, EliminarCuentaEntrada,
    EnviarVerificacionCelularEntrada, Error, FotoPerfil,
    PerfilEntrada, TokenSalida, UsuarioPublico,
    ConfirmarVerificacionTelegramEntrada, CodigoTelegramSalida,
    TelegramEstadoSalida, TelegramVinculoSalida,
)
from seguridad import cifrar_contrasena, crear_token, get_usuario_actual, minutos_expiracion, verificar_contrasena
from storage import crear_urls_firmadas, eliminar_objetos, subir_objeto, verificar_configuracion
import verificaciones_celular as otp
import verificaciones_telegram as otp_telegram
import telegram_bot

log = logging.getLogger("escala.perfil")

router = APIRouter(prefix="/api/perfil", tags=["Perfil"])

CONTRASENA_INCORRECTA = "La contraseña actual no es correcta."
MAX_BYTES_FOTO = 5 * 1024 * 1024
MIN_LADO_FOTO = 64
MAX_PIXELES_FOTO = 20_000_000
LADO_FOTO = 320            # la foto se guarda recortada en cuadrado de 320 × 320
EXTENSIONES_FOTO = {".jpg", ".jpeg", ".png", ".webp"}
SEGUNDOS_ENLACE_FOTO = 3600

ERRORES_CONTRASENA = {
    400: {"model": Error, "description": "Contraseña actual incorrecta"},
    401: {"model": Error, "description": "Sin sesión"},
    429: {"model": Error, "description": "Bloqueado por intentos fallidos"},
}


def ruta_foto(usuario_id: int) -> str:
    return f"perfiles/{usuario_id}/foto.jpg"


def _confirmar_contrasena(db: Session, usuario: Usuario, contrasena: str) -> None:
    """Responde 400 si la contraseña no es la actual y 429 si la cuenta está bloqueada.

    No usa 401: el frontend cerraría la sesión por una contraseña mal escrita."""
    ahora = datetime.now(timezone.utc)
    bloqueado_hasta = usuario.bloqueado_hasta
    if bloqueado_hasta is not None and bloqueado_hasta.tzinfo is None:   # SQLite no guarda la zona
        bloqueado_hasta = bloqueado_hasta.replace(tzinfo=timezone.utc)
    if bloqueado_hasta is not None and bloqueado_hasta > ahora:
        restante = bloqueado_hasta - ahora
        raise _bloqueado(max(1, -(-int(restante.total_seconds()) // 60)))

    if not verificar_contrasena(contrasena, usuario.contrasena_hash):
        intentos = db.scalar(
            update(Usuario).where(Usuario.id == usuario.id)
            .values(intentos_fallidos=Usuario.intentos_fallidos + 1)
            .returning(Usuario.intentos_fallidos)
        )
        if intentos >= MAX_INTENTOS:
            db.execute(
                update(Usuario).where(Usuario.id == usuario.id)
                .values(intentos_fallidos=0, bloqueado_hasta=ahora + timedelta(minutes=MINUTOS_BLOQUEO))
            )
            db.commit()
            raise _bloqueado(MINUTOS_BLOQUEO)
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CONTRASENA_INCORRECTA)

    if usuario.intentos_fallidos or usuario.bloqueado_hasta:
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None


def _correo_aviso(nombre: str, asunto: str, parrafo: str) -> tuple[str, str, str]:
    cierre = ("Si no fuiste tú, restablece tu contraseña con «¿Olvidaste tu contraseña?» "
              "en la pantalla de inicio de sesión y avísanos.")
    texto = f"Hola, {nombre}.\n\n{parrafo}\n\n{cierre}"
    html = f"<p>Hola, {html_lib.escape(nombre)}.</p><p>{html_lib.escape(parrafo)}</p><p>{html_lib.escape(cierre)}</p>"
    return asunto, texto, html


# --- Datos --------------------------------------------------------------------

@router.patch("", response_model=UsuarioPublico, summary="Cambiar el nombre",
              responses={401: {"model": Error}, 422: {"model": Error}})
def actualizar_perfil(
    datos: PerfilEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    usuario.nombre = datos.nombre
    db.commit()
    db.refresh(usuario)
    return usuario


@router.get("/telegram", response_model=TelegramEstadoSalida, summary="Consultar la vinculación de Telegram")
def estado_telegram(usuario: Usuario = Depends(get_usuario_actual)):
    return TelegramEstadoSalida(
        vinculado=usuario.telegram_chat_id is not None,
        verificado=usuario.telegram_verificado_en is not None,
    )


@router.post(
    "/telegram/vinculo",
    response_model=TelegramVinculoSalida,
    summary="Crear un enlace de un solo uso para vincular Telegram",
    responses={401: {"model": Error}, 502: {"model": Error}, 503: {"model": Error}},
)
def crear_vinculo_telegram(usuario: Usuario = Depends(get_usuario_actual), db: Session = Depends(get_db)):
    try:
        nombre_bot = telegram_bot.obtener_nombre_bot()
    except telegram_bot.TelegramConfigurationError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    except telegram_bot.TelegramAPIError as error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Telegram no pudo preparar el enlace. Inténtalo de nuevo.",
        ) from error

    token = secrets.token_urlsafe(32)
    usuario.telegram_link_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
    usuario.telegram_link_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
    db.commit()
    return TelegramVinculoSalida(
        detail="Abre el bot y pulsa Iniciar antes de que venza el enlace.",
        url=f"https://t.me/{nombre_bot}?start={token}",
        expira_en=600,
    )


@router.post(
    "/telegram/verificaciones",
    response_model=CodigoTelegramSalida,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enviar un código para verificar la cuenta de Telegram",
    responses={401: {"model": Error}, 409: {"model": Error}, 429: {"model": Error},
               502: {"model": Error}, 503: {"model": Error}},
)
def enviar_verificacion_telegram(
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    if usuario.telegram_verificado_en is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Tu cuenta de Telegram ya está verificada.")
    try:
        verificacion = otp_telegram.iniciar(db, usuario, otp_telegram.PROPOSITO_VERIFICAR)
    except (otp_telegram.TelegramOTPConfigurationError, telegram_bot.TelegramConfigurationError) as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "La verificación por Telegram no está configurada.") from error
    except telegram_bot.TelegramAPIError as error:
        log.error("Telegram no pudo enviar un código para verificar la cuenta.")
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Telegram no pudo enviar el código. Inténtalo de nuevo.") from error
    return CodigoTelegramSalida(
        detail="Enviamos un código a tu Telegram vinculado. Vence en 10 minutos.",
        challenge_id=verificacion.id,
    )


@router.post(
    "/telegram/verificaciones/confirmar",
    response_model=TelegramEstadoSalida,
    summary="Confirmar el código y verificar Telegram",
    responses={400: {"model": Error}, 401: {"model": Error}, 409: {"model": Error}},
)
def confirmar_verificacion_telegram(
    datos: ConfirmarVerificacionTelegramEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    verificacion = db.scalar(
        select(VerificacionTelegram)
        .where(
            VerificacionTelegram.id == datos.challenge_id,
            VerificacionTelegram.usuario_id == usuario.id,
            VerificacionTelegram.proposito == otp_telegram.PROPOSITO_VERIFICAR,
            VerificacionTelegram.usado_en.is_(None),
        )
        .with_for_update()
    )
    if verificacion is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El código no es válido, venció o fue usado.")
    try:
        correcto = otp_telegram.comprobar(verificacion, datos.codigo)
    except otp_telegram.TelegramOTPConfigurationError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "La verificación por Telegram no está configurada.",
        ) from error
    if not correcto:
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El código no es válido, venció o fue usado.")
    if not usuario.telegram_chat_id:
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "Vincula primero tu cuenta de Telegram.")
    usuario.telegram_verificado_en = datetime.now(timezone.utc)
    db.commit()
    return TelegramEstadoSalida(vinculado=True, verificado=True)


@router.post("/celular/verificaciones", response_model=CodigoCelularSalida, status_code=status.HTTP_202_ACCEPTED,
             summary="Enviar un código para verificar o cambiar el celular",
             responses={400: {"model": Error}, 401: {"model": Error}, 409: {"model": Error},
                        422: {"model": Error}, 429: {"model": Error}, 502: {"model": Error},
                        503: {"model": Error}})
def enviar_verificacion_celular(
    datos: EnviarVerificacionCelularEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    if (
        usuario.celular
        and usuario.celular_verificado
        and otp.normalizar_numero(usuario.celular) == datos.celular
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ese número ya está verificado.")
    ocupado = db.scalar(
        select(Usuario.id).where(
            Usuario.id != usuario.id,
            Usuario.celular == datos.celular,
            Usuario.celular_verificado_en.is_not(None),
        )
    )
    if ocupado is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Ese número ya está asociado a otra cuenta.")
    try:
        verificacion = otp.iniciar(
            db, usuario, datos.celular, datos.canal, otp.PROPOSITO_PERFIL
        )
    except (otp.CodigoConfigurationError, telegram_bot.TelegramConfigurationError, telegram_bot.TelegramAPIError) as error:
        raise otp.error_telegram(error) from error
    return CodigoCelularSalida(
        detail="Enviamos un código de 6 dígitos a tu Telegram vinculado. Vence en 10 minutos.",
        challenge_id=verificacion.id,
    )


@router.post("/celular/verificaciones/actual", response_model=CodigoCelularSalida,
             status_code=status.HTTP_202_ACCEPTED,
             summary="Enviar un código al celular de la cuenta actual",
             responses={400: {"model": Error}, 401: {"model": Error}, 422: {"model": Error},
                        429: {"model": Error}, 502: {"model": Error}, 503: {"model": Error}})
def enviar_verificacion_celular_actual(
    datos: CanalCelularEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    if not usuario.celular:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Primero agrega un celular a tu cuenta."
        )
    celular = otp.normalizar_numero(usuario.celular)
    if celular is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "El celular guardado no está en formato internacional. Actualízalo primero.",
        )
    try:
        verificacion = otp.iniciar(
            db, usuario, celular, datos.canal, otp.PROPOSITO_PERFIL
        )
    except (otp.CodigoConfigurationError, telegram_bot.TelegramConfigurationError, telegram_bot.TelegramAPIError) as error:
        raise otp.error_telegram(error) from error
    return CodigoCelularSalida(
        detail="Enviamos un código de 6 dígitos a tu Telegram vinculado. Vence en 10 minutos.",
        challenge_id=verificacion.id,
    )


@router.post("/celular/verificaciones/confirmar", response_model=UsuarioPublico,
             summary="Confirmar el código y guardar el celular",
             responses={400: {"model": Error}, 401: {"model": Error}, 409: {"model": Error},
                        422: {"model": Error}, 502: {"model": Error}, 503: {"model": Error}})
def confirmar_verificacion_celular(
    datos: ConfirmarVerificacionCelularEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    verificacion = db.scalar(
        select(VerificacionCelular)
        .where(
            VerificacionCelular.id == datos.challenge_id,
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.proposito == otp.PROPOSITO_PERFIL,
            VerificacionCelular.usado_en.is_(None),
        )
        .with_for_update()
    )
    if verificacion is None or not otp.codigo_vigente(verificacion):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El código no es válido o expiró.")
    try:
        codigo_correcto = otp.comprobar(verificacion, datos.codigo)
    except otp.CodigoConfigurationError as error:
        raise otp.error_telegram(error) from error
    if not codigo_correcto:
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El código no es válido o expiró.")

    ahora = datetime.now(timezone.utc)
    celular_actual = otp.normalizar_numero(usuario.celular) if usuario.celular else None
    usuario.celular = verificacion.celular
    if celular_actual != verificacion.celular:
        usuario.celular_verificado_en = None
    verificacion.usado_en = ahora
    db.execute(
        update(VerificacionCelular)
        .where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.proposito == otp.PROPOSITO_PERFIL,
            VerificacionCelular.usado_en.is_(None),
            VerificacionCelular.id != verificacion.id,
        )
        .values(usado_en=ahora)
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ese número ya está asociado a otra cuenta."
        ) from error
    db.refresh(usuario)
    return usuario


@router.post("/correo", response_model=CambioCorreoSalida, summary="Cambiar el correo",
             responses={**ERRORES_CONTRASENA, 409: {"model": Error, "description": "Correo en uso"},
                        422: {"model": Error}})
def cambiar_correo(
    datos: CambioCorreoEntrada,
    tareas: BackgroundTasks,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    """Con servidor de correo, el correo nuevo queda pendiente de verificar: la sesión actual
    sigue abierta, pero el próximo inicio de sesión pide abrir el enlace enviado."""
    if datos.correo == usuario.correo.lower():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Ese ya es el correo de tu cuenta.")
    _confirmar_contrasena(db, usuario, datos.contrasena)
    existente = _buscar_por_correo(db, datos.correo)
    if existente is not None and existente.id != usuario.id:
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)

    anterior = usuario.correo
    verificacion_activa = smtp_configurado()
    usuario.correo = datos.correo
    usuario.correo_verificado_en = None if verificacion_activa else datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:   # otra cuenta tomó ese correo al mismo tiempo
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, CORREO_REPETIDO)
    db.refresh(usuario)

    tareas.add_task(enviar_correo, anterior, *_correo_aviso(
        usuario.nombre, "El correo de tu cuenta de Escala cambió",
        f"El correo de tu cuenta de Escala se cambió a {usuario.correo}. Este correo ya no sirve para iniciar sesión.",
    ))
    if verificacion_activa:
        _enviar_verificacion(tareas, usuario)
        mensaje = (f"Correo actualizado. Te enviamos un enlace a {usuario.correo}: ábrelo antes de tu "
                   "próximo inicio de sesión.")
    else:
        mensaje = "Correo actualizado. Úsalo la próxima vez que inicies sesión."
    return CambioCorreoSalida(detail=mensaje, usuario=UsuarioPublico.model_validate(usuario),
                              requiere_verificacion=verificacion_activa)


@router.post("/contrasena", response_model=TokenSalida, summary="Cambiar la contraseña",
             responses={**ERRORES_CONTRASENA, 422: {"model": Error}})
def cambiar_contrasena(
    datos: CambioContrasenaEntrada,
    tareas: BackgroundTasks,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    """Cierra las demás sesiones abiertas y devuelve un token nuevo para seguir en esta."""
    _confirmar_contrasena(db, usuario, datos.actual)
    if datos.nueva == datos.actual:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña nueva debe ser distinta de la actual.")
    usuario.contrasena_hash = cifrar_contrasena(datos.nueva)
    usuario.contrasena_actualizada = datetime.now(timezone.utc).replace(microsecond=0)
    db.commit()
    db.refresh(usuario)
    tareas.add_task(enviar_correo, usuario.correo, *_correo_aviso(
        usuario.nombre, "Tu contraseña de Escala cambió",
        "La contraseña de tu cuenta de Escala se acaba de cambiar desde tu perfil. "
        "Las sesiones abiertas en otros dispositivos se cerraron.",
    ))
    return TokenSalida(
        access_token=crear_token(usuario),
        expira_en=minutos_expiracion() * 60,
        usuario=UsuarioPublico.model_validate(usuario),
    )


@router.post("/eliminar", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar la cuenta",
             responses={**ERRORES_CONTRASENA, 503: {"model": Error, "description": "Storage no configurado"}})
async def eliminar_cuenta(
    datos: EliminarCuentaEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    """Borra la cuenta, todos sus análisis, sus fotos y su foto de perfil. No se puede deshacer.
    Los tratamientos del catálogo no se borran: son compartidos."""
    _confirmar_contrasena(db, usuario, datos.contrasena)
    registros = db.scalars(
        select(Analisis).where(Analisis.usuario_id == usuario.id).options(selectinload(Analisis.vistas))
    ).all()
    conservar = datos.conservar_analisis and bool(registros)
    rutas = [] if conservar else [ruta for registro in registros for ruta in _rutas_objetos(registro)]
    if rutas:   # si Storage no responde se avisa antes de borrar, para no dejar fotos sin dueño
        await run_in_threadpool(verificar_configuracion)

    if conservar:
        # Los análisis (y sus fotos) pasan al Archivo del laboratorio: ya no llevan el nombre ni el correo
        archivo = obtener_o_crear_archivo(db)
        db.execute(update(Analisis).where(Analisis.usuario_id == usuario.id).values(usuario_id=archivo.id))
    else:
        for registro in registros:
            db.delete(registro)
    db.execute(delete(TokenRecuperacion).where(TokenRecuperacion.usuario_id == usuario.id))
    usuario_id = usuario.id
    db.expire_all()
    db.delete(db.get(Usuario, usuario_id))
    db.commit()

    try:
        await run_in_threadpool(eliminar_objetos, [*rutas, ruta_foto(usuario_id)])
    except HTTPException:
        # La cuenta ya no existe; los archivos que queden se pueden limpiar desde Supabase
        log.warning("No se pudieron borrar los archivos de la cuenta eliminada %s.", usuario_id)


# --- Foto ---------------------------------------------------------------------

def _preparar_foto(contenido: bytes) -> bytes:
    """Valida la imagen, la recorta al centro en cuadrado y la guarda como JPEG de 320 px."""
    imagen = cv2.imdecode(np.frombuffer(contenido, np.uint8), cv2.IMREAD_COLOR)
    if imagen is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "El archivo no es una imagen válida.")
    alto, ancho = imagen.shape[:2]
    if alto * ancho > MAX_PIXELES_FOTO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "La imagen debe ser menor a 20 megapíxeles.")
    if min(alto, ancho) < MIN_LADO_FOTO:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"La imagen debe medir al menos {MIN_LADO_FOTO} × {MIN_LADO_FOTO} px.")
    lado = min(alto, ancho)
    y, x = (alto - lado) // 2, (ancho - lado) // 2
    cuadrada = cv2.resize(imagen[y:y + lado, x:x + lado], (LADO_FOTO, LADO_FOTO), interpolation=cv2.INTER_AREA)
    correcto, salida = cv2.imencode(".jpg", cuadrada, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not correcto:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No se pudo procesar la imagen.")
    return salida.tobytes()


def _enlace_foto(usuario_id: int) -> str | None:
    ruta = ruta_foto(usuario_id)
    return crear_urls_firmadas([ruta], SEGUNDOS_ENLACE_FOTO).get(ruta)


@router.get("/foto", response_model=FotoPerfil, summary="Enlace de la foto de perfil",
            responses={401: {"model": Error}, 503: {"model": Error}})
async def obtener_foto(usuario: Usuario = Depends(get_usuario_actual)):
    return FotoPerfil(url=await run_in_threadpool(_enlace_foto, usuario.id))


@router.post("/foto", response_model=FotoPerfil, summary="Subir o reemplazar la foto de perfil",
             responses={400: {"model": Error}, 401: {"model": Error}, 413: {"model": Error}, 503: {"model": Error}})
async def subir_foto(foto: UploadFile = File(...), usuario: Usuario = Depends(get_usuario_actual)):
    """JPG, PNG o WEBP de hasta 5 MB. Se recorta al centro en cuadrado."""
    if PurePath(foto.filename or "").suffix.lower() not in EXTENSIONES_FOTO:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La foto debe ser JPG, PNG o WEBP.")
    contenido = await foto.read(MAX_BYTES_FOTO + 1)
    if len(contenido) > MAX_BYTES_FOTO:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "La foto debe pesar como máximo 5 MB.")
    jpeg = await run_in_threadpool(_preparar_foto, contenido)
    await run_in_threadpool(lambda: subir_objeto(ruta_foto(usuario.id), jpeg, "image/jpeg", reemplazar=True))
    return FotoPerfil(url=await run_in_threadpool(_enlace_foto, usuario.id))


@router.delete("/foto", status_code=status.HTTP_204_NO_CONTENT, summary="Quitar la foto de perfil",
               responses={401: {"model": Error}, 503: {"model": Error}})
async def quitar_foto(usuario: Usuario = Depends(get_usuario_actual)):
    await run_in_threadpool(eliminar_objetos, [ruta_foto(usuario.id)])
