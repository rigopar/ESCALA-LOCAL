"""Verificación del token de "Iniciar sesión con Google" (Google Identity Services).

El navegador recibe de Google un ID token (JWT firmado con RS256). Aquí se comprueba la firma
con las llaves públicas de Google, que el token lo emitió Google para esta aplicación
(audience = nuestro Client ID) y que no venció. No se guarda nada de Google: solo se leen
el correo y el nombre para encontrar o crear la cuenta de Escala.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import jwt
from jwt import PyJWKClient

URL_LLAVES = "https://www.googleapis.com/oauth2/v3/certs"
EMISORES = ("https://accounts.google.com", "accounts.google.com")

_cliente_llaves: PyJWKClient | None = None


class GoogleNoConfigurado(RuntimeError):
    """Falta GOOGLE_CLIENT_ID en las variables de entorno."""


class CredencialInvalida(ValueError):
    """El token no es de Google, no es para esta app o ya venció."""


@dataclass(frozen=True)
class CuentaGoogle:
    correo: str
    correo_verificado: bool
    nombre: str


def client_ids() -> list[str]:
    """Client IDs aceptados (separados por coma). Vacío si el inicio con Google está apagado."""
    return [c.strip() for c in os.getenv("GOOGLE_CLIENT_ID", "").split(",") if c.strip()]


def _llaves() -> PyJWKClient:
    global _cliente_llaves
    if _cliente_llaves is None:
        _cliente_llaves = PyJWKClient(URL_LLAVES, cache_keys=True, lifespan=3600)
    return _cliente_llaves


def verificar_credencial(credencial: str) -> CuentaGoogle:
    ids = client_ids()
    if not ids:
        raise GoogleNoConfigurado("El inicio de sesión con Google no está configurado.")
    try:
        llave = _llaves().get_signing_key_from_jwt(credencial).key
        datos = jwt.decode(
            credencial,
            llave,
            algorithms=["RS256"],
            audience=ids,
            options={"require": ["exp", "iss", "aud", "email"]},
            leeway=10,
        )
    except jwt.PyJWTError as error:
        raise CredencialInvalida("No se pudo verificar la cuenta de Google.") from error
    if datos.get("iss") not in EMISORES:
        raise CredencialInvalida("No se pudo verificar la cuenta de Google.")
    correo = str(datos["email"]).strip().lower()
    return CuentaGoogle(
        correo=correo,
        correo_verificado=datos.get("email_verified") in (True, "true"),
        nombre=str(datos.get("name") or correo.split("@")[0]).strip()[:100] or correo.split("@")[0],
    )
