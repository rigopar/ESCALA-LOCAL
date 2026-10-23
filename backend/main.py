import base64
import os
from functools import lru_cache
from importlib import import_module
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

import auth
from database import estado_bd
from errores import manejar_validacion

app = FastAPI(title="Escala API - Demo")
app.include_router(auth.router)
app.add_exception_handler(RequestValidationError, manejar_validacion)

# Orígenes permitidos (RIE-17). Por defecto se acepta cualquiera, que es lo que
# necesita la demo local. En el despliegue se define ESCALA_CORS_ORIGINS con el
# dominio del frontend, por ejemplo "https://escala.vercel.app" (varios, separados
# por comas). ESCALA_CORS_REGEX es opcional y sirve para las URL de vista previa
# de Vercel, por ejemplo "https://escala-.*\.vercel\.app".
ORIGENES_PERMITIDOS = [
    origen.strip()
    for origen in os.getenv("ESCALA_CORS_ORIGINS", "*").split(",")
    if origen.strip()
]
REGEX_ORIGENES = os.getenv("ESCALA_CORS_REGEX") or None

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENES_PERMITIDOS,
    allow_origin_regex=REGEX_ORIGENES,
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_BYTES = 10 * 1024 * 1024  # 10 MB (RF-06)
FRUTOS = {"jitomate", "aguacate"}
ANALIZADOR = os.getenv("ESCALA_ANALYZER", "opencv").strip().lower()
RUTA_MODELO_YOLO = Path(
    os.getenv(
        "ESCALA_YOLO_MODEL",
        str(Path(__file__).parent / "models" / "best.pt"),
    )
)
CONFIANZA_YOLO = float(os.getenv("ESCALA_YOLO_CONF", "0.25"))


def clasificar(porcentaje: float) -> str:
    """Escala de daño (RF-12). Rangos pendientes de validar con el asesor."""
    if porcentaje < 5:
        return "sano"
    if porcentaje < 15:
        return "leve"
    if porcentaje < 30:
        return "moderado"
    return "severo"


@lru_cache(maxsize=1)
def cargar_modelo_yolo():
    if not RUTA_MODELO_YOLO.is_file():
        raise HTTPException(
            503,
            f"No hay un modelo YOLO-seg entrenado en {RUTA_MODELO_YOLO}. "
            "Entrena el modelo o configura ESCALA_YOLO_MODEL.",
        )

    try:
            clase_yolo = import_module("ultralytics").YOLO
    except ImportError as error:
        raise HTTPException(
            503,
            "YOLO-seg está seleccionado pero Ultralytics no está instalado. "
            "Instala backend/requirements-yolo.txt en un entorno compatible.",
        ) from error

    return clase_yolo(str(RUTA_MODELO_YOLO))


