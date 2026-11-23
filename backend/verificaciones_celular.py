"""Generación, persistencia y límites de códigos OTP enviados por Telegram."""
import re
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from models import Usuario, VerificacionCelular
from otp_seguridad import (
    codigo_coincide,
    generar_codigo,
    hash_codigo,
    secreto_codigo,
)
import telegram_bot

SEGUNDOS_ENTRE_CODIGOS = 60
MINUTOS_VIGENCIA_CODIGO = 10
MAX_INTENTOS_CODIGO = 5
PROPOSITO_PERFIL = "perfil_celular"
PROPOSITO_RECUPERACION = "recuperar_contrasena"


class CodigoConfigurationError(RuntimeError):
    pass


def _secreto_codigo() -> bytes:
    try:
        return secreto_codigo()
    except RuntimeError as error:
        raise CodigoConfigurationError(str(error)) from error


def _hash_codigo(codigo: str) -> str:
    try:
        return hash_codigo(codigo)
    except RuntimeError as error:
        raise CodigoConfigurationError(str(error)) from error


def _codigo_coincide(hash_guardado: str, codigo: str) -> bool:
    try:
        return codigo_coincide(hash_guardado, codigo)
    except RuntimeError as error:
        raise CodigoConfigurationError(str(error)) from error


def validar_configuracion(canal: str) -> None:
    _secreto_codigo()
    if canal != "telegram":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El canal de verificación debe ser Telegram.")
    telegram_bot.validar_configuracion()


def iniciar(
    db: Session,
    usuario: Usuario,
    celular: str,
    canal: str,
    proposito: str,
) -> VerificacionCelular:
    validar_configuracion(canal)
    if not usuario.telegram_chat_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Vincula tu cuenta de Telegram desde Mi perfil antes de solicitar un código.",
        )
    ahora = datetime.now(timezone.utc)
    db.execute(
        delete(VerificacionCelular).where(
            VerificacionCelular.fecha_creacion < ahora - timedelta(days=1)
        )
    )
    reciente = db.scalar(
        select(VerificacionCelular.id).where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.celular == celular,
            VerificacionCelular.proposito == proposito,
            VerificacionCelular.fecha_creacion > ahora - timedelta(seconds=SEGUNDOS_ENTRE_CODIGOS),
        )
    )
    if reciente is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Espera un minuto antes de solicitar otro código.",
            headers={"Retry-After": str(SEGUNDOS_ENTRE_CODIGOS)},
        )

    codigo = generar_codigo()
    codigo_hash = _hash_codigo(codigo)
    telegram_bot.enviar_codigo(usuario.telegram_chat_id, codigo, usuario.nombre, proposito)
    db.execute(
        delete(VerificacionCelular).where(
            VerificacionCelular.usuario_id == usuario.id,
            VerificacionCelular.proposito == proposito,
            VerificacionCelular.usado_en.is_(None),
        )
    )
    verificacion = VerificacionCelular(
        usuario_id=usuario.id,
        codigo_hash=codigo_hash,
        celular=celular,
        canal=canal,
        proposito=proposito,
    )
    db.add(verificacion)
    db.commit()
    db.refresh(verificacion)
    return verificacion


def normalizar_numero(celular: str) -> str | None:
    normalizado = re.sub(r"[\s().-]", "", celular)
    if not re.fullmatch(r"\+[1-9]\d{7,14}", normalizado):
        return None
    return normalizado


def buscar_vigente(
    db: Session,
    celular: str,
    proposito: str,
    usuario_id: int | None = None,
) -> VerificacionCelular | None:
    ahora = datetime.now(timezone.utc)
    consulta = select(VerificacionCelular).where(
        VerificacionCelular.celular == celular,
        VerificacionCelular.proposito == proposito,
        VerificacionCelular.usado_en.is_(None),
        VerificacionCelular.fecha_creacion > ahora - timedelta(minutes=MINUTOS_VIGENCIA_CODIGO),
    )
    if usuario_id is not None:
        consulta = consulta.where(VerificacionCelular.usuario_id == usuario_id)
    return db.scalar(consulta.order_by(VerificacionCelular.fecha_creacion.desc()).with_for_update())


def codigo_vigente(verificacion: VerificacionCelular, ahora: datetime | None = None) -> bool:
    if (
        verificacion.usado_en is not None
        or verificacion.codigo_hash is None
        or verificacion.intentos >= MAX_INTENTOS_CODIGO
    ):
        return False
    ahora = ahora or datetime.now(timezone.utc)
    creada = verificacion.fecha_creacion
    if creada.tzinfo is None:
        creada = creada.replace(tzinfo=timezone.utc)
    return creada > ahora - timedelta(minutes=MINUTOS_VIGENCIA_CODIGO)


def comprobar(verificacion: VerificacionCelular, codigo: str) -> bool:
    if not codigo_vigente(verificacion):
        return False
    hash_guardado = verificacion.codigo_hash
    if hash_guardado is None:
        return False
    if _codigo_coincide(hash_guardado, codigo):
        return True
    verificacion.intentos += 1
    if verificacion.intentos >= MAX_INTENTOS_CODIGO:
        verificacion.usado_en = datetime.now(timezone.utc)
    return False


def error_telegram(
    error: CodigoConfigurationError
    | telegram_bot.TelegramConfigurationError
    | telegram_bot.TelegramAPIError,
) -> HTTPException:
    if isinstance(error, (CodigoConfigurationError, telegram_bot.TelegramConfigurationError)):
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "El envío de códigos por Telegram no está configurado en el servidor.",
        )
    return HTTPException(
        status.HTTP_502_BAD_GATEWAY,
        "Telegram no pudo enviar el código. Inténtalo de nuevo.",
    )
