"""Pruebas del analizador YOLO-seg con ONNX (sin modelo real) y del modo automático."""
import numpy as np
import pytest
from fastapi import HTTPException

import main
import yolo_onnx
from tests.conftest import foto_fruto


def _salidas(candidatos: list[tuple[float, float, float, float, int, float]], tam: int = 640):
    """Arma salidas con el formato de YOLO-seg: 2 clases, 4 coeficientes, prototipos de 160x160.

    Cada candidato es (cx, cy, ancho, alto, clase, confianza) en el espacio de 640x640. Los
    prototipos marcan con 10 el rectángulo de la imagen 640 (filas 240-400, columnas 160-480).
    """
    n_coef = 4
    protos = np.full((1, n_coef, 160, 160), -10.0, np.float32)
    protos[0, 0, 60:100, 40:120] = 10.0
    filas = np.zeros((len(candidatos), 4 + 2 + n_coef), np.float32)
    for i, (cx, cy, ancho, alto, clase, conf) in enumerate(candidatos):
        filas[i, :4] = (cx, cy, ancho, alto)
        filas[i, 4 + clase] = conf
        filas[i, 6] = 1.0  # coeficiente del primer prototipo
    return [filas.T[None], protos]


# imagen 300 alto x 400 ancho -> letterbox: escala 1.6, mide 640x480 y baja 80 px
CONTEXTO = dict(forma_original=(300, 400), tam=640, izquierda=0, arriba=80, nuevo_ancho=640, nuevo_alto=480)


def test_decodificar_devuelve_la_mascara_en_el_tamano_original():
    salidas = _salidas([(320, 320, 400, 300, 0, 0.9)])
    detecciones = yolo_onnx.decodificar(salidas, 0.25, 0.7, **CONTEXTO)
    assert len(detecciones) == 1
    d = detecciones[0]
    assert d.clase == 0 and d.confianza == pytest.approx(0.9)
    assert d.mascara.shape == (300, 400) and d.mascara.dtype == bool
    # el rectángulo de los prototipos equivale a 200 x 100 px en la imagen original
    assert d.mascara.sum() == pytest.approx(200 * 100, rel=0.05)
    ys, xs = np.where(d.mascara)
    assert (xs.min(), xs.max()) == pytest.approx((100, 299), abs=3)
    assert (ys.min(), ys.max()) == pytest.approx((100, 199), abs=3)


def test_decodificar_descarta_confianza_baja():
    salidas = _salidas([(320, 320, 400, 300, 0, 0.1)])
    assert yolo_onnx.decodificar(salidas, 0.25, 0.7, **CONTEXTO) == []


def test_decodificar_quita_cajas_repetidas_de_la_misma_clase_pero_no_de_otra():
    misma = _salidas([(320, 320, 400, 300, 0, 0.9), (322, 321, 400, 300, 0, 0.8)])
    assert len(yolo_onnx.decodificar(misma, 0.25, 0.7, **CONTEXTO)) == 1
    otra = _salidas([(320, 320, 400, 300, 0, 0.9), (322, 321, 400, 300, 1, 0.8)])
    assert sorted(d.clase for d in yolo_onnx.decodificar(otra, 0.25, 0.7, **CONTEXTO)) == [0, 1]


def test_decodificar_rechaza_una_salida_que_no_es_de_segmentacion():
    protos = np.zeros((1, 4, 160, 160), np.float32)
    deteccion_simple = np.zeros((1, 4 + 4, 10), np.float32)  # sin clases: todo son coeficientes
    with pytest.raises(ValueError):
        yolo_onnx.decodificar([deteccion_simple, protos], 0.25, 0.7, **CONTEXTO)


def test_letterbox_centra_y_rellena_sin_deformar():
    img = np.full((300, 400, 3), 7, np.uint8)
    lienzo, razon, izquierda, arriba, ancho, alto = yolo_onnx._letterbox(img, 640)
    assert lienzo.shape == (640, 640, 3)
    assert (razon, izquierda, arriba, ancho, alto) == (1.6, 0, 80, 640, 480)
    assert lienzo[0, 0, 0] == yolo_onnx.COLOR_RELLENO and lienzo[320, 320, 0] == 7


