"""Aprobación de cuentas por un administrador (ESCALA_REQUIERE_APROBACION)."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import administracion
import google_login
import main
from database import Base, get_db
from models import Usuario
from seguridad import cifrar_contrasena

from tests.test_google import CLIENT_ID, _LlavesFalsas, _token

CLAVE = "Contrasena-Segura-1"


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("ESCALA_REQUIERE_APROBACION", "true")
    monkeypatch.setattr(google_login, "_llaves", lambda: _LlavesFalsas())
    enviados = []
    monkeypatch.setattr(administracion, "enviar_correo", lambda *a, **k: enviados.append(a))
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        s.add(Usuario(nombre="Admin", correo="admin@ej.com", contrasena_hash=cifrar_contrasena(CLAVE),
                      rol="administrador", activo=True, correo_verificado_en=__import__("datetime").datetime.now()))
        s.commit()

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), motor, enviados
    main.app.dependency_overrides.pop(get_db, None)


def _login_admin(c):
    r = c.post("/api/auth/login", json={"correo": "admin@ej.com", "contrasena": CLAVE})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _estado(motor, correo):
    with Session(motor) as s:
        return s.scalar(select(Usuario.estado).where(Usuario.correo == correo))


def test_google_nuevo_queda_pendiente_y_avisa_al_admin(api):
    c, motor, enviados = api
    r = c.post("/api/auth/google", json={"credencial": _token()})
    assert r.status_code == 403
    assert "solicitud" in r.json()["detail"].lower()
    assert _estado(motor, "ana@ejemplo.com") == "pendiente"
    assert any(a[0] == "admin@ej.com" for a in enviados)
    # un segundo intento sigue bloqueado, sin duplicar la cuenta
    r2 = c.post("/api/auth/google", json={"credencial": _token()})
    assert r2.status_code == 403 and "pendiente" in r2.json()["detail"].lower()


def test_admin_aprueba_y_la_persona_entra(api):
    c, motor, enviados = api
    c.post("/api/auth/google", json={"credencial": _token()})
    h = _login_admin(c)
    lista = c.get("/api/admin/solicitudes", headers=h).json()
    assert [x["correo"] for x in lista] == ["ana@ejemplo.com"]
    r = c.post(f"/api/admin/usuarios/{lista[0]['id']}/aprobar", headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "aprobada"
    assert any(a[0] == "ana@ejemplo.com" for a in enviados)
    assert c.post("/api/auth/google", json={"credencial": _token()}).status_code == 200


def test_rechazada_no_entra(api):
    c, motor, _ = api
    c.post("/api/auth/google", json={"credencial": _token()})
    h = _login_admin(c)
    uid = c.get("/api/admin/solicitudes", headers=h).json()[0]["id"]
    assert c.post(f"/api/admin/usuarios/{uid}/rechazar", headers=h).status_code == 200
    r = c.post("/api/auth/google", json={"credencial": _token()})
    assert r.status_code == 403 and "no fue aprobada" in r.json()["detail"]


def test_registro_con_correo_queda_pendiente(api):
    c, motor, enviados = api
    r = c.post("/api/auth/registro", json={"nombre": "Luis Gómez", "correo": "luis@ej.com", "contrasena": CLAVE})
    assert r.status_code in (200, 201), r.text
    assert _estado(motor, "luis@ej.com") == "pendiente"
    assert any(a[0] == "admin@ej.com" for a in enviados)


def test_solo_administradores_ven_solicitudes(api):
    c, motor, _ = api
    assert c.get("/api/admin/solicitudes").status_code == 401
    with Session(motor) as s:
        s.add(Usuario(nombre="Normal", correo="n@ej.com", contrasena_hash=cifrar_contrasena(CLAVE),
                      correo_verificado_en=__import__("datetime").datetime.now()))
        s.commit()
    t = c.post("/api/auth/login", json={"correo": "n@ej.com", "contrasena": CLAVE}).json()["access_token"]
    assert c.get("/api/admin/solicitudes", headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_sin_la_bandera_todo_sigue_igual(api, monkeypatch):
    c, motor, _ = api
    monkeypatch.delenv("ESCALA_REQUIERE_APROBACION")
    assert c.post("/api/auth/google", json={"credencial": _token()}).status_code == 200
    assert _estado(motor, "ana@ejemplo.com") == "aprobada"
