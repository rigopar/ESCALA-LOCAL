"""Modo polling de Telegram (servidor local): quita el webhook y procesa cada mensaje una vez."""
import threading

import telegram_bot
import telegram_polling
import telegram_webhook


def test_polling_quita_webhook_y_procesa_mensajes(monkeypatch):
    llamadas = {"webhook": 0, "desplazamientos": []}
    procesadas = []
    listo = threading.Event()

    def eliminar_webhook():
        llamadas["webhook"] += 1

    def obtener_actualizaciones(desplazamiento, espera_segundos=25):
        llamadas["desplazamientos"].append(desplazamiento)
        if desplazamiento is None:
            return [{"update_id": 10, "message": {"text": "/start"}}]
        telegram_polling._detener.set()
        listo.set()
        return []

    monkeypatch.setattr(telegram_bot, "eliminar_webhook", eliminar_webhook)
    monkeypatch.setattr(telegram_bot, "obtener_actualizaciones", obtener_actualizaciones)
    monkeypatch.setattr(telegram_polling, "obtener_engine", lambda: object())

    class SesionFalsa:
        def __init__(self, engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(telegram_polling, "Session", SesionFalsa)
    monkeypatch.setattr(telegram_webhook, "procesar_actualizacion", lambda act, db: procesadas.append(act))

    telegram_polling._detener.clear()
    telegram_polling._ciclo()

    assert listo.is_set()
    assert llamadas["webhook"] == 1
    assert llamadas["desplazamientos"] == [None, 11]
    assert procesadas == [{"update_id": 10, "message": {"text": "/start"}}]
