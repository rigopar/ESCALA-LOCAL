"""OTP de Telegram para verificar la cuenta, iniciar sesión y recuperar contraseña."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from models import Usuario, VerificacionTelegram
from otp_seguridad import codigo_coincide, generar_codigo, hash_codigo, secreto_codigo
import telegram_bot

SEGUNDOS_ENTRE_CODIGOS = 60
MINUTOS_VIGENCIA_CODIGO = 10
MAX_INTENTOS_CODIGO = 5
PROPOSITO_VERIFICAR = "verificar_telegram"
PROPOSITO_LOGIN = "login_telegram"
PROPOSITO_RECUPERAR = "recuperar_contrasena_telegram"


class TelegramOTPConfigurationError(RuntimeError):
    pass


def validar_configuracion() -> None:
    try:
        secreto_codigo()
    except RuntimeError as error:
        raise TelegramOTPConfigurationError(str(error)) from error
    telegram_bot.validar_configuracion()


def iniciar(db: Session, usuario: Usuario, proposito: str) -> VerificacionTelegram:
    validar_configuracion()
    if not usuario.telegram_chat_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Vincula primero tu cuenta de Telegram desde Mi perfil.",
        )
    if proposito != PROPOSITO_VERIFICAR and usuario.telegram_verificado_en is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Verifica primero tu cuenta de Telegram desde Mi perfil.",
        )

    ahora = datetime.now(timezone.utc)
    db.execute(
        delete(VerificacionTelegram).where(
            VerificacionTelegram.fecha_creacion < ahora - timedelta(days=1)
        )
    )
    reciente = db.scalar(
        select(VerificacionTelegram.id).where(
            VerificacionTelegram.usuario_id == usuario.id,
            VerificacionTelegram.proposito == proposito,
            VerificacionTelegram.fecha_creacion > ahora - timedelta(seconds=SEGUNDOS_ENTRE_CODIGOS),
        )
    )
    if reciente is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Espera un minuto antes de solicitar otro código.",
            headers={"Retry-After": str(SEGUNDOS_ENTRE_CODIGOS)},
        )

    codigo = generar_codigo()
    try:
        codigo_hash = hash_codigo(codigo)
    except RuntimeError as error:
        raise TelegramOTPConfigurationError(str(error)) from error
    verificacion = VerificacionTelegram(
        usuario_id=usuario.id,
        codigo_hash=codigo_hash,
        proposito=proposito,
    )
    db.execute(
        update(VerificacionTelegram)
        .where(
            VerificacionTelegram.usuario_id == usuario.id,
            VerificacionTelegram.proposito == proposito,
            VerificacionTelegram.usado_en.is_(None),
        )
        .values(usado_en=ahora)
    )
    db.add(verificacion)
    db.commit()
    db.refresh(verificacion)
    try:
        telegram_bot.enviar_codigo(usuario.telegram_chat_id, codigo, usuario.nombre, proposito)
    except telegram_bot.TelegramAPIError:
        verificacion.usado_en = ahora
        db.commit()
        raise
    return verificacion


def buscar_vigente(
    db: Session,
    usuario_id: int,
    proposito: str,
) -> VerificacionTelegram | None:
    ahora = datetime.now(timezone.utc)
    return db.scalar(
        select(VerificacionTelegram)
        .where(
            VerificacionTelegram.usuario_id == usuario_id,
            VerificacionTelegram.proposito == proposito,
            VerificacionTelegram.usado_en.is_(None),
            VerificacionTelegram.fecha_creacion > ahora - timedelta(minutes=MINUTOS_VIGENCIA_CODIGO),
        )
        .order_by(VerificacionTelegram.fecha_creacion.desc())
        .with_for_update()
    )


def comprobar(verificacion: VerificacionTelegram, codigo: str) -> bool:
    ahora = datetime.now(timezone.utc)
    creada = verificacion.fecha_creacion
    if creada.tzinfo is None:
        creada = creada.replace(tzinfo=timezone.utc)
    if (
        verificacion.usado_en is not None
        or verificacion.intentos >= MAX_INTENTOS_CODIGO
        or creada <= ahora - timedelta(minutes=MINUTOS_VIGENCIA_CODIGO)
    ):
        return False
    try:
        correcto = codigo_coincide(verificacion.codigo_hash, codigo)
    except RuntimeError as error:
        raise TelegramOTPConfigurationError(str(error)) from error
    if correcto:
        verificacion.usado_en = ahora
        return True
    verificacion.intentos += 1
    if verificacion.intentos >= MAX_INTENTOS_CODIGO:
        verificacion.usado_en = ahora
    return False


def invalidar_pendientes(db: Session, usuario_id: int) -> None:
    db.execute(
        update(VerificacionTelegram)
        .where(
            VerificacionTelegram.usuario_id == usuario_id,
            VerificacionTelegram.usado_en.is_(None),
        )
        .values(usado_en=datetime.now(timezone.utc))
    )
