import base64
import hashlib
import json
import logging
import os
from functools import lru_cache, partial
from importlib import import_module
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

import administracion
import auth
import analisis
import exportacion
import perfil
import storage
import tratamientos
import telegram_polling
import telegram_webhook
from clasificacion import clasificar_grado, clasificar_nivel
from database import estado_bd
from yolo_onnx import Deteccion, ModeloYoloOnnx
from errores import manejar_validacion

app = FastAPI(title="Escala API")
app.include_router(auth.router)
app.include_router(administracion.router)
app.include_router(analisis.router)
app.include_router(tratamientos.router)
app.include_router(exportacion.router)
app.include_router(perfil.router)
app.include_router(telegram_webhook.router)
app.include_router(storage.router)
app.add_exception_handler(RequestValidationError, manejar_validacion)


# Servidor local: con TELEGRAM_MODO=polling el bot recibe mensajes sin webhook ni URL pública.
@app.on_event("startup")
def _iniciar_telegram_polling() -> None:
    if os.getenv("TELEGRAM_MODO", "").strip().lower() == "polling":
        telegram_polling.iniciar()


@app.on_event("shutdown")
def _detener_telegram_polling() -> None:
    telegram_polling.detener()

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
MAX_PIXELES = 20_000_000
MIMES_IMAGEN = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
FRUTOS = {"jitomate", "aguacate"}
TIPOS_TEJIDO = {"exterior", "cascara", "pulpa"}
ANALIZADOR = os.getenv("ESCALA_ANALYZER", "opencv").strip().lower()
log = logging.getLogger("escala.api")
CARPETA_MODELOS = Path(__file__).parent / "models"


def ruta_modelo_yolo(fruto: str | None = None) -> Path:
    """Ruta del modelo de cada fruto (models/jitomate.onnx) o, si no hay, la del general (best.onnx).

    Con ESCALA_YOLO_MODEL se fuerza un solo modelo para todos los frutos. Se prefiere el .onnx
    (ligero, cabe en Vercel) sobre el .pt.
    """
    explicito = os.getenv("ESCALA_YOLO_MODEL")
    if explicito:
        return Path(explicito)
    candidatos = []
    if fruto:
        candidatos += [CARPETA_MODELOS / f"{fruto}.onnx", CARPETA_MODELOS / f"{fruto}.pt"]
    candidatos += [CARPETA_MODELOS / "best.onnx", CARPETA_MODELOS / "best.pt"]
    return next((c for c in candidatos if c.is_file()), CARPETA_MODELOS / f"{fruto or 'best'}.onnx")


CONFIANZA_YOLO = float(os.getenv("ESCALA_YOLO_CONF", "0.25"))


def clasificar(porcentaje: float) -> str:
    """Conserva el nivel textual de la API a partir del grado compartido."""
    return clasificar_nivel(porcentaje)


def _imagen_data_url(imagen: np.ndarray) -> str:
    exito, png = cv2.imencode(".png", imagen)
    if not exito:
        raise HTTPException(500, "No se pudo generar la máscara del análisis.")
    return "data:image/png;base64," + base64.b64encode(png).decode()


class SinDeteccionYolo(HTTPException):
    """YOLO corrió bien pero no encontró el fruto; el modo auto cae a OpenCV."""


class _ModeloUltralytics:
    def __init__(self, modelo):
        self.modelo = modelo

    def predecir(self, img: np.ndarray, confianza: float) -> list[Deteccion]:
        prediccion = self.modelo.predict(source=img, imgsz=640, conf=confianza, verbose=False)[0]
        if prediccion.masks is None or prediccion.boxes is None:
            return []
        mascaras = prediccion.masks.data.cpu().numpy()
        clases = prediccion.boxes.cls.cpu().numpy().astype(int)
        confianzas = prediccion.boxes.conf.cpu().numpy()
        return [
            Deteccion(
                int(clase),
                float(conf),
                cv2.resize(
                    mascara.astype(np.float32),
                    (img.shape[1], img.shape[0]),
                    interpolation=cv2.INTER_NEAREST,
                ) >= 0.5,
            )
            for mascara, clase, conf in zip(mascaras, clases, confianzas)
        ]


