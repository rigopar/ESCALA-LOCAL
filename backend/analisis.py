"""Persistencia autenticada de análisis e imágenes privadas."""
import base64
import asyncio
import binascii
import json
import logging
import math
import re
import struct
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path, PurePath

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from clasificacion import clasificar_grado, clasificar_nivel
from database import get_db
from models import Analisis, AnalisisDetalle, AnalisisVista, Tratamiento, Usuario
from seguridad import get_usuario_actual
from storage import (
    crear_url_firmada,
    crear_urls_firmadas,
    eliminar_objetos,
    obtener_objeto_opcional,
    subir_objeto,
    verificar_configuracion,
)

log = logging.getLogger("escala.analisis")
router = APIRouter(prefix="/api/analisis", tags=["Análisis"])

MAX_BYTES = 10 * 1024 * 1024
MAX_JSON_BYTES = 40 * 1024 * 1024
MAX_PIXELES = 20_000_000
MIMES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
TEJIDOS = {"exterior", "cascara", "pulpa"}
# Campos de texto opcionales del formulario y su longitud máxima
TEXTOS_OPCIONALES = {"etiqueta": 60, "comentario_tratamiento": 1000}
MAX_RESULTADOS = 5000


def _numero(datos: dict, clave: str, *, minimo: float = 0) -> float:
    valor = datos.get(clave)
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise HTTPException(422, f"El resultado contiene un valor inválido en '{clave}'.")
    if not math.isfinite(valor) or valor < minimo:
        raise HTTPException(422, f"El resultado contiene un valor fuera de rango en '{clave}'.")
    return float(valor)


def _decodificar_png(valor: object, campo: str) -> tuple[bytes, np.ndarray]:
    if not isinstance(valor, str):
        raise HTTPException(422, f"Falta la máscara '{campo}'.")
    coincidencia = re.fullmatch(r"data:image/png;base64,([A-Za-z0-9+/=]+)", valor)
    if coincidencia is None or len(valor) > MAX_BYTES * 2:
        raise HTTPException(422, f"La imagen '{campo}' no tiene un formato PNG válido.")
    try:
        contenido = base64.b64decode(coincidencia.group(1), validate=True)
    except (binascii.Error, ValueError) as error:
        raise HTTPException(422, f"La imagen '{campo}' no tiene un formato PNG válido.") from error
    if len(contenido) > MAX_BYTES:
        raise HTTPException(413, f"La imagen '{campo}' supera el máximo de 10 MB.")
    imagen = cv2.imdecode(np.frombuffer(contenido, np.uint8), cv2.IMREAD_UNCHANGED)
    if imagen is None:
        raise HTTPException(422, f"No se pudo decodificar la imagen '{campo}'.")
    if imagen.ndim == 2:
        matriz = cv2.threshold(imagen, 0, 255, cv2.THRESH_BINARY)[1]
    else:
        matriz = cv2.cvtColor(imagen[:, :, :3], cv2.COLOR_BGR2GRAY)
        if imagen.shape[2] == 4:
            matriz[imagen[:, :, 3] <= 127] = 0
        matriz = cv2.threshold(matriz, 0, 255, cv2.THRESH_BINARY)[1]
    if matriz.shape[0] * matriz.shape[1] > MAX_PIXELES:
        raise HTTPException(413, f"La imagen '{campo}' supera la resolución permitida.")
    return contenido, matriz


