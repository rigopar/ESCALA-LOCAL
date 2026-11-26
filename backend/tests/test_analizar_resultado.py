"""Respuesta de POST /api/analizar con imágenes válidas (RF-10, RF-11, RF-12, RNF-02)."""
import base64
import json
import time

import cv2
import numpy as np

from analisis import _validar_resultado
from clasificacion import clasificar_grado, clasificar_nivel
from tests.conftest import COLOR_AGUACATE, COLOR_JITOMATE, a_bytes, archivo, enviar, foto_fruto


def _png(data_url: str) -> np.ndarray:
    assert data_url.startswith("data:image/png;base64,")
    crudo = base64.b64decode(data_url.split(",", 1)[1])
    imagen = cv2.imdecode(np.frombuffer(crudo, np.uint8), cv2.IMREAD_UNCHANGED)
    assert imagen is not None
    return imagen


def _jitomate(client, **kw):
    fotos = [archivo(foto_fruto(manchas=2, semilla=1)), archivo(foto_fruto(manchas=1, semilla=2))]
    return enviar(client, "jitomate", fotos, tipo_tejido="exterior", **kw)


def test_jitomate_dos_fotos_devuelve_resultado_completo(client):
    r = _jitomate(client)
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    for campo in ("fruto", "tipo_tejido", "porcentaje", "grado", "nivel", "area_total_px",
                  "area_danio_px", "vistas", "vistas_contadas", "imagen_resaltada", "metodo"):
        assert campo in cuerpo
    assert cuerpo["fruto"] == "jitomate"
    assert len(cuerpo["vistas"]) == 2
    assert cuerpo["vistas_contadas"] == [0, 1]
    assert 0 <= cuerpo["porcentaje"] <= 100
    assert cuerpo["metodo"] == "opencv"


def test_porcentaje_promedia_el_danio_de_las_dos_vistas(client):
    cuerpo = _jitomate(client).json()
    total = sum(v["area_total_px"] for v in cuerpo["vistas"])
    danio = sum(v["area_danio_px"] for v in cuerpo["vistas"])
    assert cuerpo["area_total_px"] == total
    assert cuerpo["area_danio_px"] == danio
    promedio = sum(v["area_danio_px"] / v["area_total_px"] * 100 for v in cuerpo["vistas"]) / 2
    assert abs(cuerpo["porcentaje"] - promedio) <= 0.01


def test_cada_vista_pesa_lo_mismo_aunque_las_mascaras_tengan_distinto_tamano(client):
    fotos = [
        archivo(a_bytes(foto_fruto(ancho=640, alto=800, manchas=3, semilla=1), ".png"), "grande.png"),
        archivo(a_bytes(foto_fruto(ancho=320, alto=400, manchas=0, semilla=2), ".png"), "pequena.png"),
    ]
    cuerpo = enviar(client, "jitomate", fotos, tipo_tejido="exterior").json()
    vistas = cuerpo["vistas"]
    promedio = sum(v["area_danio_px"] / v["area_total_px"] * 100 for v in vistas) / 2
    ponderado_por_area = cuerpo["area_danio_px"] / cuerpo["area_total_px"] * 100
    assert vistas[0]["area_total_px"] > vistas[1]["area_total_px"]
    assert abs(cuerpo["porcentaje"] - promedio) <= 0.01
    assert abs(cuerpo["porcentaje"] - ponderado_por_area) > 0.1


