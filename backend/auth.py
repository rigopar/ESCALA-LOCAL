"""Endpoints de autenticación: inicio de sesión, usuario actual y recuperación de
contraseña (RF-02, RF-03). No hay registro público: las cuentas las crea el
administrador desde la pantalla Administración -> Usuarios."""
import hashlib
import html as html_lib
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from correo import enviar_correo
from database import get_db
from models import TokenRecuperacion, Usuario, VerificacionCelular
from schemas import (
    Error, TelegramConfig, LoginEntrada, Mensaje, RecuperarCelularEntrada,
    RecuperarEntrada, RestablecerCelularEntrada, RestablecerEntrada,
    RestablecerTelegramEntrada, TokenSalida, UsuarioPublico,
)
from seguridad import (
    HASH_FICTICIO, cifrar_contrasena, crear_token, get_usuario_actual,
    mensaje_cuenta_inactiva, minutos_expiracion, verificar_contrasena,
)
import verificaciones_celular as otp
import verificaciones_telegram as otp_telegram
import telegram_bot

MAX_INTENTOS = 5           # intentos fallidos consecutivos antes del bloqueo (RNF-12)
MINUTOS_BLOQUEO = 15
log = logging.getLogger("escala.auth")

router = APIRouter(prefix="/api/auth", tags=["Autenticación"])

CORREO_REPETIDO = "Ya existe una cuenta con ese correo."
CUENTA_PENDIENTE = "Tu cuenta está pendiente de aprobación. Un administrador la revisará y te avisaremos por correo."
CUENTA_RECHAZADA = "Tu solicitud de cuenta no fue aprobada. Si crees que es un error, escribe al equipo de soporte."
SOLICITUD_ENVIADA = "Recibimos tu solicitud. Un administrador la revisará y te avisaremos por correo cuando puedas entrar."
CREDENCIALES_INCORRECTAS = "Correo o contraseña incorrectos."


def _url_frontend() -> str:
    return os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/")


def _buscar_por_correo(db: Session, correo: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(func.lower(Usuario.correo) == correo))


def _exigir_aprobada(usuario: Usuario) -> None:
    if usuario.estado == "pendiente":
        raise HTTPException(status.HTTP_403_FORBIDDEN, CUENTA_PENDIENTE)
    if usuario.estado == "rechazada":
        raise HTTPException(status.HTTP_403_FORBIDDEN, CUENTA_RECHAZADA)


def _bloqueado(minutos: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Demasiados intentos fallidos. Inténtalo de nuevo en {minutos} {'minuto' if minutos == 1 else 'minutos'}.",
        headers={"Retry-After": str(minutos * 60)},
    )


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
        raise HTTPException(status.HTTP_403_FORBIDDEN, mensaje_cuenta_inactiva(usuario))

    _exigir_aprobada(usuario)

    if usuario.intentos_fallidos or usuario.bloqueado_hasta:
        usuario.intentos_fallidos = 0
        usuario.bloqueado_hasta = None
        db.commit()

    return TokenSalida(
        access_token=crear_token(usuario),
        expira_en=minutos_expiracion() * 60,
        usuario=UsuarioPublico.model_validate(usuario),
    )


RESPUESTA_CODIGO_TELEGRAM = (
    "Si la cuenta está activa y tiene Telegram verificado, recibirás un código."
)
CODIGO_TELEGRAM_INVALIDO = "El código no es válido, venció o fue usado."


def _solicitar_codigo_telegram(db: Session, correo: str, proposito: str) -> None:
    try:
        otp_telegram.validar_configuracion()
    except (otp_telegram.TelegramOTPConfigurationError, telegram_bot.TelegramConfigurationError) as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "La autenticación por Telegram no está configurada en el servidor.",
        ) from error

    usuario = _buscar_por_correo(db, correo)
    if (
        usuario is None
        or not usuario.activo
        or not usuario.telegram_chat_id
        or usuario.telegram_verificado_en is None
    ):
        return
    try:
        otp_telegram.iniciar(db, usuario, proposito)
    except HTTPException as error:
        if error.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
            raise
    except telegram_bot.TelegramAPIError:
        log.error("Telegram no pudo enviar un código de autenticación.")