def analizar_con_yolo(img: np.ndarray) -> dict:
    alto, ancho = img.shape[:2]
    escala = 800 / max(alto, ancho)
    if escala < 1:
        img = cv2.resize(img, None, fx=escala, fy=escala)

    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if gris.mean() < 50:
        raise HTTPException(422, "La imagen está muy oscura. Tome la foto con mejor iluminación.")
    if cv2.Laplacian(gris, cv2.CV_64F).var() < 30:
        raise HTTPException(422, "La imagen está desenfocada. Mantenga el celular quieto al tomar la foto.")

    prediccion = cargar_modelo_yolo().predict(
        source=img,
        imgsz=640,
        conf=CONFIANZA_YOLO,
        verbose=False,
    )[0]
    if prediccion.masks is None or prediccion.boxes is None:
        raise HTTPException(
            422,
            "YOLO-seg no detectó máscaras. Revisa la imagen o entrena el modelo con más ejemplos.",
        )

    mascaras = prediccion.masks.data.cpu().numpy()
    clases = prediccion.boxes.cls.cpu().numpy().astype(int)
    confianzas = prediccion.boxes.conf.cpu().numpy()
    mascara_fruto = np.zeros(img.shape[:2], dtype=np.uint8)
    candidatos_fruto: list[tuple[int, float, np.ndarray]] = []
    candidatos_danio = np.zeros_like(mascara_fruto)

    for mascara, clase, confianza in zip(mascaras, clases, confianzas):
        if confianza < CONFIANZA_YOLO:
            continue
        mascara_redimensionada = cv2.resize(
            mascara.astype(np.float32),
            (img.shape[1], img.shape[0]),
            interpolation=cv2.INTER_NEAREST,
        ) >= 0.5
        if clase == 0:
            area = int(np.count_nonzero(mascara_redimensionada))
            candidatos_fruto.append((area, float(confianza), mascara_redimensionada))
        elif clase == 1:
            candidatos_danio[mascara_redimensionada] = 255

    if not candidatos_fruto:
        raise HTTPException(
            422,
            "YOLO-seg no detectó el fruto. Verifica la fotografía y las anotaciones de entrenamiento.",
        )

    _, _, mascara_mayor = max(candidatos_fruto, key=lambda candidato: candidato[0])
    mascara_fruto[mascara_mayor] = 255
    candidatos_danio[mascara_fruto == 0] = 0
    area_total = cv2.countNonZero(mascara_fruto)
    if area_total == 0:
        raise HTTPException(422, "La máscara del fruto está vacía.")

    area_danio = cv2.countNonZero(candidatos_danio)
    porcentaje = round(area_danio / area_total * 100, 2)

    capa = img.copy()
    capa[candidatos_danio > 0] = (0, 0, 255)
    resaltada = cv2.addWeighted(img, 0.5, capa, 0.5, 0)
    contornos, _ = cv2.findContours(
        mascara_fruto, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(resaltada, contornos, -1, (0, 200, 0), 2)
    _, png = cv2.imencode(".png", resaltada)

    return {
        "porcentaje": porcentaje,
        "nivel": clasificar(porcentaje),
        "area_total_px": area_total,
        "area_danio_px": area_danio,
        "imagen_resaltada": "data:image/png;base64," + base64.b64encode(png).decode(),
        "metodo": "yolo-seg",
    }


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

    # Segmentar por cromaticidad: la luminancia por sí sola confunde sombras
    # con el fruto. Solo se analiza el componente conectado más grande.
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    sat = cv2.GaussianBlur(hsv[:, :, 1], (7, 7), 0)
    val = hsv[:, :, 2]
    umbral_sat, _ = cv2.threshold(
        sat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )
    _, mascara = cv2.threshold(
        sat, max(umbral_sat, 25), 255, cv2.THRESH_BINARY
    )

    kernel_size = max(3, min(15, int(min(alto, ancho) * 0.02) | 1))
    kernel = cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (kernel_size, kernel_size)
    )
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

    # Excluir el borde segmentado evita que el fondo o su sombra cuenten como daño.
    mascara_interior = cv2.erode(
        mascara_fruto, np.ones((3, 3), np.uint8), iterations=2
    )

    # Comparar cada zona con su entorno reduce falsos positivos por sombras
    # graduales y cambios generales de iluminación.
    ventana_local = max(31, min(101, int(min(alto, ancho) * 0.12) | 1))
    iluminacion_local = cv2.GaussianBlur(
        val, (ventana_local, ventana_local), 0
    ).astype(np.float32)
    valor_relativo = val.astype(np.float32) / np.maximum(iluminacion_local, 1)

    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    color_local = cv2.GaussianBlur(lab, (ventana_local, ventana_local), 0)
    diferencia_color = np.sqrt(
        np.sum((lab[:, :, 1:3] - color_local[:, :, 1:3]) ** 2, axis=2)
    )

    # Una mancha debe ser más oscura que su entorno y presentar un cambio
    # cromático marcado; así se descartan incluso sombras duras.
    candidato_danio = (
        (valor_relativo < 0.78)
        & (diferencia_color > 24)
        & (mascara_interior > 0)
    )
    danio = candidato_danio.astype(np.uint8) * 255
    danio = cv2.morphologyEx(
        danio, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)
    )

    # Ignorar ruido aislado; conservar lesiones suficientemente grandes.
    cantidad, etiquetas, estadisticas, _ = cv2.connectedComponentsWithStats(
        danio, connectivity=8
    )
    area_minima = max(5, int(area_total * 0.00015))
    danio_filtrado = np.zeros_like(danio)
    for etiqueta in range(1, cantidad):
        if estadisticas[etiqueta, cv2.CC_STAT_AREA] >= area_minima:
            danio_filtrado[etiquetas == etiqueta] = 255
    danio = danio_filtrado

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
        "metodo": "opencv",
    }


@app.get("/api/salud")
def salud():
    # "estado" indica que el servidor responde (el frontend lo usa para despertarlo);
    # "base_datos" informa si la conexión a la BD funciona.
    return {
        "estado": "ok",
        "base_datos": estado_bd(),
        "analizador": ANALIZADOR,
        "modelo_yolo_listo": RUTA_MODELO_YOLO.is_file(),
    }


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

    if ANALIZADOR == "opencv":
        funcion_analisis = analizar_imagen
    elif ANALIZADOR == "yolo-seg":
        funcion_analisis = analizar_con_yolo
    else:
        raise HTTPException(
            500,
            "ESCALA_ANALYZER debe ser 'opencv' o 'yolo-seg'.",
        )

    # El análisis usa CPU; se ejecuta en un hilo para no bloquear el servidor
    resultado = await run_in_threadpool(funcion_analisis, img)
    resultado["fruto"] = fruto
    return resultado