def test_guardar_resultado_acepta_el_promedio_de_porcentajes_por_vista(client):
    imagenes = [
        foto_fruto(ancho=640, alto=800, manchas=3, semilla=1),
        foto_fruto(ancho=320, alto=400, manchas=0, semilla=2),
    ]
    archivos = [a_bytes(imagen, ".png") for imagen in imagenes]
    cuerpo = enviar(
        client,
        "jitomate",
        [archivo(contenido, f"vista-{indice}.png") for indice, contenido in enumerate(archivos)],
        tipo_tejido="exterior",
    ).json()
    porcentajes_vista = [60, 0]
    for vista, porcentaje in zip(cuerpo["vistas"], porcentajes_vista):
        mascara_fruto = _png(vista["mascara_fruto"])
        pixeles_fruto = np.flatnonzero(mascara_fruto)
        cantidad_daniada = round(len(pixeles_fruto) * porcentaje / 100)
        mascara_danio = np.zeros_like(mascara_fruto)
        mascara_danio.flat[pixeles_fruto[:cantidad_daniada]] = 255
        _, png = cv2.imencode(".png", mascara_danio)
        vista["mascara_danio"] = "data:image/png;base64," + base64.b64encode(png).decode()
        vista["area_danio_px"] = cantidad_daniada
        vista["porcentaje"] = porcentaje
    cuerpo["area_danio_px"] = sum(vista["area_danio_px"] for vista in cuerpo["vistas"])
    cuerpo["porcentaje"] = sum(porcentajes_vista) / len(porcentajes_vista)
    cuerpo["grado"] = clasificar_grado(cuerpo["porcentaje"], "jitomate")
    cuerpo["nivel"] = clasificar_nivel(cuerpo["porcentaje"], "jitomate")

    resultado, vistas = _validar_resultado(
        json.dumps(cuerpo),
        "jitomate",
        "exterior",
        [(contenido, "image/png") for contenido in archivos],
    )

    assert len(vistas) == 2
    assert vistas[0]["area_danio_px"] / vistas[0]["area_total_px"] * 100 > 50
    assert resultado["porcentaje"] == 30


def test_grado_y_nivel_corresponden_al_porcentaje(client):
    cuerpo = _jitomate(client).json()
    assert cuerpo["grado"] == clasificar_grado(cuerpo["porcentaje"], "jitomate")
    assert cuerpo["nivel"] == clasificar_nivel(cuerpo["porcentaje"], "jitomate")


def test_mascaras_son_png_con_las_mismas_dimensiones(client):
    for vista in _jitomate(client).json()["vistas"]:
        fruto = _png(vista["mascara_fruto"])
        danio = _png(vista["mascara_danio"])
        resaltada = _png(vista["imagen_resaltada"])
        assert fruto.shape[:2] == danio.shape[:2] == resaltada.shape[:2]
        assert (vista["alto_px"], vista["ancho_px"]) == fruto.shape[:2]
        assert cv2.countNonZero(fruto if fruto.ndim == 2 else fruto[:, :, 0]) == vista["area_total_px"]


def test_el_danio_queda_dentro_del_fruto(client):
    for vista in _jitomate(client).json()["vistas"]:
        fruto = _png(vista["mascara_fruto"])
        danio = _png(vista["mascara_danio"])
        fuera = cv2.bitwise_and(danio, cv2.bitwise_not(fruto))
        assert cv2.countNonZero(fuera) == 0
        assert vista["area_danio_px"] <= vista["area_total_px"]


def test_fruto_sano_da_cero_por_ciento(client):
    fotos = [archivo(foto_fruto(manchas=0, semilla=1)), archivo(foto_fruto(manchas=0, semilla=2))]
    cuerpo = enviar(client, "jitomate", fotos, tipo_tejido="exterior").json()
    assert cuerpo["porcentaje"] == 0
    assert cuerpo["grado"] == 0
    assert cuerpo["nivel"] == "sano"


def _png_fruto(manchas: int, semilla: int):
    # PNG (sin pérdida): el analizador actual depende de bordes nítidos y la
    # compresión JPEG los suaviza, así que aquí se prueba solo la lógica del porcentaje.
    return archivo(a_bytes(foto_fruto(manchas=manchas, semilla=semilla), ".png"), f"f{semilla}.png")


