"""La lista del historial trae la miniatura de cada análisis con UNA sola petición a Storage."""
import json
from datetime import datetime, timezone

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi import HTTPException

import analisis
import main
import storage
from database import Base, get_db
from models import Analisis, AnalisisDetalle, AnalisisVista, Usuario
from seguridad import crear_token
from tests.conftest import a_bytes, foto_fruto


# --- storage local (sustituye a Supabase Storage) --------------------------------

@pytest.fixture()
def storage_local(monkeypatch, tmp_path):
    monkeypatch.setenv("ESCALA_ALMACENAMIENTO_DIR", str(tmp_path))
    monkeypatch.setenv("JWT_SECRETO", "secreto-de-prueba-con-mas-de-32-caracteres")
    monkeypatch.delenv("ESCALA_URL_PUBLICA", raising=False)
    return tmp_path


def test_lote_firma_solo_los_archivos_que_existen(storage_local):
    storage.subir_objeto("u1/a/vista-1/original.jpg", b"jpg", "image/jpeg")
    enlaces = storage.crear_urls_firmadas(["u1/a/vista-1/original.jpg", "u1/b/no-existe.jpg"])
    assert enlaces["u1/a/vista-1/original.jpg"].startswith("/api/archivos/u1/a/vista-1/original.jpg?expira=")
    assert enlaces["u1/b/no-existe.jpg"] is None


def test_lote_vacio(storage_local):
    assert storage.crear_urls_firmadas([]) == {}


def test_rutas_fuera_de_la_carpeta_se_rechazan(storage_local):
    with pytest.raises(HTTPException) as error:
        storage.subir_objeto("../fuera.jpg", b"x", "image/jpeg")
    assert error.value.status_code == 400
    assert storage.crear_urls_firmadas(["../fuera.jpg"]) == {"../fuera.jpg": None}


def test_subir_sin_reemplazar_no_sobrescribe(storage_local):
    storage.subir_objeto("perfiles/1/foto.jpg", b"uno", "image/jpeg")
    with pytest.raises(HTTPException):
        storage.subir_objeto("perfiles/1/foto.jpg", b"dos", "image/jpeg")
    storage.subir_objeto("perfiles/1/foto.jpg", b"dos", "image/jpeg", reemplazar=True)
    assert storage.obtener_objeto_opcional("perfiles/1/foto.jpg") == b"dos"


def test_eliminar_borra_archivos_y_carpetas_vacias(storage_local):
    storage.subir_objeto("7/op/vista-1/original.jpg", b"x", "image/jpeg")
    storage.eliminar_objetos(["7/op/vista-1/original.jpg", "7/op/vista-1/no-existe.png"])
    assert storage.obtener_objeto_opcional("7/op/vista-1/original.jpg") is None
    assert not (storage_local / "7").exists()


def test_descarga_exige_firma_vigente(storage_local):
    storage.subir_objeto("u1/a/foto.png", b"PNGDATA", "image/png")
    cliente = TestClient(main.app)
    enlace = storage.crear_url_firmada("u1/a/foto.png")
    respuesta = cliente.get(enlace)
    assert respuesta.status_code == 200 and respuesta.content == b"PNGDATA"
    assert respuesta.headers["content-type"] == "image/png"
    assert cliente.get(enlace.replace("firma=", "firma=0")).status_code == 404
    assert cliente.get("/api/archivos/u1/a/foto.png").status_code == 404
    vencido = storage._enlace("u1/a/foto.png", -10)
    assert cliente.get(vencido).status_code == 404


# --- GET /api/analisis -----------------------------------------------------------

