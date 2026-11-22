"""Utilidades compartidas para códigos OTP de un solo uso."""
import hashlib
import hmac
import os
import secrets


def generar_codigo() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def secreto_codigo() -> bytes:
    secreto = os.getenv("JWT_SECRETO", "").strip()
    if len(secreto) < 32 or secreto.startswith("cambie-esto"):
        raise RuntimeError("Configure un JWT_SECRETO aleatorio de al menos 32 caracteres.")
    return secreto.encode("utf-8")


def hash_codigo(codigo: str) -> str:
    sal = secrets.token_bytes(16)
    digest = hmac.new(secreto_codigo(), sal + codigo.encode("ascii"), hashlib.sha256).hexdigest()
    return sal.hex() + digest


def codigo_coincide(hash_guardado: str, codigo: str) -> bool:
    if len(hash_guardado) != 96:
        return False
    try:
        sal = bytes.fromhex(hash_guardado[:32])
    except ValueError:
        return False
    digest = hmac.new(secreto_codigo(), sal + codigo.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(hash_guardado[32:], digest)
