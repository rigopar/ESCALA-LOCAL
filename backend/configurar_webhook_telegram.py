"""Registra el webhook HTTPS público de Telegram usando la configuración del backend."""
from dotenv import load_dotenv

from telegram_bot import TelegramAPIError, TelegramConfigurationError, configurar_webhook

load_dotenv()


if __name__ == "__main__":
    try:
        configurar_webhook()
    except (TelegramAPIError, TelegramConfigurationError) as error:
        raise SystemExit(str(error)) from error
    print("Webhook de Telegram configurado.")