def modelo_yolo_disponible(fruto: str | None = None) -> bool:
    return ruta_modelo_yolo(fruto).is_file()


def cargar_modelo_yolo(fruto: str | None = None):
    return _abrir_modelo(ruta_modelo_yolo(fruto))


@lru_cache(maxsize=4)
def _abrir_modelo(ruta: Path):
    if not ruta.is_file():
        raise HTTPException(
            503,
            f"No hay un modelo YOLO-seg entrenado en {ruta}. "
            "Entrena el modelo o configura ESCALA_YOLO_MODEL.",
        )

    if ruta.suffix.lower() == ".onnx":
        try:
            return ModeloYoloOnnx(ruta)
        except Exception as error:
            raise HTTPException(
                503, f"No se pudo abrir el modelo YOLO-seg (.onnx): {error}"
            ) from error

    try:
        clase_yolo = import_module("ultralytics").YOLO
    except ImportError as error:
        raise HTTPException(
            503,
            "El modelo es un .pt y Ultralytics no está instalado. Exporta el modelo a "
            ".onnx o instala backend/requirements-yolo.txt en un entorno compatible.",
        ) from error

    return _ModeloUltralytics(clase_yolo(str(ruta)))


def analizar_con_yolo(img: np.ndarray, fruto: str | None = None) -> dict:
    alto, ancho = img.shape[:2]
    escala = min(800 / max(alto, ancho), 1)
    if escala < 1:
        img = cv2.resize(img, None, fx=escala, fy=escala)

    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    if gris.mean() < 50:
        raise HTTPException(422, "La imagen está muy oscura. Toma la foto con mejor iluminación.")
    if _nitidez(gris) < UMBRAL_NITIDEZ:
        raise HTTPException(422, "La imagen está desenfocada. Mantenga el celular quieto al tomar la foto.")

    detecciones = cargar_modelo_yolo(fruto).predecir(img, CONFIANZA_YOLO)
    if not detecciones:
        raise SinDeteccionYolo(
            422,
            "YOLO-seg no detectó máscaras. Revisa la imagen o entrena el modelo con más ejemplos.",
        )

    mascara_fruto = np.zeros(img.shape[:2], dtype=np.uint8)
    candidatos_fruto: list[tuple[int, float, np.ndarray]] = []
    candidatos_danio = np.zeros_like(mascara_fruto)

    for deteccion in detecciones:
        if deteccion.confianza < CONFIANZA_YOLO:
            continue
        if deteccion.clase == 0:
            area = int(np.count_nonzero(deteccion.mascara))
            candidatos_fruto.append((area, deteccion.confianza, deteccion.mascara))
        elif deteccion.clase == 1:
            # una mancha con anillo (moho con centro claro) sale a veces como aro: se rellena
            mancha = deteccion.mascara.astype(np.uint8) * 255
            contornos_mancha, _ = cv2.findContours(mancha, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(candidatos_danio, contornos_mancha, -1, 255, cv2.FILLED)

    if not candidatos_fruto:
        raise SinDeteccionYolo(
            422,
            "YOLO-seg no detectó el fruto. Verifica la fotografía y las anotaciones de entrenamiento.",
        )

    _, _, mascara_mayor = max(candidatos_fruto, key=lambda candidato: candidato[0])
    mascara_fruto[mascara_mayor] = 255
    # El modelo a veces deja huecos justo donde está la mancha (la tomó como "no fruto"):
    # se rellenan para que el daño no se recorte ahí y el pincel pueda pintar en esa zona.
    contornos_fruto, _ = cv2.findContours(mascara_fruto, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(mascara_fruto, contornos_fruto, -1, 255, cv2.FILLED)
    candidatos_danio[mascara_fruto == 0] = 0
    area_total = cv2.countNonZero(mascara_fruto)
    if area_total == 0:
        raise HTTPException(422, "La máscara del fruto está vacía.")

    area_danio = cv2.countNonZero(candidatos_danio)
    porcentaje = float(np.floor(area_danio / area_total * 100 * 100 + 0.5) / 100)
    mascara_danio = candidatos_danio.copy()
    _, _, ancho_fruto, alto_fruto = cv2.boundingRect(mascara_fruto)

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
        "ancho_px": int(img.shape[1]),
        "alto_px": int(img.shape[0]),
        "ancho_fruto_px": int(ancho_fruto),
        "alto_fruto_px": int(alto_fruto),
        "escala_imagen": float(escala),
        "mascara_fruto": _imagen_data_url(mascara_fruto),
        "mascara_danio": _imagen_data_url(mascara_danio),
        "imagen_resaltada": "data:image/png;base64," + base64.b64encode(png).decode(),
        "metodo": "yolo-seg",
    }


def analizar_auto(img: np.ndarray, fruto: str | None = None) -> dict:
    """Usa YOLO-seg si hay modelo y, si no hay o no detecta el fruto, cae a OpenCV.

    Así la persona siempre recibe una primera máscara que puede corregir con el pincel.
    Los errores de calidad de la foto (oscura, desenfocada) se siguen mostrando tal cual.
    """
    if not modelo_yolo_disponible(fruto):
        return analizar_imagen(img)
    try:
        resultado = analizar_con_yolo(img, fruto)
        if resultado["porcentaje"] == 0:
            # El modelo vio el fruto pero ningún daño. Con pocas fotos de entrenamiento se le
            # escapan manchas, así que se pide una segunda opinión a OpenCV y se usa si encuentra algo.
            try:
                respaldo = analizar_imagen(img)
            except HTTPException:
                return resultado
            if respaldo["porcentaje"] > 0:
                log.info("YOLO-seg no vio daño y OpenCV sí (%.2f %%); se usa OpenCV.", respaldo["porcentaje"])
                return respaldo
        return resultado
    except SinDeteccionYolo as error:
        log.info("YOLO-seg no detectó el fruto (%s); se usa OpenCV.", error.detail)
    except HTTPException as error:
        if error.status_code != 503:
            raise
        log.warning("YOLO-seg no está disponible (%s); se usa OpenCV.", error.detail)
    return analizar_imagen(img)


def detectar_fruto_distinto(img: np.ndarray, fruto: str) -> str | None:
    """Devuelve el fruto que parece mostrar la foto si claramente no es el elegido (RF-14).

    Regla conservadora basada en el color: solo se rechaza con evidencia fuerte, para
    no bloquear jitomates maduros o aguacates oscuros. El jitomate maduro es rojo vivo
    y el aguacate es verde amarillento o casi negro; casi no se traslapan.
    """
    alto, ancho = img.shape[:2]
    reduccion = min(400 / max(alto, ancho), 1)
    pequena = cv2.resize(img, None, fx=reduccion, fy=reduccion) if reduccion < 1 else img
    hsv = cv2.cvtColor(pequena, cv2.COLOR_BGR2HSV)
    tono, sat, val = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]

    con_color = (sat >= 60) & (val >= 50)  # el fondo gris o blanco casi no tiene saturación
    cantidad = int(con_color.sum())
    if cantidad < 0.03 * con_color.size:
        return None  # no hay fruto visible; el análisis ya avisará

    rojo_vivo = ((tono <= 14) | (tono >= 170)) & (sat >= 140) & (val >= 120)
    verdoso = (tono >= 25) & (tono <= 90)
    fraccion_roja = float((rojo_vivo & con_color).sum()) / cantidad
    fraccion_verde = float((verdoso & con_color).sum()) / cantidad

    if fruto == "aguacate" and fraccion_roja >= 0.40:
        return "jitomate"
    if fruto == "jitomate" and fraccion_verde >= 0.55 and fraccion_roja < 0.05:
        return "aguacate"
    return None