@router.get(
    "/telegram/config",
    response_model=TelegramConfig,
    summary="¿Está configurado Telegram?",
)
def telegram_config():
    """Para que el frontend muestre u oculte las opciones de Telegram."""
    try:
        telegram_bot.validar_configuracion()
        # En modo polling (servidor local) no hay webhook, así que no hace falta su secreto
        if os.getenv("TELEGRAM_MODO", "").strip().lower() != "polling":
            telegram_bot.obtener_secreto_webhook()
    except telegram_bot.TelegramConfigurationError:
        return TelegramConfig(habilitado=False)
    return TelegramConfig(habilitado=True)


@router.get(
    "/yo",
    response_model=UsuarioPublico,
    summary="Usuario de la sesión actual",
    responses={401: {"model": Error, "description": "Sin token, token inválido o expirado"}},
)
def yo(usuario: Usuario = Depends(get_usuario_actual)):
    """Ruta protegida: requiere el token en el botón **Authorize**."""
    return usuario


# --- Recuperación de contraseña (RF-03) ---------------------------------------

SEGUNDOS_ENTRE_SOLICITUDES = 60   # evita llenar el buzón de alguien con solicitudes
RESPUESTA_RECUPERAR = (
    "Si existe una cuenta con ese correo, recibirás un enlace para restablecer tu contraseña."
)
ENLACE_INVALIDO = "El enlace no es válido o ya expiró. Solicita uno nuevo."
CODIGO_CELULAR_INVALIDO = "El código no es válido o expiró. Solicita uno nuevo."


def minutos_recuperacion() -> int:
    return int(os.getenv("RECUPERACION_MINUTOS", "30"))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _correo_recuperacion(usuario: Usuario, enlace: str, minutos: int) -> tuple[str, str, str]:
    asunto = "Restablece tu contraseña de Escala"
    texto = (
        f"Hola, {usuario.nombre}.\n\n"
        "Recibimos una solicitud para restablecer la contraseña de tu cuenta de Escala.\n"
        f"Abre este enlace para elegir una nueva (vence en {minutos} minutos y solo sirve una vez):\n\n"
        f"{enlace}\n\n"
        "Si no fuiste tú, ignora este correo: tu contraseña no cambiará."
    )
    html = (
        f"<p>Hola, {html_lib.escape(usuario.nombre)}.</p>"
        "<p>Recibimos una solicitud para restablecer la contraseña de tu cuenta de Escala.</p>"
        f'<p><a href="{html_lib.escape(enlace)}">Elegir una nueva contraseña</a></p>'
        f"<p>El enlace vence en {minutos} minutos y solo sirve una vez.</p>"
        "<p>Si no fuiste tú, ignora este correo: tu contraseña no cambiará.</p>"
    )
    return asunto, texto, html


@router.post(
    "/recuperar",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Mensaje,
    summary="Solicitar enlace para restablecer la contraseña",
    responses={422: {"model": Error, "description": "Correo inválido"}},
)
def recuperar(datos: RecuperarEntrada, tareas: BackgroundTasks, db: Session = Depends(get_db)):
    """Envía por correo un enlace de un solo uso. La respuesta es la misma exista o no la
    cuenta, para no revelar qué correos están registrados."""
    usuario = _buscar_por_correo(db, datos.correo)
    if usuario is None or not usuario.activo:
        return Mensaje(detail=RESPUESTA_RECUPERAR)

    ahora = datetime.now(timezone.utc)
    reciente = db.scalar(
        select(TokenRecuperacion.id).where(
            TokenRecuperacion.usuario_id == usuario.id,
            TokenRecuperacion.fecha_creacion > ahora - timedelta(seconds=SEGUNDOS_ENTRE_SOLICITUDES),
        )
    )
    if reciente is not None:
        return Mensaje(detail=RESPUESTA_RECUPERAR)

    # Un enlace nuevo invalida los anteriores
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    token = secrets.token_urlsafe(32)
    minutos = minutos_recuperacion()
    db.add(TokenRecuperacion(
        usuario_id=usuario.id,
        token_hash=_hash_token(token),
        expira_en=ahora + timedelta(minutes=minutos),
    ))
    db.commit()

    asunto, texto, html = _correo_recuperacion(usuario, f"{_url_frontend()}/?restablecer={token}", minutos)
    # Se envía después de responder: así la respuesta tarda lo mismo exista o no la cuenta
    tareas.add_task(enviar_correo, usuario.correo, asunto, texto, html)
    return Mensaje(detail=RESPUESTA_RECUPERAR)