def test_mas_manchas_dan_mayor_porcentaje(client):
    sano = enviar(client, "jitomate", [_png_fruto(0, 1), _png_fruto(0, 2)], tipo_tejido="exterior").json()["porcentaje"]
    poco = enviar(client, "jitomate", [_png_fruto(1, 1), _png_fruto(1, 2)], tipo_tejido="exterior").json()["porcentaje"]
    mucho = enviar(client, "jitomate", [_png_fruto(3, 1), _png_fruto(3, 2)], tipo_tejido="exterior").json()["porcentaje"]
    assert sano == 0
    assert 0 < poco < mucho


def test_aguacate_pulpa_con_una_foto(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto(manchas=2, color=COLOR_AGUACATE))], tipo_tejido="pulpa")
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["tipo_tejido"] == "pulpa"
    assert len(cuerpo["vistas"]) == 1
    assert cuerpo["vistas_contadas"] == [0]


def test_aguacate_cascara_con_dos_fotos(client):
    fotos = [archivo(foto_fruto(manchas=1, semilla=1, color=COLOR_AGUACATE)), archivo(foto_fruto(manchas=2, semilla=2, color=COLOR_AGUACATE))]
    r = enviar(client, "aguacate", fotos, tipo_tejido="cascara")
    assert r.status_code == 200, r.text
    assert len(r.json()["vistas"]) == 2


def test_aguacate_usa_su_propia_escala(client):
    cuerpo = enviar(client, "aguacate", [archivo(foto_fruto(manchas=2, color=COLOR_AGUACATE))], tipo_tejido="pulpa").json()
    assert cuerpo["grado"] == clasificar_grado(cuerpo["porcentaje"], "aguacate")
    assert cuerpo["grado"] <= 4


def test_misma_foto_dos_veces_se_detecta_como_duplicado(client):
    foto = foto_fruto(manchas=2)
    cuerpo = enviar(client, "jitomate", [archivo(foto), archivo(foto)], tipo_tejido="exterior").json()
    assert cuerpo["posible_duplicado"] is True
    assert cuerpo["vistas_contadas"] == [0]


def test_el_resultado_es_repetible(client):
    a = _jitomate(client).json()
    b = _jitomate(client).json()
    assert a["porcentaje"] == b["porcentaje"]
    assert a["area_danio_px"] == b["area_danio_px"]


def test_calibracion_general_calcula_centimetros(client):
    cuerpo = _jitomate(client, calibracion_cm="5", calibracion_px="100").json()
    assert cuerpo["calibracion_disponible"] is True
    assert cuerpo["area_total_cm2"] > 0
    assert cuerpo["area_danio_cm2"] <= cuerpo["area_total_cm2"]
    assert all(v["cm_por_px"] and v["cm_por_px"] > 0 for v in cuerpo["vistas"])


def test_calibracion_por_vista(client):
    cal = '[{"cm": 5, "px": 100}, {"cm": 10, "px": 100}]'
    cuerpo = _jitomate(client, calibraciones_json=cal).json()
    cm0, cm1 = (v["cm_por_px"] for v in cuerpo["vistas"])
    assert cm1 > cm0  # la segunda foto tiene más cm por píxel


def test_sin_calibracion_no_hay_medidas_fisicas(client):
    cuerpo = _jitomate(client).json()
    assert cuerpo["calibracion_disponible"] is False
    assert cuerpo["area_total_cm2"] is None
    assert cuerpo["area_danio_cm2"] is None


def test_formatos_png_y_webp_aceptados(client):
    for extension in (".png", ".webp"):
        fotos = [archivo(a_bytes(foto_fruto(manchas=1, semilla=s), extension), f"f{s}{extension}") for s in (1, 2)]
        r = enviar(client, "jitomate", fotos, tipo_tejido="exterior")
        assert r.status_code == 200, (extension, r.text)


