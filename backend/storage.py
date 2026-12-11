"""Almacenamiento privado de imágenes en el disco del servidor local.

Sustituye a Supabase Storage. Las funciones conservan los mismos nombres y firmas
que tenían con Supabase, así que el resto del backend no cambia:

- Los archivos se guardan en ESCALA_ALMACENAMIENTO_DIR (por defecto la carpeta
  ``datos_locales/archivos`` en la raíz del proyecto).
- Los "enlaces firmados" apuntan a ``/api/archivos/<ruta>`` con una fecha de
  vencimiento y una firma HMAC (derivada de JWT_SECRETO). Sin firma válida o ya
  vencida, la API responde 404, igual que un bucket privado.
- ESCALA_URL_PUBLICA es opcional: si el frontend se sirve desde otro origen
  (por ejemplo ``npm run dev`` en el puerto 5173), pon ahí la URL de la API
  (``http://localhost:8000``) para que los enlaces sean absolutos.
"""
import hashlib
import hmac
import logging
import mimetypes
import os
import time
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

log = logging.getLogger("escala.storage")

RAIZ_PROYECTO = Path(__file__).resolve().parent.parent
router = APIRouter(prefix="/api/archivos", tags=["Archivos"])


def _carpeta() -> Path:
    configurada = os.getenv("ESCALA_ALMACENAMIENTO_DIR", "").strip()
    carpeta = Path(configurada) if configurada else RAIZ_PROYECTO / "datos_locales" / "archivos"
    return carpeta.resolve()


def _secreto() -> bytes:
    secreto = os.getenv("JWT_SECRETO", "").strip()
    if not secreto:
        raise HTTPException(503, "Falta JWT_SECRETO para firmar los enlaces de los archivos.")
    return hashlib.sha256(b"escala-archivos:" + secreto.encode("utf-8")).digest()


def _ruta_segura(ruta: str) -> Path:
    """Convierte la ruta lógica (``12/abc/vista-1/original.jpg``) en un archivo dentro de la carpeta."""
    carpeta = _carpeta()
    limpia = (ruta or "").replace("\\", "/").strip("/")
    if not limpia or any(parte in ("", ".", "..") for parte in limpia.split("/")):
        raise HTTPException(400, "Ruta de archivo inválida.")
    destino = (carpeta / limpia).resolve()
    if carpeta != destino and carpeta not in destino.parents:
        raise HTTPException(400, "Ruta de archivo inválida.")
    return destino


def _firma(ruta: str, expira: int) -> str:
    mensaje = f"{ruta}\n{expira}".encode("utf-8")
    return hmac.new(_secreto(), mensaje, hashlib.sha256).hexdigest()


def verificar_configuracion() -> None:
    carpeta = _carpeta()
    try:
        carpeta.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        log.error("No se pudo crear la carpeta de archivos (%s).", type(error).__name__)
        raise HTTPException(503, "No se pudo preparar la carpeta local de archivos.") from error
    _secreto()


def subir_objeto(ruta: str, contenido: bytes, tipo_contenido: str, *, reemplazar: bool = False) -> None:
    """Guarda un archivo. Con reemplazar=False falla si ya existe (como Supabase sin upsert)."""
    destino = _ruta_segura(ruta)
    if destino.exists() and not reemplazar:
        raise HTTPException(502, "Ya existe un archivo en esa ruta.")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporal = destino.with_name(destino.name + ".tmp")
        temporal.write_bytes(contenido)
        os.replace(temporal, destino)
    except OSError as error:
        log.error("No se pudo escribir un archivo local (%s).", type(error).__name__)
        raise HTTPException(503, "No se pudo guardar el archivo en el servidor.") from error


def _enlace(ruta: str, segundos: int) -> str:
    limpia = ruta.replace("\\", "/").strip("/")
    expira = int(time.time()) + int(segundos)
    base = os.getenv("ESCALA_URL_PUBLICA", "").strip().rstrip("/")
    return f"{base}/api/archivos/{quote(limpia, safe='/')}?expira={expira}&firma={_firma(limpia, expira)}"


def crear_url_firmada(ruta: str, segundos: int = 600) -> str:
    _ruta_segura(ruta)
    return _enlace(ruta, segundos)


def crear_urls_firmadas(rutas: list[str], segundos: int = 600) -> dict[str, str | None]:
    """Enlaces temporales para varias rutas. Si un archivo no existe, su valor es None."""
    enlaces: dict[str, str | None] = {}
    for ruta in rutas:
        try:
            enlaces[ruta] = _enlace(ruta, segundos) if _ruta_segura(ruta).is_file() else None
        except HTTPException as error:
            if error.status_code == 400:
                enlaces[ruta] = None
            else:
                raise
    return enlaces


def obtener_objeto_opcional(ruta: str) -> bytes | None:
    destino = _ruta_segura(ruta)
    try:
        return destino.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        log.error("No se pudo leer un archivo local (%s).", type(error).__name__)
        raise HTTPException(503, "No se pudo leer el archivo del servidor.") from error


def eliminar_objetos(rutas: list[str]) -> None:
    carpeta = _carpeta()
    for ruta in rutas:
        destino = _ruta_segura(ruta)
        try:
            destino.unlink(missing_ok=True)
        except OSError as error:
            log.error("No se pudo borrar un archivo local (%s).", type(error).__name__)
            raise HTTPException(503, "No se pudo borrar el archivo del servidor.") from error
        # Quita las carpetas que quedaron vacías (operación, vista, usuario)
        padre = destino.parent
        while padre != carpeta and carpeta in padre.parents:
            try:
                padre.rmdir()
            except OSError:
                break
            padre = padre.parent


@router.get("/{ruta:path}", include_in_schema=False)
def descargar(ruta: str, expira: int = 0, firma: str = ""):
    """Entrega un archivo si el enlace está firmado y vigente; si no, 404 (no revela si existe)."""
    limpia = ruta.replace("\\", "/").strip("/")
    no_encontrado = HTTPException(404, "El archivo no existe o el enlace venció.")
    if expira < int(time.time()) or not firma:
        raise no_encontrado
    if not hmac.compare_digest(firma, _firma(limpia, expira)):
        raise no_encontrado
    try:
        destino = _ruta_segura(limpia)
    except HTTPException:
        raise no_encontrado from None
    if not destino.is_file():
        raise no_encontrado
    tipo = mimetypes.guess_type(destino.name)[0] or "application/octet-stream"
    return FileResponse(
        destino,
        media_type=tipo,
        headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"},
    )
