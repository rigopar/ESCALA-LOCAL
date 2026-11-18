"""Etiqueta del fruto, comentarios del tratamiento, resultados obtenidos y edición de tratamientos."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import analisis
import main
from database import Base, get_db
from models import Analisis, Tratamiento, Usuario
from seguridad import crear_token


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        ana = Usuario(nombre="Ana", correo="ana@ejemplo.com", contrasena_hash="x",
                      correo_verificado_en=datetime.now(timezone.utc))
        beto = Usuario(nombre="Beto", correo="beto@ejemplo.com", contrasena_hash="x",
                       correo_verificado_en=datetime.now(timezone.utc))
        s.add_all([ana, beto, Tratamiento(nombre="Refrigeración"), Tratamiento(nombre="Cera")])
        s.commit()
        tokens = {"ana": crear_token(ana), "beto": crear_token(beto)}

    def _db():
        with Session(motor) as sesion:
            yield sesion

    # Las imágenes y su validación se prueban en otros archivos; aquí solo interesan los campos de texto
    async def leer(archivos):
        return [(b"x", "image/jpeg")]

    async def subir(usuario_id, vistas):
        return [], []

    monkeypatch.setattr(analisis, "_leer_archivos", leer)
    monkeypatch.setattr(analisis, "_validar_resultado",
                        lambda *a: ({"porcentaje": 12.5, "nivel": "leve", "grado": 2}, []))
    monkeypatch.setattr(analisis, "_subir_vistas", subir)
    monkeypatch.setattr(analisis, "_guardar_detalle", lambda *a: None)
    main.app.dependency_overrides[get_db] = _db
    cliente = TestClient(main.app)
    yield cliente, motor, {k: {"Authorization": f"Bearer {v}"} for k, v in tokens.items()}
    main.app.dependency_overrides.pop(get_db, None)


def _formulario(**extra):
    datos = {"fruto": "jitomate", "tipo_tejido": "exterior", "resultado_json": "{}",
             "tratamiento_id": "1", "temperatura_c": "4", "dias_almacenamiento": "7"}
    datos.update(extra)
    return datos


def _guardar(cliente, cabeceras, ruta="/api/analisis", metodo="post", **extra):
    return getattr(cliente, metodo)(ruta, data=_formulario(**extra),
                                    files=[("imagenes", ("f.jpg", b"x", "image/jpeg"))], headers=cabeceras)


# --- Etiqueta y comentarios ---------------------------------------------------------

def test_guarda_etiqueta_y_comentario_y_los_devuelve(api):
    cliente, _, cab = api
    r = _guardar(cliente, cab["ana"], etiqueta="  J-014 ", comentario_tratamiento="20 g de cera, 2 capas")
    assert r.status_code == 201, r.text
    cuerpo = r.json()
    assert cuerpo["etiqueta"] == "J-014"
    assert cuerpo["comentarioTratamiento"] == "20 g de cera, 2 capas"
    lista = cliente.get("/api/analisis", headers=cab["ana"]).json()["elementos"]
    assert lista[0]["etiqueta"] == "J-014"


def test_actualizar_sin_enviar_los_textos_los_conserva(api):
    cliente, _, cab = api
    creado = _guardar(cliente, cab["ana"], etiqueta="A-1", comentario_tratamiento="Nota").json()
    # Un cliente anterior que no conoce los campos nuevos no debe borrarlos
    r = _guardar(cliente, cab["ana"], ruta=f"/api/analisis/{creado['serverId']}", metodo="patch")
    assert r.status_code == 200, r.text
    assert r.json()["etiqueta"] == "A-1"
    assert r.json()["comentarioTratamiento"] == "Nota"


def test_enviar_texto_vacio_borra_el_campo(api):
    cliente, _, cab = api
    creado = _guardar(cliente, cab["ana"], etiqueta="A-1", comentario_tratamiento="Nota").json()
    r = _guardar(cliente, cab["ana"], ruta=f"/api/analisis/{creado['serverId']}", metodo="patch",
                 etiqueta="A-2", comentario_tratamiento="  ")
    assert r.json()["etiqueta"] == "A-2"
    assert r.json()["comentarioTratamiento"] is None


def test_textos_demasiado_largos(api):
    cliente, _, cab = api
    assert _guardar(cliente, cab["ana"], etiqueta="x" * 61).status_code == 422
    assert _guardar(cliente, cab["ana"], comentario_tratamiento="x" * 1001).status_code == 422


# --- Resultados obtenidos -------------------------------------------------------------

def test_registrar_y_borrar_resultados(api):
    cliente, _, cab = api
    creado = _guardar(cliente, cab["ana"], etiqueta="J-1").json()
    ruta = f"/api/analisis/{creado['serverId']}/resultados"
    r = cliente.patch(ruta, json={"resultados": "  Menos manchas que el control  "}, headers=cab["ana"])
    assert r.status_code == 200
    assert r.json()["resultados"] == "Menos manchas que el control"
    assert r.json()["resultadosActualizadosEn"]
    detalle = cliente.get("/api/analisis", headers=cab["ana"]).json()["elementos"][0]
    assert detalle["resultados"] == "Menos manchas que el control"
    vacio = cliente.patch(ruta, json={"resultados": ""}, headers=cab["ana"]).json()
    assert vacio == {"resultados": None, "resultadosActualizadosEn": None}


def test_resultados_de_otro_usuario_no_se_pueden_editar(api):
    cliente, _, cab = api
    creado = _guardar(cliente, cab["ana"]).json()
    r = cliente.patch(f"/api/analisis/{creado['serverId']}/resultados", json={"resultados": "x"}, headers=cab["beto"])
    assert r.status_code == 404


def test_resultados_demasiado_largos(api):
    cliente, _, cab = api
    creado = _guardar(cliente, cab["ana"]).json()
    r = cliente.patch(f"/api/analisis/{creado['serverId']}/resultados", json={"resultados": "x" * 5001},
                      headers=cab["ana"])
    assert r.status_code == 422


# --- Tratamientos: usos, editar y eliminar --------------------------------------------

def test_lista_de_tratamientos_cuenta_los_usos_de_todos(api):
    cliente, _, cab = api
    _guardar(cliente, cab["ana"])
    _guardar(cliente, cab["beto"])
    usos = {t["nombre"]: t["usos"] for t in cliente.get("/api/tratamientos", headers=cab["ana"]).json()}
    assert usos == {"Cera": 0, "Refrigeración": 2}


def test_editar_nombre_de_tratamiento(api):
    cliente, motor, cab = api
    _guardar(cliente, cab["ana"])
    r = cliente.patch("/api/tratamientos/1", json={"nombre": " Refrigeración 4 °C "}, headers=cab["ana"])
    assert r.status_code == 200
    assert r.json() == {"id": 1, "nombre": "Refrigeración 4 °C", "usos": 1}
    # El análisis que lo usaba muestra el nombre nuevo
    assert cliente.get("/api/analisis", headers=cab["ana"]).json()["elementos"][0]["tratamientoNombre"] == "Refrigeración 4 °C"


def test_editar_a_un_nombre_que_ya_existe(api):
    cliente, _, cab = api
    assert cliente.patch("/api/tratamientos/1", json={"nombre": "cera"}, headers=cab["ana"]).status_code == 409
    assert cliente.patch("/api/tratamientos/99", json={"nombre": "Otro"}, headers=cab["ana"]).status_code == 404
    # Cambiar solo mayúsculas del mismo tratamiento sí se permite
    assert cliente.patch("/api/tratamientos/2", json={"nombre": "CERA"}, headers=cab["ana"]).status_code == 200


def test_eliminar_tratamiento_sin_usar(api):
    cliente, motor, cab = api
    assert cliente.delete("/api/tratamientos/2", headers=cab["ana"]).status_code == 204
    with Session(motor) as s:
        assert s.get(Tratamiento, 2) is None
    assert cliente.delete("/api/tratamientos/2", headers=cab["ana"]).status_code == 404


def test_no_elimina_un_tratamiento_en_uso(api):
    cliente, motor, cab = api
    _guardar(cliente, cab["beto"])
    r = cliente.delete("/api/tratamientos/1", headers=cab["ana"])
    assert r.status_code == 409
    assert "se usa en 1 análisis" in r.json()["detail"]
    with Session(motor) as s:
        assert s.get(Tratamiento, 1) is not None
        assert s.query(Analisis).count() == 1
