"""Validación de entradas de POST /api/analizar (RF-06, RF-14, RNF-05)."""
import cv2
import numpy as np

from tests.conftest import COLOR_AGUACATE, a_bytes, archivo, enviar, foto_fruto


def test_salud(client):
    r = client.get("/api/salud")
    assert r.status_code == 200
    assert r.json()["estado"] == "ok"


# ---------- fruto, tejido y cantidad de fotos ----------
def test_fruto_invalido(client):
    r = enviar(client, "manzana", [archivo(foto_fruto()), archivo(foto_fruto(semilla=2))])
    assert r.status_code == 400
    assert "jitomate" in r.json()["detail"]


def test_tejido_invalido(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto())], tipo_tejido="hueso")
    assert r.status_code == 400


def test_jitomate_solo_admite_exterior(client):
    r = enviar(client, "jitomate", [archivo(foto_fruto())], tipo_tejido="pulpa")
    assert r.status_code == 400


def test_aguacate_no_admite_exterior(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto())], tipo_tejido="exterior")
    assert r.status_code == 400


def test_jitomate_con_una_sola_foto(client):
    r = enviar(client, "jitomate", [archivo(foto_fruto())], tipo_tejido="exterior")
    assert r.status_code == 400
    assert "exactamente 2" in r.json()["detail"]


def test_aguacate_cascara_con_una_foto(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto())], tipo_tejido="cascara")
    assert r.status_code == 400
    assert "exactamente 2" in r.json()["detail"]


def test_aguacate_pulpa_con_dos_fotos(client):
    r = enviar(client, "aguacate", [archivo(foto_fruto()), archivo(foto_fruto(semilla=2))], tipo_tejido="pulpa")
    assert r.status_code == 400
    assert "exactamente 1" in r.json()["detail"]


def test_sin_fotos(client):
    r = client.post("/api/analizar", data={"fruto": "jitomate"})
    assert r.status_code == 400


def test_sin_fruto(client):
    r = client.post("/api/analizar", files=[("imagenes", archivo(foto_fruto()))])
    assert r.status_code == 422


# ---------- formato, firma y tamaño del archivo ----------
def test_formato_no_permitido(client):
    r = enviar(client, "aguacate", [archivo(b"hola", "nota.txt", "text/plain")], tipo_tejido="pulpa")
    assert r.status_code == 400
    assert "Formato no válido" in r.json()["detail"]


def test_extension_no_coincide_con_la_firma(client):
    falso = archivo(b"esto no es una imagen", "foto.jpg", "image/jpeg")
    r = enviar(client, "aguacate", [falso], tipo_tejido="pulpa")
    assert r.status_code == 400
    assert "no coincide" in r.json()["detail"]


def test_png_con_extension_jpg(client):
    png = a_bytes(foto_fruto(), ".png")
    r = enviar(client, "aguacate", [archivo(png, "foto.jpg", "image/jpeg")], tipo_tejido="pulpa")
    assert r.status_code == 400


def test_archivo_corrupto_con_firma_valida(client):
    corrupto = b"\xff\xd8" + b"\x00" * 200
    r = enviar(client, "aguacate", [archivo(corrupto, "foto.jpg")], tipo_tejido="pulpa")
    assert r.status_code == 400


def test_imagen_mayor_a_10_mb(client):
    grande = b"\xff\xd8" + b"\x00" * (10 * 1024 * 1024 + 10)
    r = enviar(client, "aguacate", [archivo(grande, "grande.jpg")], tipo_tejido="pulpa")
    assert r.status_code == 413
    assert "10 MB" in r.json()["detail"]


def test_mime_distinto_al_de_la_extension(client):
    r = enviar(client, "aguacate", [archivo(a_bytes(foto_fruto()), "foto.jpg", "image/png")], tipo_tejido="pulpa")
    assert r.status_code == 400


# ---------- calidad de la imagen (RF-14) ----------
def test_imagen_muy_oscura(client):
    oscura = np.full((600, 600, 3), 10, np.uint8)
    r = enviar(client, "aguacate", [archivo(oscura)], tipo_tejido="pulpa")
    assert r.status_code == 422
    assert "oscura" in r.json()["detail"]


def test_imagen_desenfocada(client):
    import cv2

    borrosa = cv2.GaussianBlur(foto_fruto(), (101, 101), 0)
    r = enviar(client, "aguacate", [archivo(borrosa)], tipo_tejido="pulpa")
    assert r.status_code == 422
    assert "desenfocada" in r.json()["detail"]


def test_imagen_sin_fruto(client):
    rng = np.random.default_rng(3)
    solo_fondo = np.clip(200 + rng.integers(-12, 13, (700, 700, 1)), 0, 255).astype(np.uint8)
    solo_fondo = np.repeat(solo_fondo, 3, axis=2)
    r = enviar(client, "aguacate", [archivo(solo_fondo)], tipo_tejido="pulpa")
    assert r.status_code == 422
    assert "fruto" in r.json()["detail"].lower()


# ---------- calibración ----------
def _una_pulpa(client, **datos):
    return enviar(client, "aguacate", [archivo(foto_fruto(manchas=1, color=COLOR_AGUACATE))], tipo_tejido="pulpa", **datos)


def test_calibracion_incompleta(client):
    assert _una_pulpa(client, calibracion_cm="5").status_code == 400


def test_calibracion_negativa(client):
    assert _una_pulpa(client, calibracion_cm="-5", calibracion_px="100").status_code == 400


def test_calibracion_en_cero(client):
    assert _una_pulpa(client, calibracion_cm="0", calibracion_px="100").status_code == 400


def test_calibraciones_json_invalido(client):
    assert _una_pulpa(client, calibraciones_json="{no-es-json").status_code == 400


def test_calibraciones_json_cantidad_incorrecta(client):
    cal = '[{"cm": 5, "px": 100}, {"cm": 5, "px": 100}]'
    assert _una_pulpa(client, calibraciones_json=cal).status_code == 400


def test_calibraciones_json_incompleta(client):
    assert _una_pulpa(client, calibraciones_json='[{"cm": 5}]').status_code == 400


def test_no_se_permiten_los_dos_tipos_de_calibracion(client):
    r = _una_pulpa(client, calibraciones_json='[{"cm": 5, "px": 100}]', calibracion_cm="5", calibracion_px="100")
    assert r.status_code == 400


def test_error_de_calidad_indica_la_vista_que_fallo(client):
    """Con dos fotos, el mensaje debe decir cuál es la borrosa."""
    nitida = foto_fruto(semilla=1)
    borrosa = cv2.GaussianBlur(foto_fruto(semilla=2), (101, 101), 0)
    r = enviar(client, "jitomate", [archivo(nitida), archivo(borrosa)])
    assert r.status_code == 422
    assert r.json()["detail"].startswith("Vista 2:")
    assert "desenfocada" in r.json()["detail"]
