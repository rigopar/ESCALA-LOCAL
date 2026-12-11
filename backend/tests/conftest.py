"""Utilidades compartidas: cliente de la API e imágenes sintéticas de prueba."""
import os

# Las imágenes sintéticas están pensadas para el analizador OpenCV; el .env del servidor usa "auto" (YOLO).
os.environ["ESCALA_ANALYZER"] = "opencv"

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture(scope="session")
def client():
    return TestClient(main.app)


def _fondo(alto: int, ancho: int, semilla: int) -> np.ndarray:
    """Fondo gris claro con ruido ligero (no se confunde con el fruto)."""
    rng = np.random.default_rng(semilla)
    base = np.full((alto, ancho, 3), 200, np.uint8)
    ruido = rng.integers(-12, 13, (alto, ancho, 1), dtype=np.int16)
    return np.clip(base.astype(np.int16) + ruido, 0, 255).astype(np.uint8)


COLOR_JITOMATE = (40, 40, 200)  # BGR: rojo saturado
COLOR_AGUACATE = (60, 110, 70)  # BGR: verde oscuro


def foto_fruto(
    *, ancho: int = 640, alto: int = 800, manchas: int = 0, semilla: int = 1,
    color: tuple[int, int, int] = COLOR_JITOMATE,
) -> np.ndarray:
    """Elipse de color sobre fondo claro (roja por defecto); cada mancha es una zona oscura y parda."""
    img = _fondo(alto, ancho, semilla)
    centro = (ancho // 2, alto // 2)
    ejes = (ancho // 3, alto // 3)
    rng = np.random.default_rng(semilla + 100)
    textura = rng.integers(-8, 9, (alto, ancho, 1), dtype=np.int16)
    fruto = np.zeros_like(img)
    fruto[:] = color
    fruto = np.clip(fruto.astype(np.int16) + textura, 0, 255).astype(np.uint8)
    mascara = np.zeros((alto, ancho), np.uint8)
    cv2.ellipse(mascara, centro, ejes, 0, 0, 360, 255, -1)
    img[mascara > 0] = fruto[mascara > 0]
    for i in range(manchas):
        cx = centro[0] - ejes[0] // 2 + i * (ejes[0] // 2)
        cy = centro[1] + (-1) ** i * ejes[1] // 3
        cv2.circle(img, (cx, cy), 38, (20, 40, 70), -1)
    return img


def a_bytes(img: np.ndarray, formato: str = ".jpg") -> bytes:
    correcto, datos = cv2.imencode(formato, img)
    assert correcto
    return datos.tobytes()


MIME = {".jpg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def archivo(img_o_bytes, nombre: str = "foto.jpg", mime: str | None = None):
    """Tupla lista para el parámetro files de TestClient."""
    datos = img_o_bytes if isinstance(img_o_bytes, bytes) else a_bytes(img_o_bytes)
    extension = "." + nombre.rsplit(".", 1)[-1].lower()
    return (nombre, datos, mime or MIME.get(extension, "application/octet-stream"))


def enviar(client, fruto: str, imagenes: list, tipo_tejido: str | None = None, **datos):
    """Llama a POST /api/analizar con una o más imágenes."""
    formulario = {"fruto": fruto, **datos}
    if tipo_tejido is not None:
        formulario["tipo_tejido"] = tipo_tejido
    archivos = [("imagenes", img) for img in imagenes]
    return client.post("/api/analizar", data=formulario, files=archivos)
