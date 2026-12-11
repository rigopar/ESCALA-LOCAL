"""Sin registro público: el administrador crea las cuentas y estas entran directo."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import main
from database import Base, get_db
from models import Usuario
from seguridad import cifrar_contrasena

CLAVE = "Contrasena-Segura-1"
NUEVA = {"nombre": "Ana López", "correo": "Ana@Ejemplo.com", "contrasena": "Jitomate2026"}


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        s.add(Usuario(nombre="Admin", correo="admin@ej.com", contrasena_hash=cifrar_contrasena(CLAVE),
                      rol="administrador", activo=True, correo_verificado_en=datetime.now()))
        s.commit()

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), motor
    main.app.dependency_overrides.pop(get_db, None)


def _entrar(c, correo, contrasena):
    return c.post("/api/auth/login", json={"correo": correo, "contrasena": contrasena})


def _h(c, correo="admin@ej.com", contrasena=CLAVE):
    r = _entrar(c, correo, contrasena)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_no_hay_registro_publico_ni_verificacion(api):
    c, _ = api
    assert c.post("/api/auth/registro", json=NUEVA).status_code in (404, 405)
    assert c.post("/api/auth/verificar", json={"token": "x" * 40}).status_code in (404, 405)
    assert c.post("/api/auth/reenviar-verificacion", json={"correo": "a@b.com"}).status_code in (404, 405)


def test_admin_crea_una_cuenta_que_entra_de_inmediato(api):
    c, motor = api
    r = c.post("/api/admin/usuarios", json=NUEVA, headers=_h(c))
    assert r.status_code == 201, r.text
    assert r.json()["correo"] == "ana@ejemplo.com" and r.json()["rol"] == "usuario"
    assert _entrar(c, "ana@ejemplo.com", NUEVA["contrasena"]).status_code == 200
    lista = c.get("/api/admin/usuarios", headers=_h(c)).json()
    assert {u["correo"] for u in lista} == {"admin@ej.com", "ana@ejemplo.com"}


def test_el_login_no_exige_correo_verificado(api):
    c, motor = api
    with Session(motor) as s:
        s.add(Usuario(nombre="Sin verificar", correo="sv@ej.com", contrasena_hash=cifrar_contrasena(CLAVE)))
        s.commit()
    assert _entrar(c, "sv@ej.com", CLAVE).status_code == 200


def test_admin_puede_crear_otro_administrador(api):
    c, _ = api
    r = c.post("/api/admin/usuarios", json={**NUEVA, "rol": "administrador"}, headers=_h(c))
    assert r.status_code == 201 and r.json()["rol"] == "administrador"


def test_correo_repetido_y_datos_invalidos(api):
    c, _ = api
    h = _h(c)
    assert c.post("/api/admin/usuarios", json=NUEVA, headers=h).status_code == 201
    assert c.post("/api/admin/usuarios", json={**NUEVA, "correo": "ANA@ejemplo.com"}, headers=h).status_code == 409
    assert c.post("/api/admin/usuarios", json={**NUEVA, "correo": "otra@ej.com", "contrasena": "debil"}, headers=h).status_code == 422
    assert c.post("/api/admin/usuarios", json={**NUEVA, "correo": "x@ej.com", "rol": "dios"}, headers=h).status_code == 422


def test_un_usuario_normal_no_puede_administrar(api):
    c, _ = api
    c.post("/api/admin/usuarios", json=NUEVA, headers=_h(c))
    h = _h(c, "ana@ejemplo.com", NUEVA["contrasena"])
    assert c.get("/api/admin/usuarios", headers=h).status_code == 403
    assert c.post("/api/admin/usuarios", json={**NUEVA, "correo": "b@ej.com"}, headers=h).status_code == 403
    assert c.get("/api/admin/usuarios").status_code == 401


def test_admin_cambia_la_contrasena_y_cierra_sesiones(api):
    c, _ = api
    h = _h(c)
    uid = c.post("/api/admin/usuarios", json=NUEVA, headers=h).json()["id"]
    sesion_ana = _h(c, "ana@ejemplo.com", NUEVA["contrasena"])
    import time; time.sleep(1.1)   # el JWT tiene resolución de segundos
    r = c.post(f"/api/admin/usuarios/{uid}/contrasena", json={"contrasena": "Aguacate2027"}, headers=h)
    assert r.status_code == 200, r.text
    assert _entrar(c, "ana@ejemplo.com", NUEVA["contrasena"]).status_code == 401
    assert _entrar(c, "ana@ejemplo.com", "Aguacate2027").status_code == 200
    assert c.get("/api/auth/yo", headers=sesion_ana).status_code == 401


def test_desactivar_y_reactivar(api):
    c, motor = api
    h = _h(c)
    uid = c.post("/api/admin/usuarios", json=NUEVA, headers=h).json()["id"]
    r = c.post(f"/api/admin/usuarios/{uid}/activo", json={"activo": False}, headers=h)
    assert r.status_code == 200 and r.json()["activo"] is False
    assert _entrar(c, "ana@ejemplo.com", NUEVA["contrasena"]).status_code == 403
    c.post(f"/api/admin/usuarios/{uid}/activo", json={"activo": True}, headers=h)
    assert _entrar(c, "ana@ejemplo.com", NUEVA["contrasena"]).status_code == 200


def test_el_admin_no_se_desactiva_a_si_mismo(api):
    c, motor = api
    with Session(motor) as s:
        admin_id = s.scalar(select(Usuario.id).where(Usuario.correo == "admin@ej.com"))
    r = c.post(f"/api/admin/usuarios/{admin_id}/activo", json={"activo": False}, headers=_h(c))
    assert r.status_code == 409


def test_cuenta_inexistente_404(api):
    c, _ = api
    h = _h(c)
    assert c.post("/api/admin/usuarios/999/activo", json={"activo": False}, headers=h).status_code == 404
    assert c.post("/api/admin/usuarios/999/contrasena", json={"contrasena": "Aguacate2027"}, headers=h).status_code == 404