@router.post(
    "/restablecer",
    response_model=Mensaje,
    summary="Elegir una nueva contraseña con el enlace del correo",
    responses={400: {"model": Error, "description": "Enlace inválido, usado o vencido"},
               422: {"model": Error, "description": "Contraseña inválida"}},
)
def restablecer(datos: RestablecerEntrada, db: Session = Depends(get_db)):
    """Cambia la contraseña, invalida el enlace, desbloquea la cuenta y cierra las sesiones abiertas."""
    ahora = datetime.now(timezone.utc)
    registro = db.scalar(
        select(TokenRecuperacion)
        .where(TokenRecuperacion.token_hash == _hash_token(datos.token))
        .with_for_update()   # dos envíos simultáneos del mismo enlace: solo uno gana
    )
    if registro is None or registro.usado_en is not None or registro.expira_en <= ahora:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, ENLACE_INVALIDO)

    usuario = db.get(Usuario, registro.usuario_id)
    if usuario is None or not usuario.activo:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, ENLACE_INVALIDO)

    usuario.contrasena_hash = cifrar_contrasena(datos.contrasena)
    usuario.contrasena_actualizada = ahora
    if usuario.correo_verificado_en is None:   # abrir el enlace del correo también prueba que es suyo
        usuario.correo_verificado_en = ahora
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    db.execute(
        update(VerificacionCelular)
        .where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.proposito == otp.PROPOSITO_RECUPERACION,
            VerificacionCelular.usado_en.is_(None),
        )
        .values(usado_en=ahora)
    )
    otp_telegram.invalidar_pendientes(db, usuario.id)
    db.commit()
    return Mensaje(detail="Tu contraseña se actualizó. Ya puedes iniciar sesión.")


@router.post(
    "/recuperar-telegram/codigo",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Mensaje,
    summary="Solicitar un código para recuperar contraseña por Telegram",
    responses={422: {"model": Error}, 503: {"model": Error}},
)
def solicitar_codigo_recuperacion_telegram(datos: RecuperarEntrada, db: Session = Depends(get_db)):
    _solicitar_codigo_telegram(db, datos.correo, otp_telegram.PROPOSITO_RECUPERAR)
    return Mensaje(detail=RESPUESTA_CODIGO_TELEGRAM)


@router.post(
    "/restablecer-telegram",
    response_model=Mensaje,
    summary="Cambiar contraseña con un código de Telegram",
    responses={400: {"model": Error}, 422: {"model": Error}, 503: {"model": Error}},
)
def restablecer_telegram(datos: RestablecerTelegramEntrada, db: Session = Depends(get_db)):
    usuario = _buscar_por_correo(db, datos.correo)
    if (
        usuario is None
        or not usuario.activo
        or not usuario.telegram_chat_id
        or usuario.telegram_verificado_en is None
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_TELEGRAM_INVALIDO)

    verificacion = otp_telegram.buscar_vigente(db, usuario.id, otp_telegram.PROPOSITO_RECUPERAR)
    if verificacion is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_TELEGRAM_INVALIDO)
    try:
        correcto = otp_telegram.comprobar(verificacion, datos.codigo)
    except RuntimeError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "La recuperación por Telegram no está configurada en el servidor.",
        ) from error
    if not correcto:
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_TELEGRAM_INVALIDO)

    ahora = datetime.now(timezone.utc)
    usuario.contrasena_hash = cifrar_contrasena(datos.contrasena)
    usuario.contrasena_actualizada = ahora
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    db.execute(
        update(VerificacionCelular)
        .where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.usado_en.is_(None),
        )
        .values(usado_en=ahora)
    )
    otp_telegram.invalidar_pendientes(db, usuario.id)
    db.commit()
    return Mensaje(detail="Tu contraseña se actualizó. Ya puedes iniciar sesión.")