def verificar_frutos_coinciden(imagenes: list[np.ndarray], fruto: str) -> None:
    """Revisa TODAS las vistas y, si alguna no coincide, indica exactamente cuáles.

    Antes se detenía en la primera foto; si la que fallaba era la segunda (o ambas),
    el usuario no sabía cuál reemplazar.
    """
    distintas = [
        (numero, parecido)
        for numero, imagen in enumerate(imagenes, start=1)
        if (parecido := detectar_fruto_distinto(imagen, fruto)) is not None
    ]
    if not distintas:
        return
    parecido = distintas[0][1]
    sugerencia = "Cambia el fruto seleccionado o toma otra fotografía."
    if len(imagenes) == 1:
        mensaje = f"La fotografía parece un {parecido}, pero seleccionaste {fruto}. {sugerencia}"
    elif len(distintas) == 1:
        numero = distintas[0][0]
        mensaje = (
            f"La fotografía (vista {numero}) parece un {parecido}, pero seleccionaste {fruto}. "
            f"Reemplaza la vista {numero} o cambia el fruto seleccionado."
        )
    else:
        numeros = " y ".join(str(numero) for numero, _ in distintas)
        mensaje = (
            f"Las fotografías (vistas {numeros}) no coinciden: cada una parece un {parecido}, "
            f"pero seleccionaste {fruto}. {sugerencia}"
        )
    raise HTTPException(422, mensaje)


