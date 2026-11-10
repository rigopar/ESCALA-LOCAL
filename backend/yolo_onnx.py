"""Inferencia de YOLO-seg con ONNX Runtime.

Sirve para correr el modelo entrenado sin PyTorch ni Ultralytics: el paquete pesa unos
cuantos MB y cabe en una función de Vercel. El modelo se exporta una sola vez desde el
entrenamiento (`yolo export model=best.pt format=onnx imgsz=640`).

Formato que espera (el de YOLOv8 y YOLO11 de segmentación):
  - entrada  "images": 1 x 3 x 640 x 640, RGB, valores de 0 a 1
  - salida 0: 1 x (4 + clases + coeficientes) x candidatos, cajas en formato xywh
  - salida 1: 1 x coeficientes x alto_mascara x ancho_mascara (prototipos)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

TAMANO_ENTRADA = 640
COLOR_RELLENO = 114
MAX_DETECCIONES = 50


@dataclass
class Deteccion:
    clase: int
    confianza: float
    mascara: np.ndarray  # booleana, con el tamaño de la imagen original


def _letterbox(img: np.ndarray, tam: int) -> tuple[np.ndarray, float, int, int, int, int]:
    """Ajusta la imagen a tam x tam sin deformarla. Devuelve también el recorte útil."""
    alto, ancho = img.shape[:2]
    razon = min(tam / alto, tam / ancho)
    nuevo_ancho, nuevo_alto = round(ancho * razon), round(alto * razon)
    if (nuevo_ancho, nuevo_alto) != (ancho, alto):
        img = cv2.resize(img, (nuevo_ancho, nuevo_alto), interpolation=cv2.INTER_LINEAR)
    izquierda = int(round((tam - nuevo_ancho) / 2 - 0.1))
    arriba = int(round((tam - nuevo_alto) / 2 - 0.1))
    lienzo = np.full((tam, tam, 3), COLOR_RELLENO, dtype=np.uint8)
    lienzo[arriba:arriba + nuevo_alto, izquierda:izquierda + nuevo_ancho] = img
    return lienzo, razon, izquierda, arriba, nuevo_ancho, nuevo_alto


def _sigmoide(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -50, 50)))


class ModeloYoloOnnx:
    def __init__(self, ruta: Path | str, tam: int = TAMANO_ENTRADA):
        try:
            import onnxruntime as ort
        except ImportError as error:  # pragma: no cover - depende del entorno
            raise RuntimeError("Falta onnxruntime para usar el modelo .onnx.") from error
        opciones = ort.SessionOptions()
        opciones.log_severity_level = 3
        self.sesion = ort.InferenceSession(
            str(ruta), sess_options=opciones, providers=["CPUExecutionProvider"]
        )
        self.entrada = self.sesion.get_inputs()[0].name
        self.tam = tam

    def predecir(self, img_bgr: np.ndarray, confianza: float, iou: float = 0.7) -> list[Deteccion]:
        alto, ancho = img_bgr.shape[:2]
        lienzo, razon, izquierda, arriba, nuevo_ancho, nuevo_alto = _letterbox(img_bgr, self.tam)
        bloque = lienzo[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255.0
        salidas = self.sesion.run(None, {self.entrada: np.ascontiguousarray(bloque)})
        return decodificar(
            salidas, confianza, iou, (alto, ancho), self.tam, izquierda, arriba, nuevo_ancho, nuevo_alto
        )


def decodificar(
    salidas: list[np.ndarray],
    confianza: float,
    iou: float,
    forma_original: tuple[int, int],
    tam: int,
    izquierda: int,
    arriba: int,
    nuevo_ancho: int,
    nuevo_alto: int,
) -> list[Deteccion]:
    """Convierte las salidas crudas del modelo en máscaras sobre la imagen original."""
    protos = next(s for s in salidas if s.ndim == 4)[0]          # (nm, mh, mw)
    candidatos = next(s for s in salidas if s.ndim == 3)[0].T    # (N, 4 + nc + nm)
    n_mascaras = protos.shape[0]
    n_clases = candidatos.shape[1] - 4 - n_mascaras
    if n_clases < 1:
        raise ValueError("La salida del modelo no tiene el formato de YOLO-seg.")

    puntajes = candidatos[:, 4:4 + n_clases]
    clases = puntajes.argmax(axis=1)
    confianzas = puntajes.max(axis=1)
    conservar = confianzas >= confianza
    if not conservar.any():
        return []
    candidatos, clases, confianzas = candidatos[conservar], clases[conservar], confianzas[conservar]

    cajas = candidatos[:, :4]
    x1 = cajas[:, 0] - cajas[:, 2] / 2
    y1 = cajas[:, 1] - cajas[:, 3] / 2
    x2 = cajas[:, 0] + cajas[:, 2] / 2
    y2 = cajas[:, 1] + cajas[:, 3] / 2

    elegidos: list[int] = []
    for clase in np.unique(clases):
        indices = np.where(clases == clase)[0]
        rect = [[float(x1[i]), float(y1[i]), float(x2[i] - x1[i]), float(y2[i] - y1[i])] for i in indices]
        pasan = cv2.dnn.NMSBoxes(rect, [float(confianzas[i]) for i in indices], confianza, iou)
        elegidos.extend(int(indices[p]) for p in np.array(pasan).reshape(-1))
    elegidos = sorted(elegidos, key=lambda i: -confianzas[i])[:MAX_DETECCIONES]
    if not elegidos:
        return []

    coeficientes = candidatos[elegidos, 4 + n_clases:]
    mapas = _sigmoide(coeficientes @ protos.reshape(n_mascaras, -1)).reshape(
        len(elegidos), protos.shape[1], protos.shape[2]
    )

    alto, ancho = forma_original
    resultado: list[Deteccion] = []
    for posicion, i in enumerate(elegidos):
        mapa = cv2.resize(mapas[posicion], (tam, tam), interpolation=cv2.INTER_LINEAR)
        caja = np.zeros_like(mapa)
        c1, f1 = max(int(np.floor(x1[i])), 0), max(int(np.floor(y1[i])), 0)
        c2, f2 = min(int(np.ceil(x2[i])), tam), min(int(np.ceil(y2[i])), tam)
        caja[f1:f2, c1:c2] = 1.0
        mapa = mapa * caja
        util = mapa[arriba:arriba + nuevo_alto, izquierda:izquierda + nuevo_ancho]
        mascara = cv2.resize(util, (ancho, alto), interpolation=cv2.INTER_LINEAR) >= 0.5
        resultado.append(Deteccion(int(clases[i]), float(confianzas[i]), mascara))
    return resultado
