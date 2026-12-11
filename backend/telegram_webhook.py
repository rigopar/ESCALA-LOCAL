"""Webhook de Telegram para vincular chats con cuentas autenticadas de Escala."""
import hashlib
import hmac
import logging
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario, VerificacionTelegram
import telegram_bot

log = logging.getLogger("escala.telegram")
router = APIRouter(prefix="/api/telegram", tags=["Telegram"])


def _responder(chat_id: str, texto: str) -> None:
    try:
        telegram_bot.enviar_mensaje(chat_id, texto)
    except telegram_bot.TelegramAPIError as error:
        log.warning("Telegram no pudo responder a un mensaje del webhook.")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Telegram no pudo procesar el mensaje.",
        ) from error


@router.post("/webhook", include_in_schema=False)
def webhook(
    actualizacion: dict,
    secreto: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
    db: Session = Depends(get_db),
):
    try:
        esperado = telegram_bot.obtener_secreto_webhook()
        telegram_bot.validar_configuracion()
    except telegram_bot.TelegramConfigurationError as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
    if not secreto or not hmac.compare_digest(secreto, esperado):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Webhook no autorizado.")
    return procesar_actualizacion(actualizacion, db)


def procesar_actualizacion(actualizacion: dict, db: Session) -> dict:
    """Atiende un mensaje de Telegram. Lo usan el webhook y el modo polling (servidor local)."""
    mensaje = actualizacion.get("message")
    if not isinstance(mensaje, dict):
        return {"ok": True}
    chat = mensaje.get("chat")
    remitente = mensaje.get("from")
    if (
        not isinstance(chat, dict)
        or not isinstance(remitente, dict)
        or chat.get("type") != "private"
        or str(chat.get("id")) != str(remitente.get("id"))
    ):
        return {"ok": True}

    chat_id = str(chat["id"])
    texto = mensaje.get("text")
    if not isinstance(texto, str):
        return {"ok": True}
    partes = texto.strip().split(maxsplit=1)
    comando = partes[0].split("@", maxsplit=1)[0] if partes else ""
    if comando != "/start":
        _responder(chat_id, "Para vincular Telegram, inicia el proceso desde Mi perfil en Escala.")
        return {"ok": True}
    token = partes[1].strip() if len(partes) == 2 else ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token):
        _responder(chat_id, "Abre el enlace de vinculación desde Mi perfil en Escala.")
        return {"ok": True}

    hash_token = hashlib.sha256(token.encode("ascii")).hexdigest()
    usuario = db.scalar(
        select(Usuario)
        .where(
            Usuario.telegram_link_hash == hash_token,
            Usuario.telegram_link_expires_at.is_not(None),
        )
        .with_for_update()
    )
    expira = usuario.telegram_link_expires_at if usuario is not None else None
    if expira is not None and expira.tzinfo is None:
        expira = expira.replace(tzinfo=timezone.utc)
    if usuario is None or expira is None or expira <= datetime.now(timezone.utc):
        _responder(chat_id, "El enlace de vinculación expiró o no es válido. Solicita uno nuevo en Escala.")
        return {"ok": True}

    ocupado = db.scalar(
        select(Usuario.id).where(
            Usuario.telegram_chat_id == chat_id,
            Usuario.id != usuario.id,
        )
    )
    if ocupado is not None:
        _responder(chat_id, "Esta cuenta de Telegram ya está vinculada a otra cuenta de Escala.")
        return {"ok": True}

    if usuario.telegram_chat_id != chat_id:
        usuario.telegram_verificado_en = None
        db.execute(
            update(VerificacionTelegram)
            .where(
                VerificacionTelegram.usuario_id == usuario.id,
                VerificacionTelegram.usado_en.is_(None),
            )
            .values(usado_en=datetime.now(timezone.utc))
        )
    usuario.telegram_chat_id = chat_id
    usuario.telegram_link_hash = None
    usuario.telegram_link_expires_at = None
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        _responder(chat_id, "Esta cuenta de Telegram ya está vinculada a otra cuenta de Escala.")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No se pudo completar la vinculación de Telegram.",
        ) from error

    _responder(chat_id, f"Hola, {usuario.nombre}. Tu Telegram quedó vinculado a Escala.")
    return {"ok": True}