def test_imagen_grande_se_analiza_a_tiempo(client):
    """RNF-02: el análisis de una imagen debe responder en 10 segundos o menos."""
    grande = foto_fruto(ancho=3000, alto=4000, manchas=3, color=COLOR_AGUACATE)
    inicio = time.perf_counter()
    r = enviar(client, "aguacate", [archivo(grande)], tipo_tejido="pulpa")
    duracion = time.perf_counter() - inicio
    assert r.status_code == 200, r.text
    assert duracion <= 10, f"tardó {duracion:.1f} s"


# --- El fruto de la foto debe coincidir con el elegido ---

def test_foto_de_jitomate_con_aguacate_seleccionado_se_rechaza(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto(manchas=1, color=COLOR_JITOMATE))], tipo_tejido="pulpa")
    assert r.status_code == 422
    assert "parece un jitomate" in r.json()["detail"]


def test_foto_de_aguacate_con_jitomate_seleccionado_se_rechaza(client):
    fotos = [archivo(foto_fruto(manchas=1, semilla=s, color=COLOR_AGUACATE)) for s in (1, 2)]
    r = enviar(client, "jitomate", fotos)
    assert r.status_code == 422
    assert "parece un aguacate" in r.json()["detail"]
    assert "seleccionaste jitomate" in r.json()["detail"]


def test_solo_la_segunda_vista_no_coincide(client):
    """Si la vista 1 es correcta y la 2 no, el error debe señalar la vista 2."""
    fotos = [
        archivo(foto_fruto(manchas=1, semilla=1, color=COLOR_JITOMATE)),
        archivo(foto_fruto(manchas=1, semilla=2, color=COLOR_AGUACATE)),
    ]
    r = enviar(client, "jitomate", fotos)
    assert r.status_code == 422
    detalle = r.json()["detail"]
    assert "vista 2" in detalle and "parece un aguacate" in detalle
    assert "vista 1" not in detalle


def test_solo_la_primera_vista_no_coincide(client):
    fotos = [
        archivo(foto_fruto(manchas=1, semilla=1, color=COLOR_AGUACATE)),
        archivo(foto_fruto(manchas=1, semilla=2, color=COLOR_JITOMATE)),
    ]
    r = enviar(client, "jitomate", fotos)
    assert r.status_code == 422
    detalle = r.json()["detail"]
    assert "vista 1" in detalle and "vista 2" not in detalle


def test_ambas_vistas_no_coinciden_se_reportan_juntas(client):
    fotos = [archivo(foto_fruto(manchas=1, semilla=s, color=COLOR_AGUACATE)) for s in (1, 2)]
    r = enviar(client, "jitomate", fotos)
    assert r.status_code == 422
    assert "vistas 1 y 2" in r.json()["detail"]


def test_foto_que_coincide_con_el_fruto_se_acepta(client):
    fotos = [archivo(foto_fruto(manchas=1, semilla=s, color=COLOR_JITOMATE)) for s in (1, 2)]
    assert enviar(client, "jitomate", fotos).status_code == 200
    r = enviar(client, "aguacate", [archivo(foto_fruto(manchas=1, color=COLOR_AGUACATE))], tipo_tejido="pulpa")
    assert r.status_code == 200, r.text


def test_fruto_oscuro_sobre_fondo_claro_se_segmenta_completo(client):
    """Un aguacate casi negro (poca saturación) debe medirse completo, no solo una parte."""
    img = foto_fruto(color=(40, 42, 41))
    # Objeto oscuro pegado al borde superior, como el desorden del fondo de una foto real
    cv2.rectangle(img, (0, 0), (img.shape[1], 90), (50, 50, 50), -1)
    r = enviar(client, "aguacate", [archivo(img)], tipo_tejido="pulpa")
    assert r.status_code == 200, r.text
    esperada = 3.1416 * (640 // 3) * (800 // 3)
    area = r.json()["area_total_px"]
    assert 0.85 * esperada <= area <= 1.15 * esperada, (area, esperada)
