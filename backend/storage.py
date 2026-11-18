"""Acceso privado a Supabase Storage desde el backend."""
import json
import logging
import os
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from fastapi import HTTPException

log = logging.getLogger("escala.storage")


def _configuracion() -> tuple[str, str, str]:
    base_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    clave = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "escala-analisis").strip()
    partes = urlsplit(base_url)
    if partes.scheme != "https" or not partes.netloc:
        raise HTTPException(503, "Configura SUPABASE_URL con la URL HTTPS del proyecto.")
    if not clave:
        raise HTTPException(
            503,
            "Falta SUPABASE_SERVICE_ROLE_KEY para acceder al bucket privado desde el backend.",
        )
    if not bucket:
        raise HTTPException(503, "SUPABASE_STORAGE_BUCKET no puede estar vacío.")
    return base_url, clave, bucket


def verificar_configuracion() -> None:
    _configuracion()


def _solicitar(
    metodo: str,
    url: str,
    clave: str,
    *,
    contenido: bytes | None = None,
    tipo_contenido: str = "application/json",
    extra: dict[str, str] | None = None,
) -> bytes:
    encabezados = {
        "apikey": clave,
        "Authorization": f"Bearer {clave}",
        "Content-Type": tipo_contenido,
        **(extra or {}),
    }
    solicitud = Request(url, data=contenido, headers=encabezados, method=metodo)
    try:
        with urlopen(solicitud, timeout=30) as respuesta:
            return respuesta.read()
    except HTTPError as error:
        log.warning("Supabase Storage respondió HTTP %s.", error.code)
        raise HTTPException(502, "Supabase Storage rechazó la operación solicitada.") from error
    except URLError as error:
        log.error("No se pudo conectar con Supabase Storage (%s).", type(error).__name__)
        raise HTTPException(503, "No se pudo conectar con Supabase Storage.") from error


def subir_objeto(ruta: str, contenido: bytes, tipo_contenido: str, *, reemplazar: bool = False) -> None:
    """Sube un objeto. Con reemplazar=True sobrescribe el que ya exista en esa ruta."""
    base_url, clave, bucket = _configuracion()
    destino = (
        f"{base_url}/storage/v1/object/{quote(bucket, safe='')}/"
        f"{quote(ruta, safe='/')}"
    )
    _solicitar(
        "POST",
        destino,
        clave,
        contenido=contenido,
        tipo_contenido=tipo_contenido,
        extra={"x-upsert": "true"} if reemplazar else None,
    )


def crear_url_firmada(ruta: str, segundos: int = 600) -> str:
    base_url, clave, bucket = _configuracion()
    destino = (
        f"{base_url}/storage/v1/object/sign/{quote(bucket, safe='')}/"
        f"{quote(ruta, safe='/')}"
    )
    respuesta = _solicitar(
        "POST",
        destino,
        clave,
        contenido=json.dumps({"expiresIn": segundos}).encode("utf-8"),
    )
    try:
        firmado = json.loads(respuesta)["signedURL"]
    except (json.JSONDecodeError, KeyError, TypeError) as error:
        raise HTTPException(502, "Supabase Storage devolvió un enlace de descarga inválido.") from error
    if not isinstance(firmado, str) or not firmado:
        raise HTTPException(502, "Supabase Storage devolvió un enlace de descarga inválido.")
    if firmado.startswith("https://"):
        return firmado
    prefijo = "/storage/v1"
    return f"{base_url}{firmado if firmado.startswith(prefijo) else prefijo + '/' + firmado.lstrip('/')}"


def crear_urls_firmadas(rutas: list[str], segundos: int = 600) -> dict[str, str | None]:
    """Enlaces temporales para varias rutas con una sola petición a Supabase.

    Si una ruta no existe o falla, su valor es None; no se cae toda la lista.
    """
    if not rutas:
        return {}
    base_url, clave, bucket = _configuracion()
    destino = f"{base_url}/storage/v1/object/sign/{quote(bucket, safe='')}"
    respuesta = _solicitar(
        "POST",
        destino,
        clave,
        contenido=json.dumps({"expiresIn": segundos, "paths": rutas}).encode("utf-8"),
    )
    try:
        elementos = json.loads(respuesta)
        if not isinstance(elementos, list):
            raise TypeError
    except (json.JSONDecodeError, TypeError) as error:
        raise HTTPException(502, "Supabase Storage devolvió enlaces de descarga inválidos.") from error
    prefijo = "/storage/v1"
    enlaces: dict[str, str | None] = {ruta: None for ruta in rutas}
    for elemento in elementos:
        if not isinstance(elemento, dict) or elemento.get("error"):
            continue
        ruta, firmado = elemento.get("path"), elemento.get("signedURL")
        if ruta not in enlaces or not isinstance(firmado, str) or not firmado:
            continue
        if firmado.startswith("https://"):
            enlaces[ruta] = firmado
        else:
            enlaces[ruta] = f"{base_url}{firmado if firmado.startswith(prefijo) else prefijo + '/' + firmado.lstrip('/')}"
    return enlaces


def obtener_objeto_opcional(ruta: str) -> bytes | None:
    base_url, clave, bucket = _configuracion()
    destino = (
        f"{base_url}/storage/v1/object/authenticated/{quote(bucket, safe='')}/"
        f"{quote(ruta, safe='/')}"
    )
    solicitud = Request(
        destino,
        headers={"apikey": clave, "Authorization": f"Bearer {clave}"},
        method="GET",
    )
    try:
        with urlopen(solicitud, timeout=30) as respuesta:
            return respuesta.read()
    except HTTPError as error:
        if error.code == 404:
            return None
        log.warning("Supabase Storage respondió HTTP %s al descargar un objeto.", error.code)
        raise HTTPException(502, "Supabase Storage rechazó la descarga solicitada.") from error
    except URLError as error:
        log.error("No se pudo conectar con Supabase Storage (%s).", type(error).__name__)
        raise HTTPException(503, "No se pudo conectar con Supabase Storage.") from error


def eliminar_objetos(rutas: list[str]) -> None:
    if not rutas:
        return
    base_url, clave, bucket = _configuracion()
    destino = f"{base_url}/storage/v1/object/{quote(bucket, safe='')}"
    _solicitar(
        "DELETE",
        destino,
        clave,
        contenido=json.dumps({"prefixes": rutas}).encode("utf-8"),
    )