UMBRAL_NITIDEZ = 25.0


def _nitidez(gris: np.ndarray) -> float:
    """Varianza del laplaciano medida siempre a 320 px de lado mayor.

    A 800 px, un jitomate brillante sobre un fondo liso puede dar valores muy bajos aunque la
    foto esté enfocada (8.6 en una foto real), mientras que a 320 px da cerca de 50. Una foto
    desenfocada (aunque sea poco) cae por debajo de 20 a esa escala, así que la medida sigue
    distinguiendo lo movido de lo simplemente suave y no depende de la resolución de origen.
    """
    lado = max(gris.shape[:2])
    if lado > 320:
        factor = 320 / lado
        gris = cv2.resize(gris, None, fx=factor, fy=factor, interpolation=cv2.INTER_AREA)
    return float(cv2.Laplacian(gris, cv2.CV_64F).var())


def _contorno_dudoso(contorno: np.ndarray, forma: tuple[int, ...]) -> bool:
    """El contorno por saturación no es confiable si toca el borde de la foto o es muy irregular."""
    alto, ancho = forma[:2]
    x, y, w, h = cv2.boundingRect(contorno)
    if x <= 1 or y <= 1 or x + w >= ancho - 1 or y + h >= alto - 1:
        return True
    casco = cv2.contourArea(cv2.convexHull(contorno))
    return casco > 0 and cv2.contourArea(contorno) / casco < 0.85