class _ModeloFalso:
    """Devuelve el fruto completo (clase 0) y una mancha (clase 1) dentro de él."""

    def predecir(self, img, confianza):
        alto, ancho = img.shape[:2]
        fruto = np.zeros((alto, ancho), bool)
        fruto[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4] = True
        mancha = np.zeros_like(fruto)
        mancha[alto // 4: alto // 2, ancho // 4: ancho // 2] = True
        return [
            yolo_onnx.Deteccion(0, 0.95, fruto),
            yolo_onnx.Deteccion(1, 0.8, mancha),
        ]


class _ModeloSinNada:
    def predecir(self, img, confianza):
        return []


@pytest.fixture
def con_modelo(monkeypatch):
    def poner(modelo):
        monkeypatch.setattr(main, "modelo_yolo_disponible", lambda fruto=None: True)
        monkeypatch.setattr(main, "cargar_modelo_yolo", lambda fruto=None: modelo)
    return poner


def test_analizar_con_yolo_calcula_el_porcentaje_con_las_mascaras(con_modelo):
    con_modelo(_ModeloFalso())
    resultado = main.analizar_con_yolo(foto_fruto(manchas=2))
    assert resultado["metodo"] == "yolo-seg"
    assert resultado["porcentaje"] == pytest.approx(25.0, abs=0.5)  # la mancha es 1/4 del fruto
    assert resultado["mascara_fruto"].startswith("data:image/png;base64,")


def test_modo_auto_usa_yolo_cuando_hay_modelo(con_modelo):
    con_modelo(_ModeloFalso())
    assert main.analizar_auto(foto_fruto(manchas=2))["metodo"] == "yolo-seg"


def test_modo_auto_sin_modelo_usa_opencv(monkeypatch):
    monkeypatch.setattr(main, "modelo_yolo_disponible", lambda fruto=None: False)
    assert main.analizar_auto(foto_fruto(manchas=2))["metodo"] == "opencv"


def test_modo_auto_cae_a_opencv_si_yolo_no_detecta_el_fruto(con_modelo):
    con_modelo(_ModeloSinNada())
    assert main.analizar_auto(foto_fruto(manchas=2))["metodo"] == "opencv"


def test_modo_auto_cae_a_opencv_si_el_modelo_no_abre(monkeypatch):
    def falla(fruto=None):
        raise HTTPException(503, "No se pudo abrir el modelo")

    monkeypatch.setattr(main, "modelo_yolo_disponible", lambda fruto=None: True)
    monkeypatch.setattr(main, "cargar_modelo_yolo", falla)
    assert main.analizar_auto(foto_fruto(manchas=2))["metodo"] == "opencv"


def test_modo_auto_no_oculta_los_errores_de_calidad_de_la_foto(con_modelo):
    con_modelo(_ModeloFalso())
    oscura = np.full((600, 600, 3), 10, np.uint8)
    with pytest.raises(HTTPException) as error:
        main.analizar_auto(oscura)
    assert error.value.status_code == 422 and "oscura" in error.value.detail


def test_cada_fruto_usa_su_modelo_y_si_no_hay_el_general(tmp_path, monkeypatch):
    monkeypatch.delenv("ESCALA_YOLO_MODEL", raising=False)
    monkeypatch.setattr(main, "CARPETA_MODELOS", tmp_path)
    assert main.ruta_modelo_yolo("jitomate") == tmp_path / "jitomate.onnx"  # nada todavía
    assert not main.modelo_yolo_disponible("jitomate")
    (tmp_path / "best.onnx").write_bytes(b"x")
    assert main.ruta_modelo_yolo("jitomate") == tmp_path / "best.onnx"     # modelo general
    (tmp_path / "jitomate.pt").write_bytes(b"x")
    assert main.ruta_modelo_yolo("jitomate") == tmp_path / "jitomate.pt"
    (tmp_path / "jitomate.onnx").write_bytes(b"x")
    assert main.ruta_modelo_yolo("jitomate") == tmp_path / "jitomate.onnx"  # prefiere .onnx
    assert main.ruta_modelo_yolo("aguacate") == tmp_path / "best.onnx"      # el otro fruto no se mezcla


def test_la_variable_de_entorno_fuerza_un_solo_modelo(tmp_path, monkeypatch):
    monkeypatch.setenv("ESCALA_YOLO_MODEL", str(tmp_path / "unico.onnx"))
    assert main.ruta_modelo_yolo("jitomate") == tmp_path / "unico.onnx"
    assert main.ruta_modelo_yolo("aguacate") == tmp_path / "unico.onnx"


def test_el_endpoint_pasa_el_fruto_al_analizador(client, monkeypatch):
    vistos = []

    def falso(img, fruto=None):
        vistos.append(fruto)
        return main.analizar_imagen(img)

    monkeypatch.setattr(main, "ANALIZADOR", "auto")
    monkeypatch.setattr(main, "analizar_auto", falso)
    from tests.conftest import archivo, enviar
    respuesta = enviar(
        client, "jitomate",
        [archivo(foto_fruto(manchas=1, semilla=1)), archivo(foto_fruto(manchas=2, semilla=2))],
    )
    assert respuesta.status_code == 200, respuesta.text
    assert vistos == ["jitomate", "jitomate"]
    assert respuesta.json()["metodo"] == "opencv"  # el falso cae a OpenCV


class _ModeloConHueco:
    """El fruto sale con un hueco donde está la mancha (como pasa con el jitomate)."""

    def predecir(self, img, confianza):
        alto, ancho = img.shape[:2]
        fruto = np.zeros((alto, ancho), bool)
        fruto[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4] = True
        mancha = np.zeros_like(fruto)
        mancha[alto * 2 // 5: alto // 2, ancho * 2 // 5: ancho // 2] = True
        fruto[mancha] = False  # hueco justo en la mancha
        return [yolo_onnx.Deteccion(0, 0.95, fruto), yolo_onnx.Deteccion(1, 0.8, mancha)]


def test_el_hueco_del_fruto_sobre_la_mancha_se_rellena(con_modelo):
    con_modelo(_ModeloConHueco())
    resultado = main.analizar_con_yolo(foto_fruto(manchas=2))
    assert resultado["porcentaje"] > 0  # sin rellenar, la mancha se recortaba por completo


class _ModeloSinDanio:
    def predecir(self, img, confianza):
        alto, ancho = img.shape[:2]
        fruto = np.zeros((alto, ancho), bool)
        fruto[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4] = True
        return [yolo_onnx.Deteccion(0, 0.95, fruto)]


def test_si_yolo_no_ve_danio_pero_opencv_si_se_usa_opencv(con_modelo):
    con_modelo(_ModeloSinDanio())
    foto = foto_fruto(manchas=3)
    esperado = main.analizar_imagen(foto)["porcentaje"]
    resultado = main.analizar_auto(foto)
    if esperado > 0:
        assert resultado["metodo"] == "opencv"
    else:  # pragma: no cover - la foto de prueba siempre trae manchas
        assert resultado["metodo"] == "yolo-seg"


def test_si_ninguno_ve_danio_se_queda_el_resultado_de_yolo(con_modelo, monkeypatch):
    con_modelo(_ModeloSinDanio())
    monkeypatch.setattr(main, "analizar_imagen", lambda img: {"porcentaje": 0.0, "metodo": "opencv"})
    assert main.analizar_auto(foto_fruto(manchas=0))["metodo"] == "yolo-seg"


class _ModeloConAro:
    """La mancha sale como aro: el centro (el moho) queda vacío."""

    def predecir(self, img, confianza):
        alto, ancho = img.shape[:2]
        fruto = np.zeros((alto, ancho), bool)
        fruto[alto // 4: 3 * alto // 4, ancho // 4: 3 * ancho // 4] = True
        aro = np.zeros_like(fruto)
        aro[alto * 3 // 8: alto * 5 // 8, ancho * 3 // 8: ancho * 5 // 8] = True
        aro[alto * 7 // 16: alto * 9 // 16, ancho * 7 // 16: ancho * 9 // 16] = False
        return [yolo_onnx.Deteccion(0, 0.95, fruto), yolo_onnx.Deteccion(1, 0.8, aro)]


def test_una_mancha_en_forma_de_aro_se_rellena(con_modelo):
    con_modelo(_ModeloConAro())
    # aro lleno = 1/16 del área de la foto; el fruto = 1/4 -> 25 %; con el hueco serían ~18.75 %
    assert main.analizar_con_yolo(foto_fruto(manchas=2))["porcentaje"] == pytest.approx(25.0, abs=1.0)