RESPUESTA_RECUPERAR_CELULAR = (
    "Si existe una cuenta con ese celular verificado, recibirás un código de recuperación."
)


@router.post(
    "/recuperar-celular",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=Mensaje,
    summary="Enviar un código para recuperar la cuenta por celular",
    responses={422: {"model": Error}, 503: {"model": Error}},
)
def recuperar_celular(datos: RecuperarCelularEntrada, db: Session = Depends(get_db)):
    """Envía un OTP por Telegram a cuentas con celular verificado, sin revelar si existen."""
    try:
        otp.validar_configuracion(datos.canal)
    except (otp.CodigoConfigurationError, telegram_bot.TelegramConfigurationError) as error:
        raise otp.error_telegram(error) from error

    usuario = db.scalar(
        select(Usuario).where(
            Usuario.celular == datos.celular,
            Usuario.celular_verificado_en.is_not(None),
        )
    )
    if usuario is None or not usuario.activo or not usuario.telegram_chat_id:
        return Mensaje(detail=RESPUESTA_RECUPERAR_CELULAR)

    try:
        otp.iniciar(
            db, usuario, datos.celular, datos.canal, otp.PROPOSITO_RECUPERACION
        )
    except HTTPException as error:
        if error.status_code != status.HTTP_429_TOO_MANY_REQUESTS:
            raise
    except telegram_bot.TelegramAPIError:
        log.error("Telegram no pudo iniciar una recuperación de contraseña.")
    return Mensaje(detail=RESPUESTA_RECUPERAR_CELULAR)


@router.post(
    "/restablecer-celular",
    response_model=Mensaje,
    summary="Restablecer contraseña con un código enviado al celular",
    responses={400: {"model": Error}, 422: {"model": Error}, 502: {"model": Error}},
)
def restablecer_celular(datos: RestablecerCelularEntrada, db: Session = Depends(get_db)):
    verificacion = otp.buscar_vigente(
        db, datos.celular, otp.PROPOSITO_RECUPERACION
    )
    if verificacion is None or not otp.codigo_vigente(verificacion):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_CELULAR_INVALIDO)

    usuario = db.get(Usuario, verificacion.usuario_id)
    if (
        usuario is None
        or not usuario.activo
        or usuario.celular != datos.celular
        or not usuario.celular_verificado
    ):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_CELULAR_INVALIDO)

    try:
        codigo_correcto = otp.comprobar(verificacion, datos.codigo)
    except otp.CodigoConfigurationError as error:
        raise otp.error_telegram(error) from error
    if not codigo_correcto:
        db.commit()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, CODIGO_CELULAR_INVALIDO)

    ahora = datetime.now(timezone.utc)
    usuario.contrasena_hash = cifrar_contrasena(datos.contrasena)
    usuario.contrasena_actualizada = ahora
    usuario.intentos_fallidos = 0
    usuario.bloqueado_hasta = None
    verificacion.usado_en = ahora
    db.execute(
        update(VerificacionCelular)
        .where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.proposito == otp.PROPOSITO_RECUPERACION,
            VerificacionCelular.usado_en.is_(None),
        )
        .values(usado_en=ahora)
    )
    db.execute(
        update(TokenRecuperacion)
        .where(TokenRecuperacion.usuario_id == usuario.id, TokenRecuperacion.usado_en.is_(None))
        .values(usado_en=ahora)
    )
    db.commit()
    return Mensaje(detail="Tu contraseña se actualizó. Ya puedes iniciar sesión.")