def _imagen_resaltada(
    original_bytes: bytes,
    mascara_fruto: np.ndarray,
    mascara_danio: np.ndarray,
) -> bytes:
    original = cv2.imdecode(np.frombuffer(original_bytes, np.uint8), cv2.IMREAD_COLOR)
    if original is None:
        raise HTTPException(422, "No se pudo reconstruir la imagen original.")
    alto, ancho = mascara_fruto.shape
    original = cv2.resize(original, (ancho, alto), interpolation=cv2.INTER_AREA)
    capa = original.copy()
    capa[mascara_danio > 0] = (0, 0, 255)
    resaltada = cv2.addWeighted(original, 0.5, capa, 0.5, 0)
    contornos, _ = cv2.findContours(
        mascara_fruto, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    cv2.drawContours(resaltada, contornos, -1, (0, 200, 0), 2)
    correcto, png = cv2.imencode(".png", resaltada)
    if not correcto:
        raise HTTPException(500, "No se pudo generar la imagen resaltada.")
    return png.tobytes()


def _texto_tarjeta(
    imagen: np.ndarray,
    texto: str,
    posicion: tuple[int, int],
    *,
    escala: float = 0.65,
    color: tuple[int, int, int] = (34, 56, 48),
    grosor: int = 1,
    ancho_maximo: int = 790,
) -> None:
    fuente = _fuente_tarjeta(max(10, round(escala * 32)), grosor > 1)
    while texto and fuente.getlength(texto) > ancho_maximo:
        texto = texto[:-4] + "..." if len(texto) > 4 else texto[:-1]
    lienzo = Image.fromarray(cv2.cvtColor(imagen, cv2.COLOR_BGR2RGB))
    ImageDraw.Draw(lienzo).text(
        posicion,
        texto,
        font=fuente,
        fill=(color[2], color[1], color[0]),
        anchor="ls",
    )
    imagen[:] = cv2.cvtColor(np.asarray(lienzo), cv2.COLOR_RGB2BGR)


@lru_cache(maxsize=32)
def _fuente_tarjeta(tamano: int, negrita: bool) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sufijo = "Bold" if negrita else "Regular"
    segoe = "segoeuib.ttf" if negrita else "segoeui.ttf"
    arial = "arialbd.ttf" if negrita else "arial.ttf"
    candidatos = (
        Path("C:/Windows/Fonts") / f"Inter-{sufijo}.ttf",
        Path("C:/Windows/Fonts") / "Inter.ttf",
        Path("C:/Windows/Fonts") / segoe,
        Path("C:/Windows/Fonts") / arial,
        Path("/usr/share/fonts/truetype/inter") / f"Inter-{sufijo}.ttf",
        Path("/usr/share/fonts/truetype/msttcorefonts") / ("Arial_Bold.ttf" if negrita else "Arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu") / ("DejaVuSans-Bold.ttf" if negrita else "DejaVuSans.ttf"),
        Path("/Library/Fonts") / ("Arial Bold.ttf" if negrita else "Arial.ttf"),
    )
    for candidato in candidatos:
        if candidato.is_file():
            try:
                return ImageFont.truetype(str(candidato), tamano)
            except OSError:
                continue
    return ImageFont.load_default(size=tamano)


def _encajar_imagen(imagen: np.ndarray, tamano: tuple[int, int]) -> np.ndarray:
    ancho, alto = tamano
    salida = np.full((alto, ancho, 3), (246, 248, 246), dtype=np.uint8)
    escala = min(ancho / imagen.shape[1], alto / imagen.shape[0])
    dimensiones = (max(1, round(imagen.shape[1] * escala)), max(1, round(imagen.shape[0] * escala)))
    redimensionada = cv2.resize(imagen, dimensiones, interpolation=cv2.INTER_AREA)
    x = (ancho - dimensiones[0]) // 2
    y = (alto - dimensiones[1]) // 2
    salida[y:y + dimensiones[1], x:x + dimensiones[0]] = redimensionada
    return salida


def _rectangulo_redondeado(
    imagen: np.ndarray,
    inicio: tuple[int, int],
    fin: tuple[int, int],
    color: tuple[int, int, int],
    *,
    radio: int = 16,
    grosor: int = -1,
) -> None:
    x1, y1 = inicio
    x2, y2 = fin
    radio = min(radio, (x2 - x1) // 2, (y2 - y1) // 2)
    if grosor < 0:
        cv2.rectangle(imagen, (x1 + radio, y1), (x2 - radio, y2), color, -1)
        cv2.rectangle(imagen, (x1, y1 + radio), (x2, y2 - radio), color, -1)
        for centro in (
            (x1 + radio, y1 + radio),
            (x2 - radio, y1 + radio),
            (x1 + radio, y2 - radio),
            (x2 - radio, y2 - radio),
        ):
            cv2.circle(imagen, centro, radio, color, -1, cv2.LINE_AA)
        return
    cv2.line(imagen, (x1 + radio, y1), (x2 - radio, y1), color, grosor, cv2.LINE_AA)
    cv2.line(imagen, (x1 + radio, y2), (x2 - radio, y2), color, grosor, cv2.LINE_AA)
    cv2.line(imagen, (x1, y1 + radio), (x1, y2 - radio), color, grosor, cv2.LINE_AA)
    cv2.line(imagen, (x2, y1 + radio), (x2, y2 - radio), color, grosor, cv2.LINE_AA)
    for centro, angulos in (
        ((x1 + radio, y1 + radio), (180, 270)),
        ((x2 - radio, y1 + radio), (270, 360)),
        ((x1 + radio, y2 - radio), (90, 180)),
        ((x2 - radio, y2 - radio), (0, 90)),
    ):
        cv2.ellipse(imagen, centro, (radio, radio), 0, *angulos, color, grosor, cv2.LINE_AA)


def _pegar_imagen_redondeada(
    destino: np.ndarray,
    imagen: np.ndarray,
    posicion: tuple[int, int],
    tamano: tuple[int, int],
    radio: int = 14,
) -> None:
    x, y = posicion
    ancho, alto = tamano
    encajada = _encajar_imagen(imagen, tamano)
    mascara = np.zeros((alto, ancho), dtype=np.uint8)
    cv2.rectangle(mascara, (radio, 0), (ancho - radio, alto), 255, -1)
    cv2.rectangle(mascara, (0, radio), (ancho, alto - radio), 255, -1)
    for centro in (
        (radio, radio),
        (ancho - radio, radio),
        (radio, alto - radio),
        (ancho - radio, alto - radio),
    ):
        cv2.circle(mascara, centro, radio, 255, -1, cv2.LINE_AA)
    region = destino[y:y + alto, x:x + ancho]
    region[mascara > 0] = encajada[mascara > 0]


def _generar_tarjeta_compartir(registro: Analisis, imagenes_resaltadas: list[np.ndarray]) -> bytes:
    ancho, alto = 900, 1200
    verde_oscuro = (49, 59, 16)
    verde = (79, 102, 35)
    verde_claro = (233, 240, 230)
    tinta = (47, 56, 23)
    tenue = (116, 130, 116)
    linea = (227, 234, 227)
    tarjeta = np.full((alto, ancho, 3), (244, 246, 243), dtype=np.uint8)
    _rectangulo_redondeado(tarjeta, (28, 28), (872, 1172), (255, 255, 255), radio=26)
    _rectangulo_redondeado(tarjeta, (52, 50), (100, 98), verde, radio=12)
    _texto_tarjeta(tarjeta, "E", (69, 83), escala=0.62, color=(255, 255, 255), grosor=2)
    _texto_tarjeta(tarjeta, "ESCALA", (114, 68), escala=0.63, color=verde_oscuro, grosor=2)
    _texto_tarjeta(tarjeta, "REPORTE DE ANÁLISIS", (114, 91), escala=0.34, color=tenue)
    detalle = registro.detalle
    tejido = {"exterior": "Exterior", "cascara": "Cáscara", "pulpa": "Pulpa"}.get(
        detalle.tipo_tejido if detalle else "", "Fruto"
    )
    _texto_tarjeta(
        tarjeta,
        f"{registro.tipo_fruto.capitalize()} | {tejido}",
        (52, 132),
        escala=0.55,
        color=tinta,
        grosor=2,
    )
    _rectangulo_redondeado(tarjeta, (52, 145), (848, 179), verde_claro, radio=12)
    _texto_tarjeta(tarjeta, f"MUESTRA  {registro.etiqueta or 'Sin etiqueta'}", (68, 168), escala=0.43, color=verde_oscuro, grosor=1)

    _rectangulo_redondeado(tarjeta, (52, 195), (848, 322), verde_claro, radio=18)
    _texto_tarjeta(tarjeta, "PORCENTAJE DE DAÑO", (76, 230), escala=0.4, color=tenue)
    _texto_tarjeta(
        tarjeta,
        f"{float(registro.porcentaje_danio):.2f}%",
        (74, 296),
        escala=1.38,
        color=verde,
        grosor=3,
    )
    if detalle:
        _rectangulo_redondeado(tarjeta, (568, 237), (822, 286), (255, 255, 255), radio=20)
        _texto_tarjeta(
            tarjeta,
            f"GRADO {clasificar_grado(float(registro.porcentaje_danio), registro.tipo_fruto)}",
            (588, 268),
            escala=0.38,
            color=verde_oscuro,
            ancho_maximo=215,
        )

    _texto_tarjeta(tarjeta, "DAÑO Y CONTORNO", (52, 367), escala=0.57, color=verde_oscuro, grosor=2)
    _texto_tarjeta(tarjeta, "Daño en rojo  |  Contorno en verde", (52, 389), escala=0.38, color=tenue)
    if not imagenes_resaltadas:
        raise HTTPException(502, "El análisis no tiene fotografías para compartir.")
    cantidad_vistas = min(len(imagenes_resaltadas), 2)
    alto_panel = 350
    ancho_panel = 796 if cantidad_vistas == 1 else 388
    alto_imagen = 285 if cantidad_vistas == 1 else 270
    inicio_imagenes = 402
    for indice, resaltada in enumerate(imagenes_resaltadas[:2]):
        x = 52 + indice * 408 if cantidad_vistas == 2 else 52
        y = inicio_imagenes
        _rectangulo_redondeado(tarjeta, (x, y), (x + ancho_panel, y + alto_panel), (255, 255, 255), radio=16, grosor=1)
        _rectangulo_redondeado(tarjeta, (x + 16, y + 12), (x + 124, y + 38), verde_claro, radio=13)
        _texto_tarjeta(tarjeta, f"VISTA {indice + 1}", (x + 29, y + 30), escala=0.34, color=verde_oscuro, grosor=1)
        ancho_imagen = ancho_panel - 32
        posicion_imagen = (x + 16, y + 48)
        _pegar_imagen_redondeada(tarjeta, resaltada, posicion_imagen, (ancho_imagen, alto_imagen), radio=14)
        _rectangulo_redondeado(
            tarjeta,
            (posicion_imagen[0], posicion_imagen[1]),
            (posicion_imagen[0] + ancho_imagen, posicion_imagen[1] + alto_imagen),
            linea,
            radio=14,
            grosor=1,
        )

    inicio_datos = inicio_imagenes + alto_panel + 36
    _texto_tarjeta(tarjeta, "DATOS DEL ANÁLISIS", (52, inicio_datos), escala=0.52, color=verde_oscuro, grosor=2)
    fecha = registro.fecha.astimezone().strftime("%d/%m/%Y %H:%M")
    campos = [
        ("Muestra", registro.etiqueta or "Sin etiqueta"),
        ("Tratamiento", registro.tratamiento.nombre if registro.tratamiento else "Sin especificar"),
        ("Temperatura", f"{registro.temperatura_c} °C" if registro.temperatura_c is not None else "Sin especificar"),
        ("Almacenamiento", f"{registro.dias_almacenamiento} días" if registro.dias_almacenamiento is not None else "Sin especificar"),
        ("Fecha", fecha),
        ("Metodo", detalle.metodo.upper() if detalle else "No especificado"),
    ]
    if detalle and detalle.calibracion_disponible:
        campos.extend([
            ("Área total", f"{detalle.area_total_cm2} cm²"),
            ("Área dañada", f"{detalle.area_danio_cm2} cm²"),
            ("Tamaño", f"{detalle.tamano_ancho_cm} × {detalle.tamano_alto_cm} cm"),
        ])
    else:
        campos.extend([
            ("Área total", f"{detalle.area_total_px if detalle else 0} px"),
            ("Área dañada", f"{detalle.area_danio_px if detalle else 0} px"),
        ])

    y_dato = inicio_datos + 20
    for indice, (etiqueta, valor) in enumerate(campos):
        columna = indice % 2
        fila = indice // 2
        x = 52 + columna * 408
        y = y_dato + fila * 46
        _rectangulo_redondeado(tarjeta, (x, y), (x + 392, y + 40), (248, 250, 248), radio=9)
        _rectangulo_redondeado(tarjeta, (x, y), (x + 3, y + 40), linea, radio=2)
        _texto_tarjeta(tarjeta, etiqueta.upper(), (x + 12, y + 14), escala=0.29, color=tenue)
        _texto_tarjeta(tarjeta, str(valor), (x + 12, y + 32), escala=0.39, color=tinta, ancho_maximo=365)

    y_extra = y_dato + ((len(campos) + 1) // 2) * 46 + 18
    if registro.comentario_tratamiento:
        _texto_tarjeta(tarjeta, f"COMENTARIO: {registro.comentario_tratamiento}", (56, y_extra), escala=0.34, color=tenue)
        y_extra += 22
    if registro.resultados:
        _texto_tarjeta(tarjeta, f"RESULTADO: {registro.resultados}", (56, y_extra), escala=0.34, color=tenue)
    _texto_tarjeta(tarjeta, "ESCALA  |  Evaluación de calidad de frutos", (56, 1150), escala=0.32, color=tenue)
    correcto, jpg = cv2.imencode(".jpg", tarjeta, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not correcto:
        raise HTTPException(500, "No se pudo generar la tarjeta de análisis.")
    return jpg.tobytes()


def _decodificar_mascara_storage(contenido: bytes) -> np.ndarray:
    imagen = cv2.imdecode(np.frombuffer(contenido, np.uint8), cv2.IMREAD_UNCHANGED)
    if imagen is None:
        raise HTTPException(502, "No se pudo leer una máscara privada del análisis.")
    if imagen.ndim == 2:
        gris = imagen
    else:
        gris = cv2.cvtColor(imagen[:, :, :3], cv2.COLOR_BGR2GRAY)
        if imagen.shape[2] == 4:
            gris[imagen[:, :, 3] <= 127] = 0
    return cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY)[1]


def _validar_resultado(
    contenido: str,
    fruto: str,
    tipo_tejido: str,
    archivos: list[tuple[bytes, str]],
) -> tuple[dict, list[dict]]:
    if len(contenido.encode("utf-8")) > MAX_JSON_BYTES:
        raise HTTPException(413, "El resultado del análisis supera el tamaño permitido.")
    try:
        resultado = json.loads(contenido)
    except json.JSONDecodeError as error:
        raise HTTPException(400, "El resultado del análisis no es JSON válido.") from error
    if not isinstance(resultado, dict):
        raise HTTPException(422, "El resultado del análisis tiene una estructura inválida.")
    if fruto not in {"jitomate", "aguacate"} or tipo_tejido not in TEJIDOS:
        raise HTTPException(400, "El tipo de fruto o tejido no es válido.")
    if (fruto == "jitomate" and tipo_tejido != "exterior") or (
        fruto == "aguacate" and tipo_tejido == "exterior"
    ):
        raise HTTPException(400, "El tipo de tejido no corresponde al fruto seleccionado.")

    cantidad_esperada = 1 if fruto == "aguacate" and tipo_tejido == "pulpa" else 2
    if len(archivos) != cantidad_esperada:
        raise HTTPException(400, f"Este análisis requiere exactamente {cantidad_esperada} fotografía(s).")
    if resultado.get("frutoAnalizado", resultado.get("fruto")) != fruto:
        raise HTTPException(422, "El fruto del resultado no coincide con las fotografías.")
    if resultado.get("tipoTejido", resultado.get("tipo_tejido")) != tipo_tejido:
        raise HTTPException(422, "El tejido del resultado no coincide con la selección.")

    vistas_json = resultado.get("vistas")
    if not isinstance(vistas_json, list) or len(vistas_json) != cantidad_esperada:
        raise HTTPException(422, "El resultado no contiene las vistas esperadas.")
    contadas = resultado.get("vistas_contadas")
    if not isinstance(contadas, list) or not contadas or any(
        isinstance(indice, bool) or not isinstance(indice, int) or indice < 0 or indice >= len(vistas_json)
        for indice in contadas
    ) or len(set(contadas)) != len(contadas):
        raise HTTPException(422, "El resultado indica vistas contadas inválidas.")

    vistas: list[dict] = []
    total_px = danio_px = 0
    for orden, (vista, (original, mime)) in enumerate(zip(vistas_json, archivos)):
        if not isinstance(vista, dict):
            raise HTTPException(422, "Una vista del resultado tiene una estructura inválida.")
        fruto_bytes, mascara_fruto = _decodificar_png(vista.get("mascara_fruto"), "mascara_fruto")
        _, mascara_danio = _decodificar_png(vista.get("mascara_danio"), "mascara_danio")
        _, resaltada = _decodificar_png(vista.get("imagen_resaltada"), "imagen_resaltada")
        if mascara_fruto.shape != mascara_danio.shape or mascara_fruto.shape != resaltada.shape:
            raise HTTPException(422, "Las máscaras y la imagen resaltada deben tener las mismas dimensiones.")
        area_total = int(cv2.countNonZero(mascara_fruto))
        danio_recortado = cv2.bitwise_and(mascara_danio, mascara_fruto)
        area_danio = int(cv2.countNonZero(danio_recortado))
        if area_total <= 0:
            raise HTTPException(422, "La máscara del fruto está vacía.")
        if area_total != int(_numero(vista, "area_total_px", minimo=1)):
            raise HTTPException(422, "El área total no coincide con la máscara del fruto.")
        if area_danio != int(_numero(vista, "area_danio_px")):
            raise HTTPException(422, "El área dañada no coincide con la máscara editada.")
        alto, ancho = mascara_fruto.shape[:2]
        if ancho != int(_numero(vista, "ancho_px", minimo=1)) or alto != int(_numero(vista, "alto_px", minimo=1)):
            raise HTTPException(422, "Las dimensiones de la vista no coinciden con sus máscaras.")
        ancho_fruto = vista.get("ancho_fruto_px")
        alto_fruto = vista.get("alto_fruto_px")
        if (
            isinstance(ancho_fruto, bool) or not isinstance(ancho_fruto, int) or ancho_fruto <= 0 or ancho_fruto > ancho
            or isinstance(alto_fruto, bool) or not isinstance(alto_fruto, int) or alto_fruto <= 0 or alto_fruto > alto
        ):
            raise HTTPException(422, "Las dimensiones del fruto no son válidas.")
        escala = _numero(vista, "escala_imagen", minimo=0.0000001)
        cm_por_px = vista.get("cm_por_px")
        if cm_por_px is not None:
            cm_por_px = _numero(vista, "cm_por_px", minimo=0.0000001)
        _, danio_png = cv2.imencode(".png", danio_recortado)
        total_px += area_total if orden in contadas else 0
        danio_px += area_danio if orden in contadas else 0
        vistas.append({
            "orden": orden,
            "contada": orden in contadas,
            "original": original,
            "mime": mime,
            "resaltada": _imagen_resaltada(original, mascara_fruto, danio_recortado),
            "mascara_fruto": fruto_bytes,
            "mascara_danio": danio_png.tobytes(),
            "area_total_px": area_total,
            "area_danio_px": area_danio,
            "ancho_px": ancho,
            "alto_px": alto,
            "ancho_fruto_px": vista["ancho_fruto_px"],
            "alto_fruto_px": vista["alto_fruto_px"],
            "escala_imagen": escala,
            "cm_por_px": cm_por_px,
        })

    if total_px <= 0:
        raise HTTPException(422, "El área total del análisis debe ser mayor que cero.")
    porcentajes_vista = [
        vistas[indice]["area_danio_px"] / vistas[indice]["area_total_px"] * 100
        for indice in contadas
    ]
    porcentaje = math.floor(sum(porcentajes_vista) / len(porcentajes_vista) * 100 + 0.5) / 100
    if abs(porcentaje - _numero(resultado, "porcentaje")) > 0.01:
        raise HTTPException(422, "El porcentaje no coincide con las máscaras del resultado.")
    # El grado (y el nivel interno) los calcula siempre el servidor con clasificacion.py:
    # no se confía en lo que mande el cliente, aunque venga de una versión anterior de la app.
    calibrada = resultado.get("calibracion_disponible")
    if not isinstance(calibrada, bool):
        raise HTTPException(422, "El indicador de calibración debe ser booleano.")
    calibracion_cm = resultado.get("calibracion_cm")
    calibracion_px = resultado.get("calibracion_px")
    if calibrada:
        if calibracion_cm is not None or calibracion_px is not None:
            if calibracion_cm is None or calibracion_px is None:
                raise HTTPException(422, "Faltan los dos valores de la calibración.")
            _numero(resultado, "calibracion_cm", minimo=0.0001)
            _numero(resultado, "calibracion_px", minimo=0.01)
        else:
            if any(vistas[indice]["cm_por_px"] is None for indice in contadas):
                raise HTTPException(422, "Falta calibrar una o más vistas del análisis.")
        for campo in ("area_total_cm2", "area_danio_cm2", "tamano_ancho_cm", "tamano_alto_cm"):
            _numero(resultado, campo, minimo=0)
    elif any(
        resultado.get(campo) is not None
        for campo in ("calibracion_cm", "calibracion_px", "area_total_cm2", "area_danio_cm2")
    ):
        raise HTTPException(422, "El resultado sin calibración no debe incluir medidas físicas.")
    for vista in vistas:
        if vista["cm_por_px"] is None and calibrada and calibracion_cm is not None and calibracion_px is not None:
            vista["cm_por_px"] = calibracion_cm / (calibracion_px * vista["escala_imagen"])
    if resultado.get("metodo") not in {"opencv", "yolo-seg"}:
        raise HTTPException(422, "El método de análisis no es válido.")
    resultado["porcentaje"] = porcentaje
    resultado["grado"] = clasificar_grado(porcentaje, fruto)
    resultado["nivel"] = clasificar_nivel(porcentaje, fruto)
    resultado["area_total_px"] = total_px
    resultado["area_danio_px"] = danio_px
    resultado["vistas_contadas"] = contadas
    return resultado, vistas


async def _leer_archivos(archivos: list[UploadFile]) -> list[tuple[bytes, str]]:
    leidos: list[tuple[bytes, str]] = []
    for archivo in archivos:
        extension = PurePath(archivo.filename or "").suffix.lower()
        mime = MIMES.get(extension)
        if mime is None or archivo.content_type not in (mime, "application/octet-stream"):
            raise HTTPException(400, "Formato no válido. Usa imágenes JPG, PNG o WEBP.")
        contenido = await archivo.read(MAX_BYTES + 1)
        if len(contenido) > MAX_BYTES:
            raise HTTPException(413, "Cada imagen debe tener un tamaño máximo de 10 MB.")
        if mime == "image/jpeg" and not contenido.startswith(b"\xff\xd8"):
            raise HTTPException(400, "La extensión de la imagen no coincide con su formato.")
        if mime == "image/png" and not contenido.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(400, "La extensión de la imagen no coincide con su formato.")
        if mime == "image/webp" and not (
            contenido.startswith(b"RIFF") and contenido[8:12] == b"WEBP"
        ):
            raise HTTPException(400, "La extensión de la imagen no coincide con su formato.")
        imagen = cv2.imdecode(np.frombuffer(contenido, np.uint8), cv2.IMREAD_COLOR)
        if imagen is None:
            raise HTTPException(400, "No se pudo decodificar una de las fotografías.")
        if imagen.shape[0] * imagen.shape[1] > MAX_PIXELES:
            raise HTTPException(413, "La resolución de cada fotografía debe ser menor a 20 megapíxeles.")
        leidos.append((contenido, mime))
    return leidos


def _ruta_vista(usuario_id: int, operacion_id: str, orden: int, nombre: str, mime: str) -> str:
    extension = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[mime]
    return f"{usuario_id}/{operacion_id}/vista-{orden + 1}/{nombre}.{extension}"


async def _subir_vistas(usuario_id: int, vistas: list[dict]) -> tuple[list[dict], list[str]]:
    operacion_id = uuid.uuid4().hex
    filas: list[dict] = []
    cargadas: list[str] = []
    try:
        for vista in vistas:
            orden = vista["orden"]
            rutas = {
                "original_path": _ruta_vista(usuario_id, operacion_id, orden, "original", vista["mime"]),
                "resaltada_path": _ruta_vista(usuario_id, operacion_id, orden, "resaltada", "image/png"),
                "mascara_fruto_path": _ruta_vista(usuario_id, operacion_id, orden, "fruto", "image/png"),
                "mascara_danio_path": _ruta_vista(usuario_id, operacion_id, orden, "danio", "image/png"),
            }
            contenido_por_ruta = (
                (rutas["original_path"], vista["original"], vista["mime"]),
                (rutas["resaltada_path"], vista["resaltada"], "image/png"),
                (rutas["mascara_fruto_path"], vista["mascara_fruto"], "image/png"),
                (rutas["mascara_danio_path"], vista["mascara_danio"], "image/png"),
                (
                    _ruta_calibracion(rutas["original_path"]),
                    _codificar_calibracion(vista["cm_por_px"]),
                    "image/png",
                ),
            )
            for ruta, contenido, mime in contenido_por_ruta:
                await run_in_threadpool(subir_objeto, ruta, contenido, mime)
                cargadas.append(ruta)
            filas.append({**rutas, **{clave: valor for clave, valor in vista.items() if clave in {
                "orden", "contada", "area_total_px", "area_danio_px", "ancho_px", "alto_px",
                "ancho_fruto_px", "alto_fruto_px", "escala_imagen",
            }}})
    except Exception:
        if cargadas:
            try:
                await run_in_threadpool(eliminar_objetos, cargadas)
            except HTTPException:
                log.error("No se pudieron limpiar objetos tras un error de carga.")
        raise
    return filas, cargadas


def _valor_decimal(resultado: dict, clave: str):
    valor = resultado.get(clave)
    if valor is None:
        return None
    numero = _numero(resultado, clave)
    return round(numero, 4 if clave == "calibracion_cm" else 2)


def _guardar_detalle(db: Session, registro: Analisis, resultado: dict, vistas: list[dict]) -> None:
    detalle = AnalisisDetalle(
        analisis_id=registro.id,
        tipo_tejido=resultado["tipoTejido"],
        grado=resultado["grado"],
        area_total_px=resultado["area_total_px"],
        area_danio_px=resultado["area_danio_px"],
        area_total_cm2=_valor_decimal(resultado, "area_total_cm2"),
        area_danio_cm2=_valor_decimal(resultado, "area_danio_cm2"),
        tamano_ancho_cm=_valor_decimal(resultado, "tamano_ancho_cm"),
        tamano_alto_cm=_valor_decimal(resultado, "tamano_alto_cm"),
        calibracion_disponible=resultado.get("calibracion_disponible") is True,
        calibracion_cm=_valor_decimal(resultado, "calibracion_cm"),
        calibracion_px=_valor_decimal(resultado, "calibracion_px"),
        metodo=resultado.get("metodo", "opencv"),
        posible_duplicado=resultado.get("posible_duplicado") is True,
        vistas_contadas=resultado["vistas_contadas"],
    )
    db.add(detalle)
    db.add_all(AnalisisVista(analisis_id=registro.id, **vista) for vista in vistas)


def _rutas_objetos(registro: Analisis) -> list[str]:
    return [
        ruta
        for vista in registro.vistas
        for ruta in (
            vista.original_path,
            vista.resaltada_path,
            vista.mascara_fruto_path,
            vista.mascara_danio_path,
            _ruta_calibracion(vista.original_path),
        )
    ]


def _ruta_calibracion(original_path: str) -> str:
    return f"{original_path.rsplit('/', 1)[0]}/calibracion.png"


def _codificar_calibracion(cm_por_px: float | None) -> bytes:
    datos = (
        b"\x01" + struct.pack(">d", cm_por_px)
        if cm_por_px is not None else b"\x00" + bytes(8)
    )
    correcto, png = cv2.imencode(
        ".png", np.frombuffer(datos, dtype=np.uint8).reshape(1, 9)
    )
    if not correcto:
        raise HTTPException(500, "No se pudo preparar la calibración para Storage.")
    return png.tobytes()


def _decodificar_calibracion(contenido: bytes) -> float | None:
    imagen = cv2.imdecode(np.frombuffer(contenido, np.uint8), cv2.IMREAD_UNCHANGED)
    if imagen is None or imagen.shape != (1, 9) or imagen.dtype != np.uint8:
        raise HTTPException(502, "Los datos de calibración guardados tienen un formato inválido.")
    datos = imagen.tobytes()
    if datos[0] == 0 and datos[1:] == bytes(8):
        return None
    if datos[0] != 1:
        raise HTTPException(502, "Los datos de calibración guardados tienen un formato inválido.")
    valor = struct.unpack(">d", datos[1:])[0]
    if not math.isfinite(valor) or valor <= 0:
        raise HTTPException(502, "La escala física guardada no es válida.")
    return valor


async def _serializar(
    registro: Analisis,
    usuario_id: int,
    *,
    incluir_imagenes: bool = True,
    miniatura: str | None = None,
) -> dict:
    detalle = registro.detalle
    vistas = []
    if incluir_imagenes:
        for vista in sorted(registro.vistas, key=lambda item: item.orden):
            original_bytes = await run_in_threadpool(
                obtener_objeto_opcional, vista.original_path
            )
            mascara_fruto_bytes = await run_in_threadpool(
                obtener_objeto_opcional, vista.mascara_fruto_path
            )
            mascara_danio_bytes = await run_in_threadpool(
                obtener_objeto_opcional, vista.mascara_danio_path
            )
            if original_bytes is None or mascara_fruto_bytes is None or mascara_danio_bytes is None:
                raise HTTPException(502, "Faltan la fotografía original o máscaras privadas del análisis.")
            mascara_fruto = _decodificar_mascara_storage(mascara_fruto_bytes)
            mascara_danio = _decodificar_mascara_storage(mascara_danio_bytes)
            if mascara_fruto.shape != mascara_danio.shape:
                raise HTTPException(502, "Las máscaras privadas del análisis tienen dimensiones distintas.")
            danio_recortado = cv2.bitwise_and(mascara_danio, mascara_fruto)
            resaltada_bytes = _imagen_resaltada(original_bytes, mascara_fruto, danio_recortado)
            calibracion_bytes = await run_in_threadpool(
                obtener_objeto_opcional, _ruta_calibracion(vista.original_path)
            )
            cm_por_px = None
            if calibracion_bytes is not None:
                cm_por_px = _decodificar_calibracion(calibracion_bytes)
            elif (
                detalle is not None
                and detalle.calibracion_disponible
                and detalle.calibracion_cm is not None
                and detalle.calibracion_px is not None
            ):
                cm_por_px = float(detalle.calibracion_cm) / (
                    float(detalle.calibracion_px) * float(vista.escala_imagen)
                )
            vistas.append({
                "porcentaje": round(vista.area_danio_px / vista.area_total_px * 100, 2),
                "area_total_px": vista.area_total_px,
                "area_danio_px": vista.area_danio_px,
                "ancho_px": vista.ancho_px,
                "alto_px": vista.alto_px,
                "ancho_fruto_px": vista.ancho_fruto_px,
                "alto_fruto_px": vista.alto_fruto_px,
                "escala_imagen": float(vista.escala_imagen),
                "cm_por_px": cm_por_px,
                "imagen": await run_in_threadpool(crear_url_firmada, vista.original_path),
                "imagen_resaltada": (
                    "data:image/png;base64,"
                    + base64.b64encode(resaltada_bytes).decode("ascii")
                ),
                "mascara_fruto": await run_in_threadpool(crear_url_firmada, vista.mascara_fruto_path),
                "mascara_danio": await run_in_threadpool(crear_url_firmada, vista.mascara_danio_path),
            })
    resultado = None
    if detalle is not None and incluir_imagenes:
        resultado = {
            "porcentaje": float(registro.porcentaje_danio),
            "grado": clasificar_grado(float(registro.porcentaje_danio), registro.tipo_fruto),
            "nivel": registro.nivel,
            "imagen_resaltada": vistas[0]["imagen_resaltada"] if vistas else "",
            "metodo": detalle.metodo,
            "area_total_px": detalle.area_total_px,
            "area_danio_px": detalle.area_danio_px,
            "area_total_cm2": float(detalle.area_total_cm2) if detalle.area_total_cm2 is not None else None,
            "area_danio_cm2": float(detalle.area_danio_cm2) if detalle.area_danio_cm2 is not None else None,
            "tamano_ancho_cm": float(detalle.tamano_ancho_cm) if detalle.tamano_ancho_cm is not None else None,
            "tamano_alto_cm": float(detalle.tamano_alto_cm) if detalle.tamano_alto_cm is not None else None,
            "calibracion_disponible": detalle.calibracion_disponible,
            "calibracion_cm": float(detalle.calibracion_cm) if detalle.calibracion_cm is not None else None,
            "calibracion_px": float(detalle.calibracion_px) if detalle.calibracion_px is not None else None,
            "posible_duplicado": detalle.posible_duplicado,
            "vistas_contadas": detalle.vistas_contadas,
            "vistas": vistas,
            "frutoAnalizado": registro.tipo_fruto,
            "tipoTejido": detalle.tipo_tejido,
            "fruto": registro.tipo_fruto,
            "fecha": registro.fecha.isoformat(),
        }
    fecha = registro.fecha.astimezone(timezone.utc)
    return {
        "id": f"DB-{registro.id}",
        "serverId": registro.id,
        "ownerId": usuario_id,
        "fruto": registro.tipo_fruto,
        "porcentaje": float(registro.porcentaje_danio),
        "tratamientoId": registro.tratamiento_id,
        "tratamientoNombre": registro.tratamiento.nombre if registro.tratamiento else None,
        "temperaturaC": float(registro.temperatura_c) if registro.temperatura_c is not None else None,
        "diasAlmacenamiento": registro.dias_almacenamiento,
        "etiqueta": registro.etiqueta,
        "comentarioTratamiento": registro.comentario_tratamiento,
        "resultados": registro.resultados,
        "resultadosActualizadosEn": (
            registro.resultados_actualizado_en.isoformat() if registro.resultados_actualizado_en else None
        ),
        "nivel": registro.nivel,
        # Se recalcula desde el porcentaje: los análisis antiguos guardados con otra escala salen bien
        "grado": clasificar_grado(float(registro.porcentaje_danio), registro.tipo_fruto),
        "tipoTejido": detalle.tipo_tejido if detalle else None,
        "fecha": registro.fecha.isoformat(),
        "fechaMs": int(fecha.timestamp() * 1000),
        # En la lista no se cargan las vistas: solo llega el enlace de la primera foto, para la miniatura
        "imagen": vistas[0]["imagen"] if vistas else miniatura,
        "imagenResaltada": vistas[0]["imagen_resaltada"] if vistas else None,
        "fotos": [vista["imagen"] for vista in vistas],
        "metodo": detalle.metodo if detalle else None,
        "areaTotalCm2": float(detalle.area_total_cm2) if detalle and detalle.area_total_cm2 is not None else None,
        "areaDanioCm2": float(detalle.area_danio_cm2) if detalle and detalle.area_danio_cm2 is not None else None,
        "tamanoAnchoCm": float(detalle.tamano_ancho_cm) if detalle and detalle.tamano_ancho_cm is not None else None,
        "tamanoAltoCm": float(detalle.tamano_alto_cm) if detalle and detalle.tamano_alto_cm is not None else None,
        "calibracionDisponible": detalle.calibracion_disponible if detalle else False,
        "resultadoCompleto": resultado,
    }


async def _persistir(
    *,
    db: Session,
    usuario: Usuario,
    fruto: str,
    tipo_tejido: str,
    archivos: list[UploadFile],
    resultado_json: str,
    tratamiento_id: int,
    temperatura_c: float,
    dias_almacenamiento: int,
    textos: dict[str, str | None] | None = None,
    registro_id: int | None = None,
) -> dict:
    # Solo se actualizan los textos que llegaron en el formulario: un cliente que no los
    # envía (versión anterior del frontend) no borra la etiqueta ni los comentarios guardados
    textos = textos or {}
    tratamiento = db.get(Tratamiento, tratamiento_id)
    if tratamiento is None:
        raise HTTPException(422, "Selecciona un tratamiento válido.")
    archivos_leidos = await _leer_archivos(archivos)
    resultado, vistas_datos = _validar_resultado(
        resultado_json, fruto, tipo_tejido, archivos_leidos
    )
    if registro_id is not None:
        registro = db.scalar(
            select(Analisis)
            .where(Analisis.id == registro_id, Analisis.usuario_id == usuario.id)
            .options(
                selectinload(Analisis.detalle),
                selectinload(Analisis.vistas),
                selectinload(Analisis.tratamiento),
            )
        )
        if registro is None:
            raise HTTPException(404, "El análisis no existe.")
        rutas_antiguas = _rutas_objetos(registro)
    else:
        registro = None
        rutas_antiguas = []

    vistas_guardadas, rutas_nuevas = await _subir_vistas(usuario.id, vistas_datos)
    try:
        if registro is None:
            registro = Analisis(
                usuario_id=usuario.id,
                tratamiento_id=tratamiento.id,
                temperatura_c=temperatura_c,
                dias_almacenamiento=dias_almacenamiento,
                tipo_fruto=fruto,
                porcentaje_danio=resultado["porcentaje"],
                nivel=resultado["nivel"],
                **textos,
            )
            db.add(registro)
            db.flush()
        else:
            registro.tipo_fruto = fruto
            registro.tratamiento_id = tratamiento.id
            registro.temperatura_c = temperatura_c
            registro.dias_almacenamiento = dias_almacenamiento
            registro.porcentaje_danio = resultado["porcentaje"]
            registro.nivel = resultado["nivel"]
            for campo, valor in textos.items():
                setattr(registro, campo, valor)
            db.query(AnalisisVista).filter(AnalisisVista.analisis_id == registro.id).delete()
            db.query(AnalisisDetalle).filter(AnalisisDetalle.analisis_id == registro.id).delete()
            db.flush()
            db.expire(registro, ["detalle", "vistas"])
        _guardar_detalle(db, registro, resultado, vistas_guardadas)
        db.commit()
        db.refresh(registro)
    except Exception:
        db.rollback()
        try:
            await run_in_threadpool(eliminar_objetos, rutas_nuevas)
        except HTTPException:
            log.error("No se pudieron limpiar objetos tras cancelar el guardado.")
        raise

    if rutas_antiguas:
        try:
            await run_in_threadpool(eliminar_objetos, rutas_antiguas)
        except HTTPException:
            log.error("El análisis se actualizó, pero no se pudieron limpiar imágenes anteriores.")
    registro = db.scalar(
        select(Analisis)
        .where(Analisis.id == registro.id)
        .options(
            selectinload(Analisis.detalle),
            selectinload(Analisis.vistas),
            selectinload(Analisis.tratamiento),
        )
    )
    return await _serializar(registro, usuario.id)


async def _persistir_desde_formulario(
    request: Request,
    *,
    db: Session,
    usuario: Usuario,
    registro_id: int | None = None,
) -> dict:
    async with request.form(
        max_files=2,
        max_fields=6 + len(TEXTOS_OPCIONALES),
        max_part_size=MAX_JSON_BYTES,
    ) as formulario:
        campos: dict[str, str] = {}
        for nombre in (
            "fruto", "tipo_tejido", "resultado_json", "tratamiento_id",
            "temperatura_c", "dias_almacenamiento",
        ):
            valores = formulario.getlist(nombre)
            if len(valores) != 1 or not isinstance(valores[0], str):
                raise HTTPException(400, f"El campo '{nombre}' falta o está repetido.")
            campos[nombre] = valores[0]

        try:
            tratamiento_id = int(campos["tratamiento_id"])
            temperatura_c = float(campos["temperatura_c"])
            dias_almacenamiento = int(campos["dias_almacenamiento"])
        except ValueError as error:
            raise HTTPException(422, "Tratamiento, temperatura y días de almacenamiento deben ser válidos.") from error
        if tratamiento_id <= 0:
            raise HTTPException(422, "Selecciona un tratamiento válido.")
        if not math.isfinite(temperatura_c) or temperatura_c < -273.15 or temperatura_c > 9999.99:
            raise HTTPException(422, "La temperatura debe estar entre -273.15 °C y 9999.99 °C.")
        if dias_almacenamiento < 0 or dias_almacenamiento > 2_147_483_647:
            raise HTTPException(422, "Los días de almacenamiento deben ser un entero no negativo.")

        textos: dict[str, str | None] = {}
        for nombre, maximo in TEXTOS_OPCIONALES.items():
            valores = formulario.getlist(nombre)
            if not valores:
                continue
            if len(valores) != 1 or not isinstance(valores[0], str):
                raise HTTPException(400, f"El campo '{nombre}' está repetido o no es texto.")
            texto = valores[0].strip()
            if len(texto) > maximo:
                raise HTTPException(422, f"El campo '{nombre}' admite como máximo {maximo} caracteres.")
            textos[nombre] = texto or None

        archivos = formulario.getlist("imagenes")
        if any(not isinstance(archivo, UploadFile) for archivo in archivos):
            raise HTTPException(400, "Cada archivo debe enviarse en el campo 'imagenes'.")

        return await _persistir(
            db=db,
            usuario=usuario,
            fruto=campos["fruto"],
            tipo_tejido=campos["tipo_tejido"],
            archivos=archivos,
            resultado_json=campos["resultado_json"],
            tratamiento_id=tratamiento_id,
            temperatura_c=temperatura_c,
            dias_almacenamiento=dias_almacenamiento,
            textos=textos,
            registro_id=registro_id,
        )


@router.get("", summary="Historial remoto del usuario actual")
async def listar_analisis(
    pagina: int = Query(default=1, ge=1),
    por_pagina: int = Query(default=20, ge=1, le=100),
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    total = db.query(Analisis).filter(Analisis.usuario_id == usuario.id).count()
    registros = db.scalars(
        select(Analisis)
        .where(Analisis.usuario_id == usuario.id)
        .order_by(Analisis.fecha.desc(), Analisis.id.desc())
        .offset((pagina - 1) * por_pagina)
        .limit(por_pagina)
        .options(
            selectinload(Analisis.detalle),
            selectinload(Analisis.vistas),
            selectinload(Analisis.tratamiento),
        )
    ).all()
    # Un solo lote de enlaces para toda la página; si Storage falla, la lista sale sin miniaturas
    primeras = {}
    for registro in registros:
        vistas = sorted(registro.vistas, key=lambda item: item.orden)
        if vistas and vistas[0].original_path:
            primeras[registro.id] = vistas[0].original_path
    try:
        enlaces = await run_in_threadpool(crear_urls_firmadas, list(primeras.values()), 3600)
    except HTTPException:
        log.warning("No se pudieron crear los enlaces de las miniaturas del historial.")
        enlaces = {}
    return {
        "elementos": [
            await _serializar(
                registro, usuario.id, incluir_imagenes=False,
                miniatura=enlaces.get(primeras.get(registro.id, "")),
            )
            for registro in registros
        ],
        "total": total,
        "pagina": pagina,
    }


@router.get("/{analisis_id}", summary="Consultar un análisis propio")
async def obtener_analisis(
    analisis_id: int,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    registro = db.scalar(
        select(Analisis)
        .where(Analisis.id == analisis_id, Analisis.usuario_id == usuario.id)
        .options(
            selectinload(Analisis.detalle),
            selectinload(Analisis.vistas),
            selectinload(Analisis.tratamiento),
        )
    )
    if registro is None:
        raise HTTPException(404, "El análisis no existe.")
    return await _serializar(registro, usuario.id)


@router.get(
    "/{analisis_id}/compartir",
    summary="Generar tarjeta JPG para compartir un análisis propio",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}, "description": "Tarjeta JPG 3:4"}},
)
async def compartir_analisis(
    analisis_id: int,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    registro = db.scalar(
        select(Analisis)
        .where(Analisis.id == analisis_id, Analisis.usuario_id == usuario.id)
        .options(
            selectinload(Analisis.detalle),
            selectinload(Analisis.vistas),
            selectinload(Analisis.tratamiento),
        )
    )
    if registro is None:
        raise HTTPException(404, "El análisis no existe.")
    imagenes_resaltadas = []
    for vista in sorted(registro.vistas, key=lambda item: item.orden):
        original_bytes, mascara_fruto_bytes, mascara_danio_bytes = await asyncio.gather(
            run_in_threadpool(obtener_objeto_opcional, vista.original_path),
            run_in_threadpool(obtener_objeto_opcional, vista.mascara_fruto_path),
            run_in_threadpool(obtener_objeto_opcional, vista.mascara_danio_path),
        )
        if original_bytes is None or mascara_fruto_bytes is None or mascara_danio_bytes is None:
            raise HTTPException(502, "Faltan las fotografías o máscaras privadas del análisis.")
        mascara_fruto = _decodificar_mascara_storage(mascara_fruto_bytes)
        mascara_danio = _decodificar_mascara_storage(mascara_danio_bytes)
        if mascara_fruto.shape != mascara_danio.shape:
            raise HTTPException(502, "Las máscaras privadas del análisis tienen dimensiones distintas.")
        mascara_danio = cv2.bitwise_and(mascara_danio, mascara_fruto)
        resaltada_bytes = _imagen_resaltada(original_bytes, mascara_fruto, mascara_danio)
        resaltada = cv2.imdecode(np.frombuffer(resaltada_bytes, np.uint8), cv2.IMREAD_COLOR)
        if resaltada is None:
            raise HTTPException(502, "No se pudo reconstruir la imagen resaltada del análisis.")
        imagenes_resaltadas.append(resaltada)
    tarjeta = await run_in_threadpool(_generar_tarjeta_compartir, registro, imagenes_resaltadas)
    return Response(
        content=tarjeta,
        media_type="image/jpeg",
        headers={"Content-Disposition": f'attachment; filename="escala-analisis-{registro.id}.jpg"'},
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Guardar un análisis e imágenes privadas")
async def crear_analisis(
    request: Request,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    return await _persistir_desde_formulario(request, db=db, usuario=usuario)


@router.patch("/{analisis_id}", summary="Actualizar un análisis propio")
async def actualizar_analisis(
    analisis_id: int,
    request: Request,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    return await _persistir_desde_formulario(
        request,
        db=db,
        usuario=usuario,
        registro_id=analisis_id,
    )


class ResultadosEntrada(BaseModel):
    resultados: str = Field(default="", max_length=MAX_RESULTADOS)


@router.patch("/{analisis_id}/resultados", summary="Registrar los resultados obtenidos de un análisis propio")
def actualizar_resultados(
    analisis_id: int,
    entrada: ResultadosEntrada,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    """Guarda o borra (texto vacío) los resultados obtenidos tras el tratamiento.
    No toca las fotos ni el análisis, por eso no reenvía las imágenes."""
    registro = db.scalar(
        select(Analisis).where(Analisis.id == analisis_id, Analisis.usuario_id == usuario.id)
    )
    if registro is None:
        raise HTTPException(404, "El análisis no existe.")
    texto = entrada.resultados.strip()
    registro.resultados = texto or None
    registro.resultados_actualizado_en = datetime.now(timezone.utc) if texto else None
    db.commit()
    return {
        "resultados": registro.resultados,
        "resultadosActualizadosEn": (
            registro.resultados_actualizado_en.isoformat() if registro.resultados_actualizado_en else None
        ),
    }


@router.delete("/{analisis_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar un análisis propio")
async def eliminar_analisis(
    analisis_id: int,
    usuario: Usuario = Depends(get_usuario_actual),
    db: Session = Depends(get_db),
):
    registro = db.scalar(
        select(Analisis)
        .where(Analisis.id == analisis_id, Analisis.usuario_id == usuario.id)
        .options(selectinload(Analisis.vistas))
    )
    if registro is None:
        raise HTTPException(404, "El análisis no existe.")
    rutas = _rutas_objetos(registro)
    if rutas:
        await run_in_threadpool(verificar_configuracion)
    db.delete(registro)
    db.commit()
    await run_in_threadpool(eliminar_objetos, rutas)