@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        usuario = Usuario(nombre="Ana", correo="ana@ejemplo.com", contrasena_hash="x",
                          correo_verificado_en=datetime.now(timezone.utc))
        s.add(usuario)
        s.flush()
        for i in range(3):
            registro = Analisis(usuario_id=usuario.id, tipo_fruto="jitomate", porcentaje_danio=5 + i, nivel="leve")
            registro.detalle = AnalisisDetalle(
                tipo_tejido="exterior", grado=1, area_total_px=1000, area_danio_px=50,
                calibracion_disponible=False, metodo="opencv", vistas_contadas=[0])
            registro.vistas = [AnalisisVista(
                orden=0, contada=True, original_path=f"u{usuario.id}/a{i}/vista-1.jpg", resaltada_path="r",
                mascara_fruto_path="mf", mascara_danio_path="md", area_total_px=1000, area_danio_px=50,
                ancho_px=100, alto_px=100, ancho_fruto_px=80, alto_fruto_px=80, escala_imagen=1)]
            s.add(registro)
        s.commit()
        token = crear_token(usuario)

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), {"Authorization": f"Bearer {token}"}
    main.app.dependency_overrides.pop(get_db, None)


def test_lista_incluye_miniatura_con_una_sola_peticion(api, monkeypatch):
    cliente, cabeceras = api
    pedidos = []

    def lote(rutas, segundos=600):
        pedidos.append(list(rutas))
        return {r: f"https://ejemplo.supabase.co/firmado/{r}" for r in rutas}

    monkeypatch.setattr(analisis, "crear_urls_firmadas", lote)
    r = cliente.get("/api/analisis", headers=cabeceras)
    assert r.status_code == 200
    elementos = r.json()["elementos"]
    assert len(elementos) == 3
    assert len(pedidos) == 1 and len(pedidos[0]) == 3
    assert all(e["imagen"] and e["imagen"].startswith("https://") for e in elementos)
    assert all(e["fotos"] == [] and e["resultadoCompleto"] is None for e in elementos)   # el detalle sigue pidiéndose aparte


def test_lista_sale_sin_miniaturas_si_storage_falla(api, monkeypatch):
    cliente, cabeceras = api

    def falla(rutas, segundos=600):
        raise HTTPException(503, "No se pudo conectar con Supabase Storage.")

    monkeypatch.setattr(analisis, "crear_urls_firmadas", falla)
    r = cliente.get("/api/analisis", headers=cabeceras)
    assert r.status_code == 200
    assert [e["imagen"] for e in r.json()["elementos"]] == [None, None, None]


def test_compartir_genera_jpg_3_4_con_comparacion(api, monkeypatch):
    cliente, cabeceras = api
    foto = foto_fruto(manchas=2)
    mascara_fruto = np.full(foto.shape[:2], 255, dtype=np.uint8)
    mascara_danio = np.zeros_like(mascara_fruto)
    cv2.circle(mascara_danio, (foto.shape[1] // 2, foto.shape[0] // 2), 45, 255, -1)
    objetos = {
        "jpg": a_bytes(foto),
        "mf": a_bytes(mascara_fruto, ".png"),
        "md": a_bytes(mascara_danio, ".png"),
    }

    def obtener(ruta):
        return objetos["jpg"] if ruta.endswith(".jpg") else objetos[ruta]

    monkeypatch.setattr(analisis, "obtener_objeto_opcional", obtener)
    registro = cliente.get("/api/analisis", headers=cabeceras).json()["elementos"][0]
    respuesta = cliente.get(f"/api/analisis/{registro['serverId']}/compartir", headers=cabeceras)

    assert respuesta.status_code == 200
    assert respuesta.headers["content-type"] == "image/jpeg"
    tarjeta = cv2.imdecode(np.frombuffer(respuesta.content, np.uint8), cv2.IMREAD_COLOR)
    assert tarjeta.shape[:2] == (1200, 900)
    assert respuesta.headers["content-disposition"].endswith(".jpg\"")


def test_compartir_requiere_autenticacion_y_analisis_propio(api):
    cliente, cabeceras = api
    assert cliente.get("/api/analisis/1/compartir").status_code == 401
    assert cliente.get("/api/analisis/999/compartir", headers=cabeceras).status_code == 404
