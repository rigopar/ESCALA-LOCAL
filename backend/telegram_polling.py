"""Recepción de mensajes de Telegram por "polling" para el servidor local.

Un webhook exige que Telegram pueda llegar al backend por una URL HTTPS pública,
algo que ``localhost`` no tiene. En modo polling es el backend quien pregunta a
Telegram (por internet) si hay mensajes nuevos, así que el bot funciona sin
túneles ni dominios.

Se activa con TELEGRAM_MODO=polling en backend/.env. Al arrancar quita el webhook
que hubiera registrado (Telegram no permite usar los dos a la vez).
"""
import logging
import threading
import time

from fastapi import HTTPException

import telegram_bot
from database import obtener_engine
from sqlalchemy.orm import Session

log = logging.getLogger("escala.telegram")

_detener = threading.Event()
_hilo: threading.Thread | None = None


def _ciclo() -> None:
    from telegram_webhook import procesar_actualizacion

    desplazamiento: int | None = None
    webhook_quitado = False
    pausa = 2.0
    while not _detener.is_set():
        try:
            if not webhook_quitado:
                telegram_bot.eliminar_webhook()
                webhook_quitado = True
                log.info("Telegram en modo polling: escuchando mensajes del bot.")
            actualizaciones = telegram_bot.obtener_actualizaciones(desplazamiento)
            pausa = 2.0
        except telegram_bot.TelegramConfigurationError as error:
            log.warning("Telegram polling desactivado: %s", error)
            return
        except telegram_bot.TelegramAPIError:
            # Sin internet o Telegram no responde: se reintenta con espera creciente
            log.warning("No se pudo consultar Telegram; reintento en %.0f s.", pausa)
            _detener.wait(pausa)
            pausa = min(pausa * 2, 60.0)
            continue

        for actualizacion in actualizaciones:
            identificador = actualizacion.get("update_id")
            if isinstance(identificador, int):
                desplazamiento = identificador + 1
            engine = obtener_engine()
            if engine is None:
                log.warning("Mensaje de Telegram ignorado: la base de datos no está configurada.")
                continue
            try:
                with Session(engine) as db:
                    procesar_actualizacion(actualizacion, db)
            except HTTPException as error:
                log.warning("Mensaje de Telegram no procesado (%s).", error.status_code)
            except Exception:
                log.exception("Error al procesar un mensaje de Telegram")


def iniciar() -> None:
    global _hilo
    if _hilo is not None and _hilo.is_alive():
        return
    _detener.clear()
    _hilo = threading.Thread(target=_ciclo, name="telegram-polling", daemon=True)
    _hilo.start()


def detener() -> None:
    _detener.set()


if __name__ == "__main__":
    # Permite probarlo solo:  python telegram_polling.py
    from dotenv import load_dotenv

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    iniciar()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        detener()
