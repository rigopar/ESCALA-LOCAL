"""La lista del historial trae la miniatura de cada análisis con UNA sola petición a Storage."""
import json
from datetime import datetime, timezone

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


# --- storage.crear_urls_firmadas -------------------------------------------------

@pytest.fixture()
def storage_falso(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://ejemplo.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "clave")
    llamadas = []

    def falso(metodo, url, clave, *, contenido=None, tipo_contenido="application/json"):
        llamadas.append((metodo, url, json.loads(contenido)))
        return json.dumps(falso.respuesta).encode()

    monkeypatch.setattr(storage, "_solicitar", falso)
    falso.respuesta = []
    falso.llamadas = llamadas
    return falso


def test_lote_hace_una_sola_peticion_para_todas_las_rutas(storage_falso):
    rutas = [f"u1/a{i}/vista-1.jpg" for i in range(30)]
    storage_falso.respuesta = [{"path": r, "signedURL": f"/object/sign/escala-analisis/{r}?token=t"} for r in rutas]
    enlaces = storage.crear_urls_firmadas(rutas)
    assert len(storage_falso.llamadas) == 1
    metodo, url, cuerpo = storage_falso.llamadas[0]
    assert metodo == "POST" and url.endswith("/storage/v1/object/sign/escala-analisis")
    assert cuerpo["paths"] == rutas
    assert enlaces[rutas[0]] == f"https://ejemplo.supabase.co/storage/v1/object/sign/escala-analisis/{rutas[0]}?token=t"


def test_lote_deja_none_donde_storage_reporta_error(storage_falso):
    storage_falso.respuesta = [
        {"path": "a.jpg", "signedURL": "/object/sign/escala-analisis/a.jpg?token=t"},
        {"path": "b.jpg", "error": "Object not found", "signedURL": None},
    ]
    enlaces = storage.crear_urls_firmadas(["a.jpg", "b.jpg", "c.jpg"])
    assert enlaces["a.jpg"].startswith("https://")
    assert enlaces["b.jpg"] is None and enlaces["c.jpg"] is None


def test_lote_vacio_no_llama_a_storage(storage_falso):
    assert storage.crear_urls_firmadas([]) == {}
    assert storage_falso.llamadas == []


def test_lote_rechaza_respuesta_invalida(storage_falso):
    storage_falso.respuesta = {"mensaje": "no es una lista"}
    with pytest.raises(HTTPException) as error:
        storage.crear_urls_firmadas(["a.jpg"])
    assert error.value.status_code == 502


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
