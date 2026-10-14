import base64

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from database import estado_bd

app = FastAPI(title="Escala API - Demo")

# En la demo se permite cualquier origen. En producción se debe restringir
# al dominio del frontend (RIE-17).
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_BYTES = 10 * 1024 * 1024  # 10 MB (RF-06)
FRUTOS = {"jitomate", "aguacate"}


def clasificar(porcentaje: float) -> str:
    """Escala de daño (RF-12). Rangos pendientes de validar con el asesor."""
    if porcentaje < 5:
        return "sano"
    if porcentaje < 15:
        return "leve"
    if porcentaje < 30:
        return "moderado"
    return "severo"


def analizar_imagen(img: np.ndarray) -> dict:
    # Reducir imágenes grandes para que el análisis sea rápido (RNF-02)
    alto, ancho = img.shape[:2]
    escala = 800 / max(alto, ancho)
    if escala < 1:
        img = cv2.resize(img, None, fx=escala, fy=escala)

    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Validación de calidad (RF-14)
    if gris.mean() < 50:
        raise HTTPException(422, "La imagen está muy oscura. Tome la foto con mejor iluminación.")
    if cv2.Laplacian(gris, cv2.CV_64F).var() < 30:
        raise HTTPException(422, "La imagen está desenfocada. Mantenga el celular quieto al tomar la foto.")

    # Segmentar el fruto del fondo (RF-10).
    # Supone un fondo claro y uniforme: el fruto tiene más color (saturación)
    # o es más oscuro que el fondo.
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    sat = cv2.GaussianBlur(hsv[:, :, 1], (7, 7), 0)
    val = hsv[:, :, 2]
    _, mascara = cv2.threshold(sat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mascara[val < 80] = 255  # incluye frutos muy oscuros (aguacate maduro)

    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, kernel)
    mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, kernel)

    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contornos:
        raise HTTPException(422, "No se detectó ningún fruto en la imagen.")

    # Se toma el objeto más grande como el fruto
    contorno = max(contornos, key=cv2.contourArea)
    mascara_fruto = np.zeros_like(gris)
    cv2.drawContours(mascara_fruto, [contorno], -1, 255, cv2.FILLED)

    area_total = cv2.countNonZero(mascara_fruto)
    if area_total < 0.05 * gris.size:
        raise HTTPException(422, "No se detectó ningún fruto. Acerque la cámara al fruto.")

    # Detectar daño (RF-11): zonas notablemente más oscuras que el resto del fruto.
    # Esta regla es temporal; se reemplazará por el modelo entrenado.
    mediana = np.median(val[mascara_fruto > 0])
    danio = ((val < mediana * 0.6) & (mascara_fruto > 0)).astype(np.uint8) * 255
    danio = cv2.morphologyEx(danio, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))

    area_danio = cv2.countNonZero(danio)
    porcentaje = round(area_danio / area_total * 100, 2)

    # Imagen con zonas dañadas resaltadas en rojo y contorno del fruto en verde (RF-13)
    capa = img.copy()
    capa[danio > 0] = (0, 0, 255)
    resaltada = cv2.addWeighted(img, 0.5, capa, 0.5, 0)
    cv2.drawContours(resaltada, [contorno], -1, (0, 200, 0), 2)
    _, png = cv2.imencode(".png", resaltada)

    return {
        "porcentaje": porcentaje,
        "nivel": clasificar(porcentaje),
        "area_total_px": area_total,
        "area_danio_px": area_danio,
        "imagen_resaltada": "data:image/png;base64," + base64.b64encode(png).decode(),
    }


@app.get("/api/salud")
def salud():
    # "estado" sigue indicando que el servidor responde (el frontend lo usa para
    # despertarlo); "base_datos" informa si la conexión a la BD funciona.
    return {"estado": "ok", "base_datos": estado_bd()}


@app.post("/api/analizar")
async def analizar(fruto: str = Form(...), imagen: UploadFile = File(...)):
    if fruto not in FRUTOS:
        raise HTTPException(400, "El tipo de fruto debe ser 'jitomate' o 'aguacate'.")

    datos = await imagen.read()
    if len(datos) > MAX_BYTES:
        raise HTTPException(413, "La imagen supera el tamaño máximo de 10 MB.")

    # Decodificar el contenido real del archivo, no solo revisar la extensión (RNF-10)
    img = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "Formato no válido. Use una imagen JPG, PNG o WEBP.")

    # El análisis usa CPU; se ejecuta en un hilo para no bloquear el servidor
    resultado = await run_in_threadpool(analizar_imagen, img)
    resultado["fruto"] = fruto
    return resultado