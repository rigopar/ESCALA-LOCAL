"""Cliente mínimo para Telegram Bot API."""
import json
import os
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class TelegramConfigurationError(RuntimeError):
    pass


class TelegramAPIError(RuntimeError):
    pass


def _token() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise TelegramConfigurationError("Configure TELEGRAM_BOT_TOKEN en el backend.")
    return token


def validar_configuracion() -> None:
    _token()


def obtener_secreto_webhook() -> str:
    secreto = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{32,256}", secreto):
        raise TelegramConfigurationError(
            "Configure TELEGRAM_WEBHOOK_SECRET con al menos 32 caracteres aleatorios."
        )
    return secreto


def _api(metodo: str, datos: dict, tiempo_espera: float = 8) -> dict:
    solicitud = Request(
        f"https://api.telegram.org/bot{_token()}/{metodo}",
        data=json.dumps(datos).encode("utf-8"),
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    try:
        with urlopen(solicitud, timeout=tiempo_espera) as respuesta:
            contenido = respuesta.read()
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise TelegramAPIError("Telegram no pudo completar la solicitud.") from error

    try:
        resultado = json.loads(contenido)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise TelegramAPIError("Telegram devolvió una respuesta inválida.") from error
    if not isinstance(resultado, dict) or resultado.get("ok") is not True:
        raise TelegramAPIError("Telegram rechazó la solicitud.")
    return resultado


def obtener_nombre_bot() -> str:
    resultado = _api("getMe", {}).get("result")
    nombre = resultado.get("username") if isinstance(resultado, dict) else None
    if not isinstance(nombre, str) or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", nombre):
        raise TelegramAPIError("Telegram no devolvió un nombre de bot válido.")
    return nombre


def enviar_mensaje(chat_id: str, texto: str) -> None:
    _api("sendMessage", {"chat_id": chat_id, "text": texto})


def enviar_codigo(chat_id: str, codigo: str, nombre: str, proposito: str) -> None:
    nombre_seguro = " ".join(nombre.split())[:100] or "usuario"
    if proposito in {"recuperar_contrasena", "recuperar_contrasena_telegram"}:
        texto = (
            f"Hola, {nombre_seguro}. Recibimos una solicitud para restablecer tu "
            f"contraseña de Escala. Tu código es {codigo}. Vence en 10 minutos. "
            "Si no solicitaste el cambio, ignora este mensaje."
        )
    elif proposito == "login_telegram":
        texto = (
            f"Hola, {nombre_seguro}. Tu código para iniciar sesión en Escala es "
            f"{codigo}. Vence en 10 minutos. Si no solicitaste este código, ignora "
            "este mensaje."
        )
    elif proposito == "verificar_telegram":
        texto = (
            f"Hola, {nombre_seguro}. Tu código para verificar tu cuenta de Telegram "
            f"en Escala es {codigo}. Vence en 10 minutos."
        )
    else:
        texto = (
            f"Hola, {nombre_seguro}. Tu código de Escala es {codigo}. Vence en "
            "10 minutos. Este código autoriza la acción de tu cuenta de Telegram; "
            "no verifica la titularidad de un número celular."
        )
    enviar_mensaje(chat_id, texto)


def configurar_webhook() -> None:
    url = os.getenv("TELEGRAM_WEBHOOK_URL", "").strip()
    if not url.startswith("https://"):
        raise TelegramConfigurationError(
            "Configure TELEGRAM_WEBHOOK_URL con la URL HTTPS pública del backend."
        )
    secreto = obtener_secreto_webhook()
    _api(
        "setWebhook",
        {
            "url": url,
            "secret_token": secreto,
            "allowed_updates": ["message"],
        },
    )


def eliminar_webhook() -> None:
    """Quita el webhook para poder recibir mensajes con getUpdates (modo polling)."""
    _api("deleteWebhook", {"drop_pending_updates": False})


def obtener_actualizaciones(desplazamiento: int | None, espera_segundos: int = 25) -> list[dict]:
    """Long polling: espera hasta espera_segundos a que lleguen mensajes nuevos."""
    datos: dict = {"timeout": espera_segundos, "allowed_updates": ["message"]}
    if desplazamiento is not None:
        datos["offset"] = desplazamiento
    resultado = _api("getUpdates", datos, tiempo_espera=espera_segundos + 10).get("result")
    return [r for r in resultado if isinstance(r, dict)] if isinstance(resultado, list) else []