def _contorno_por_fondo(img: np.ndarray) -> np.ndarray | None:
    """Segmenta el fruto por su diferencia con el color del fondo.

    Sirve para frutos oscuros o poco saturados (un aguacate Hass casi negro sobre un fondo
    claro), donde la saturación falla. Ignora los objetos que tocan el borde de la foto,
    porque el fruto debe verse completo dentro del encuadre (RF-14).
    """
    alto, ancho = img.shape[:2]
    lab = cv2.cvtColor(cv2.GaussianBlur(img, (5, 5), 0), cv2.COLOR_BGR2LAB).astype(np.float32)
    grosor = max(4, int(min(alto, ancho) * 0.04))
    borde = np.concatenate([
        lab[:grosor].reshape(-1, 3), lab[-grosor:].reshape(-1, 3),
        lab[:, :grosor].reshape(-1, 3), lab[:, -grosor:].reshape(-1, 3),
    ])
    distancia = np.sqrt(((lab - np.median(borde, axis=0)) ** 2).sum(axis=2))
    escala = np.clip(distancia * 4, 0, 255).astype(np.uint8)
    umbral, _ = cv2.threshold(escala, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    tam = max(3, min(15, int(min(alto, ancho) * 0.02) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (tam, tam))
    # Se sube el umbral hasta que aparezca un objeto completo (sin tocar el borde y compacto):
    # el umbral más bajo que lo logra conserva el contorno más fiel del fruto, y los fondos con
    # viñeteo o sombras suaves dejan de pegarse al fruto.
    for corte in range(max(int(umbral), 60), 250, 10):
        mascara = (escala > corte).astype(np.uint8) * 255
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_CLOSE, kernel)
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, kernel)
        cantidad, etiquetas, estadisticas, _ = cv2.connectedComponentsWithStats(mascara)
        mejor, area_mejor = None, 0
        for i in range(1, cantidad):
            x, y, w, h, area = estadisticas[i]
            if x <= 1 or y <= 1 or x + w >= ancho - 1 or y + h >= alto - 1:
                continue
            if area > area_mejor and area >= 0.05 * alto * ancho:
                mejor, area_mejor = i, int(area)
        if mejor is None:
            continue
        contornos, _ = cv2.findContours((etiquetas == mejor).astype(np.uint8) * 255, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contornos:
            continue
        contorno = max(contornos, key=cv2.contourArea)
        casco = cv2.contourArea(cv2.convexHull(contorno))
        if casco > 0 and cv2.contourArea(contorno) / casco >= 0.95:
            return _quitar_salientes(contorno, alto, ancho)
    return None


def _quitar_salientes(contorno: np.ndarray, alto: int, ancho: int) -> np.ndarray:
    """Elimina tiras delgadas pegadas al fruto (halos del fondo) sin tocar su forma general."""
    objeto = np.zeros((alto, ancho), np.uint8)
    cv2.drawContours(objeto, [contorno], -1, 255, cv2.FILLED)
    lado = max(5, int(min(alto, ancho) * 0.08) | 1)
    abierto = cv2.morphologyEx(objeto, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (lado, lado)))
    if cv2.countNonZero(abierto) < 0.8 * cv2.countNonZero(objeto):
        return contorno  # el recorte quitaría demasiado: se conserva el contorno original
    contornos, _ = cv2.findContours(abierto, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    return max(contornos, key=cv2.contourArea) if contornos else contorno


def analizar_imagen(img: np.ndarray) -> dict:
    # Reducir imágenes grandes para que el análisis sea rápido (RNF-02)
    alto, ancho = img.shape[:2]
    escala = min(800 / max(alto, ancho), 1)
    if escala < 1:
        img = cv2.resize(img, None, fx=escala, fy=escala)

    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # Validación de calidad (RF-14)
    if gris.mean() < 50:
        raise HTTPException(422, "La imagen está muy oscura. Toma la foto con mejor iluminación.")
    if _nitidez(gris) < UMBRAL_NITIDEZ:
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

    # Se toma el objeto más grande como el fruto
    contorno = max(contornos, key=cv2.contourArea) if contornos else None
    if contorno is None or _contorno_dudoso(contorno, gris.shape):
        alterno = _contorno_por_fondo(img)
        if alterno is not None:
            contorno = alterno
    if contorno is None:
        raise HTTPException(422, "No se detectó ningún fruto en la imagen.")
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
    porcentaje = float(np.floor(area_danio / area_total * 100 * 100 + 0.5) / 100)
    _, _, ancho_fruto, alto_fruto = cv2.boundingRect(contorno)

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
        "ancho_px": int(img.shape[1]),
        "alto_px": int(img.shape[0]),
        "ancho_fruto_px": int(ancho_fruto),
        "alto_fruto_px": int(alto_fruto),
        "escala_imagen": float(escala),
        "mascara_fruto": _imagen_data_url(mascara_fruto),
        "mascara_danio": _imagen_data_url(danio),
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
        "modelo_yolo_listo": any(modelo_yolo_disponible(f) for f in sorted(FRUTOS)),
        "modelos_yolo": {f: modelo_yolo_disponible(f) for f in sorted(FRUTOS)},
    }


