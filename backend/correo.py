"""Envío de correos por SMTP (recuperación de contraseña, RF-03).

Configuración en .env (ver .env.example):
    SMTP_HOST, SMTP_PUERTO, SMTP_USUARIO, SMTP_CONTRASENA, SMTP_REMITENTE

Sin SMTP_HOST no se envía nada: el contenido del correo se escribe en la consola del
servidor para poder probar en local. En producción SMTP_HOST debe estar configurado.
"""
import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

log = logging.getLogger("escala.correo")


def smtp_configurado() -> bool:
    return bool(os.getenv("SMTP_HOST", "").strip())


def enviar_correo(destino: str, asunto: str, texto: str, html: str | None = None) -> None:
    """Envía un correo. Los errores se registran y no se propagan: quien lo llama
    responde igual exista o no la cuenta, y un fallo de SMTP no debe delatarlo."""
    if not smtp_configurado():
        log.warning(
            "SMTP no configurado: el correo NO se envió. Contenido para pruebas locales:\n"
            "Para: %s\nAsunto: %s\n\n%s", destino, asunto, texto,
        )
        return

    mensaje = EmailMessage()
    mensaje["From"] = os.getenv("SMTP_REMITENTE") or os.getenv("SMTP_USUARIO", "")
    mensaje["To"] = destino
    mensaje["Subject"] = asunto
    mensaje.set_content(texto)
    if html:
        mensaje.add_alternative(html, subtype="html")

    host = os.environ["SMTP_HOST"].strip()
    puerto = int(os.getenv("SMTP_PUERTO", "587"))
    usuario = os.getenv("SMTP_USUARIO", "")
    contrasena = os.getenv("SMTP_CONTRASENA", "")
    contexto = ssl.create_default_context()
    try:
        if puerto == 465:   # SSL directo
            with smtplib.SMTP_SSL(host, puerto, context=contexto, timeout=15) as servidor:
                if usuario:
                    servidor.login(usuario, contrasena)
                servidor.send_message(mensaje)
        else:               # 587: STARTTLS
            with smtplib.SMTP(host, puerto, timeout=15) as servidor:
                servidor.starttls(context=contexto)
                if usuario:
                    servidor.login(usuario, contrasena)
                servidor.send_message(mensaje)
    except (smtplib.SMTPException, OSError):
        log.exception("No se pudo enviar el correo a %s", destino)