def _son_similares(imagen_a: np.ndarray, imagen_b: np.ndarray) -> bool:
    def hash_perceptual(imagen: np.ndarray) -> np.ndarray:
        gris = cv2.cvtColor(imagen, cv2.COLOR_BGR2GRAY)
        reducido = cv2.resize(gris, (9, 8), interpolation=cv2.INTER_AREA)
        return reducido[:, 1:] > reducido[:, :-1]

    hash_a = hash_perceptual(imagen_a)
    hash_b = hash_perceptual(imagen_b)
    return int(np.count_nonzero(hash_a != hash_b)) <= 5


@app.post("/api/analizar")
async def analizar(
    fruto: str = Form(...),
    imagen: UploadFile | None = File(default=None),
    imagenes: list[UploadFile] | None = File(default=None),
    tipo_tejido: str = Form(default="exterior"),
    calibracion_cm: float | None = Form(default=None),
    calibracion_px: float | None = Form(default=None),
    calibraciones_json: str | None = Form(default=None),
):
    if fruto not in FRUTOS:
        raise HTTPException(400, "El tipo de fruto debe ser 'jitomate' o 'aguacate'.")

    if tipo_tejido not in TIPOS_TEJIDO:
        raise HTTPException(400, "El tipo de tejido no es válido.")
    if fruto == "jitomate" and tipo_tejido != "exterior":
        raise HTTPException(400, "El jitomate solo admite análisis exterior.")
    if fruto == "aguacate" and tipo_tejido == "exterior":
        raise HTTPException(400, "Selecciona Cáscara o Pulpa para el aguacate.")

    archivos = list(imagenes or [])
    if imagen is not None:
        archivos.append(imagen)
    cantidad_esperada = 1 if fruto == "aguacate" and tipo_tejido == "pulpa" else 2
    if len(archivos) != cantidad_esperada:
        raise HTTPException(
            400,
            f"Este análisis requiere exactamente {cantidad_esperada} fotografía(s).",
        )
    calibraciones: list[dict[str, float | None]] | None = None
    if calibraciones_json is not None:
        try:
            valores_calibracion = json.loads(calibraciones_json)
        except json.JSONDecodeError as error:
            raise HTTPException(400, "La calibración por vista no contiene JSON válido.") from error
        if not isinstance(valores_calibracion, list) or len(valores_calibracion) != cantidad_esperada:
            raise HTTPException(400, "Indica una calibración por cada fotografía.")
        calibraciones = []
        for valor in valores_calibracion:
            if not isinstance(valor, dict):
                raise HTTPException(400, "Una calibración por vista tiene un formato inválido.")
            longitud_cm = valor.get("cm")
            longitud_px = valor.get("px")
            if (longitud_cm is None) != (longitud_px is None):
                raise HTTPException(400, "Cada calibración requiere cm y píxeles.")
            if longitud_cm is not None and (
                isinstance(longitud_cm, bool) or isinstance(longitud_px, bool)
                or not isinstance(longitud_cm, (int, float))
                or not isinstance(longitud_px, (int, float))
                or not np.isfinite(longitud_cm) or not np.isfinite(longitud_px)
                or longitud_cm <= 0 or longitud_px <= 0
            ):
                raise HTTPException(400, "La calibración requiere valores positivos en cm y píxeles.")
            calibraciones.append({"cm": longitud_cm, "px": longitud_px})
        if calibracion_cm is not None or calibracion_px is not None:
            raise HTTPException(400, "Usa calibración por vista o la calibración general, no ambas.")
    else:
        calibrada = calibracion_cm is not None or calibracion_px is not None
        if calibrada and (
            calibracion_cm is None or calibracion_px is None
            or not np.isfinite(calibracion_cm) or not np.isfinite(calibracion_px)
            or calibracion_cm <= 0 or calibracion_px <= 0
        ):
            raise HTTPException(400, "La calibración requiere valores positivos en cm y píxeles.")

    datos_archivos: list[bytes] = []
    imagenes_decodificadas: list[np.ndarray] = []
    for archivo in archivos:
        extension = (archivo.filename or "").lower().rsplit(".", 1)
        extension = f".{extension[-1]}" if len(extension) == 2 else ""
        mime = MIMES_IMAGEN.get(extension)
        if mime is None or archivo.content_type not in (mime, "application/octet-stream", None):
            raise HTTPException(400, "Formato no válido. Usa una imagen JPG, PNG o WEBP.")
        datos = await archivo.read(MAX_BYTES + 1)
        if len(datos) > MAX_BYTES:
            raise HTTPException(413, "Cada imagen debe tener un tamaño máximo de 10 MB.")
        firma_valida = (
            datos.startswith(b"\xff\xd8")
            if mime == "image/jpeg"
            else datos.startswith(b"\x89PNG\r\n\x1a\n")
            if mime == "image/png"
            else datos.startswith(b"RIFF") and datos[8:12] == b"WEBP"
        )
        if not firma_valida:
            raise HTTPException(400, "La extensión de la imagen no coincide con su formato.")
        imagen_decodificada = cv2.imdecode(np.frombuffer(datos, np.uint8), cv2.IMREAD_COLOR)
        if imagen_decodificada is None:
            raise HTTPException(400, "Formato no válido. Usa una imagen JPG, PNG o WEBP.")
        if imagen_decodificada.shape[0] * imagen_decodificada.shape[1] > MAX_PIXELES:
            raise HTTPException(413, "La resolución de cada fotografía debe ser menor a 20 megapíxeles.")
        datos_archivos.append(datos)
        imagenes_decodificadas.append(imagen_decodificada)

    if ANALIZADOR == "opencv":
        funcion_analisis = analizar_imagen
    elif ANALIZADOR == "yolo-seg":
        funcion_analisis = partial(analizar_con_yolo, fruto=fruto)
    elif ANALIZADOR == "auto":
        funcion_analisis = partial(analizar_auto, fruto=fruto)
    else:
        raise HTTPException(
            500,
            "ESCALA_ANALYZER debe ser 'opencv', 'yolo-seg' o 'auto'.",
        )

    def analizar_vistas() -> list[dict]:
        resultados = []
        for numero, imagen in enumerate(imagenes_decodificadas, start=1):
            try:
                resultados.append(funcion_analisis(imagen))
            except HTTPException as error:
                # Con dos fotos hay que decir cuál falló para que el usuario sepa cuál cambiar
                if len(imagenes_decodificadas) > 1 and error.status_code == 422:
                    raise HTTPException(422, f"Vista {numero}: {error.detail}") from error
                raise
        return resultados

    vistas = await run_in_threadpool(analizar_vistas)
    # Se revisan todas las vistas (no solo la primera) y se indica cuál no coincide.
    verificar_frutos_coinciden(imagenes_decodificadas, fruto)
    if calibraciones is not None:
        for vista, calibracion in zip(vistas, calibraciones):
            cm = calibracion["cm"]
            px = calibracion["px"]
            vista["cm_por_px"] = (
                float(cm) / (float(px) * vista["escala_imagen"])
                if cm is not None and px is not None else None
            )
    else:
        calibrada = calibracion_cm is not None
        for vista in vistas:
            vista["cm_por_px"] = (
                calibracion_cm / (calibracion_px * vista["escala_imagen"])
                if calibrada and calibracion_cm is not None and calibracion_px is not None
                else None
            )
    duplicado_exacto = (
        len(datos_archivos) == 2
        and hashlib.sha256(datos_archivos[0]).digest() == hashlib.sha256(datos_archivos[1]).digest()
    )
    duplicado_visual = (
        len(imagenes_decodificadas) == 2
        and _son_similares(imagenes_decodificadas[0], imagenes_decodificadas[1])
    )
    vistas_contadas = [0] if duplicado_exacto else list(range(len(vistas)))
    area_total_px = sum(vistas[i]["area_total_px"] for i in vistas_contadas)
    area_danio_px = sum(vistas[i]["area_danio_px"] for i in vistas_contadas)
    porcentajes_vista = [
        vistas[i]["area_danio_px"] / vistas[i]["area_total_px"] * 100
        for i in vistas_contadas
    ]
    porcentaje = float(np.floor(sum(porcentajes_vista) / len(porcentajes_vista) * 100 + 0.5) / 100)

    areas_total_cm2: list[float] = []
    areas_danio_cm2: list[float] = []
    anchos_cm: list[float] = []
    altos_cm: list[float] = []
    calibracion_completa = all(vistas[indice]["cm_por_px"] is not None for indice in vistas_contadas)
    if calibracion_completa:
        for indice in vistas_contadas:
            vista = vistas[indice]
            cm_por_px = vista["cm_por_px"]
            areas_total_cm2.append(vista["area_total_px"] * cm_por_px**2)
            areas_danio_cm2.append(vista["area_danio_px"] * cm_por_px**2)
            anchos_cm.append(vista["ancho_fruto_px"] * cm_por_px)
            altos_cm.append(vista["alto_fruto_px"] * cm_por_px)

    return {
        "fruto": fruto,
        "tipo_tejido": tipo_tejido,
        "porcentaje": porcentaje,
        "grado": clasificar_grado(porcentaje, fruto),
        "nivel": clasificar_nivel(porcentaje, fruto),
        "area_total_px": area_total_px,
        "area_danio_px": area_danio_px,
        "area_total_cm2": round(sum(areas_total_cm2), 2) if calibracion_completa else None,
        "area_danio_cm2": round(sum(areas_danio_cm2), 2) if calibracion_completa else None,
        "tamano_ancho_cm": round(max(anchos_cm), 2) if calibracion_completa else None,
        "tamano_alto_cm": round(max(altos_cm), 2) if calibracion_completa else None,
        "calibracion_disponible": calibracion_completa,
        "calibracion_cm": calibracion_cm if calibraciones is None else None,
        "calibracion_px": calibracion_px if calibraciones is None else None,
        "posible_duplicado": duplicado_exacto or duplicado_visual,
        "vistas_contadas": vistas_contadas,
        "vistas": vistas,
        "imagen_resaltada": vistas[0]["imagen_resaltada"],
        "metodo": "yolo-seg" if all(v.get("metodo") == "yolo-seg" for v in vistas) else "opencv",
    }


# --- Frontend compilado (servidor local) ------------------------------------------
# Si existe frontend/dist, la misma API entrega la página en http://localhost:8000.
# Se registra al final para que todas las rutas /api/... tengan prioridad.
CARPETA_FRONTEND = Path(
    os.getenv("ESCALA_FRONTEND_DIR", "").strip()
    or Path(__file__).resolve().parent.parent / "frontend" / "dist"
).resolve()

if (CARPETA_FRONTEND / "index.html").is_file():

    @app.get("/{ruta:path}", include_in_schema=False)
    def frontend(ruta: str):
        if ruta == "api" or ruta.startswith("api/"):
            raise HTTPException(404, "Not Found")
        archivo = (CARPETA_FRONTEND / ruta).resolve() if ruta else CARPETA_FRONTEND / "index.html"
        if ruta and CARPETA_FRONTEND in archivo.parents and archivo.is_file():
            # El service worker y el HTML deben revisarse siempre para recibir actualizaciones
            sin_cache = archivo.name in {"sw.js", "registerSW.js", "index.html", "manifest.webmanifest"}
            return FileResponse(archivo, headers={"Cache-Control": "no-cache"} if sin_cache else None)
        return FileResponse(CARPETA_FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
