"""Verificación de correo al registrarse: la cuenta no entra hasta abrir el enlace."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import auth
import main
from database import Base, get_db
from models import Usuario
from seguridad import crear_token, crear_token_verificacion

CLAVE = "Jitomate2026"


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    enviados = []
    monkeypatch.setattr(auth, "enviar_correo", lambda destino, asunto, *_: enviados.append((destino, asunto)))
    monkeypatch.setattr(auth, "smtp_configurado", lambda: True)
    yield TestClient(main.app), motor, enviados
    main.app.dependency_overrides.pop(get_db, None)


def _registrar(cliente, correo="ana@ejemplo.com"):
    return cliente.post("/api/auth/registro", json={"nombre": "Ana", "correo": correo, "contrasena": CLAVE})


def _usuario(motor, correo="ana@ejemplo.com"):
    with Session(motor) as s:
        return s.query(Usuario).filter_by(correo=correo).one()


def test_registro_deja_la_cuenta_pendiente_y_envia_el_enlace(api):
    cliente, _, enviados = api
    r = _registrar(cliente)
    assert r.status_code == 201
    assert r.json()["verificado"] is False
    assert enviados == [("ana@ejemplo.com", "Confirma tu correo en Escala")]


def test_sin_verificar_no_se_puede_entrar(api):
    cliente, *_ = api
    _registrar(cliente)
    r = cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": CLAVE})
    assert r.status_code == 403
    assert r.json()["detail"] == auth.CORREO_SIN_VERIFICAR


def test_contrasena_incorrecta_no_revela_si_esta_pendiente(api):
    cliente, *_ = api
    _registrar(cliente)
    r = cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": "OtraClave123"})
    assert r.status_code == 401


def test_el_enlace_verifica_y_permite_entrar(api):
    cliente, motor, enviados = api
    _registrar(cliente)
    token = crear_token_verificacion(_usuario(motor))
    r = cliente.post("/api/auth/verificar", json={"token": token})
    assert r.status_code == 200
    assert _usuario(motor).verificado
    assert ("ana@ejemplo.com", "Bienvenido a Escala") in enviados
    login = cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": CLAVE})
    assert login.status_code == 200
    assert login.json()["usuario"]["verificado"] is True


def test_repetir_el_enlace_no_falla_ni_reenvia_bienvenida(api):
    cliente, motor, enviados = api
    _registrar(cliente)
    token = crear_token_verificacion(_usuario(motor))
    cliente.post("/api/auth/verificar", json={"token": token})
    antes = len(enviados)
    assert cliente.post("/api/auth/verificar", json={"token": token}).status_code == 200
    assert len(enviados) == antes


def test_token_invalido_o_de_sesion_se_rechaza(api):
    cliente, motor, _ = api
    _registrar(cliente)
    assert cliente.post("/api/auth/verificar", json={"token": "x" * 40}).status_code == 400
    sesion = crear_token(_usuario(motor))   # un token de sesión no sirve como enlace de verificación
    assert cliente.post("/api/auth/verificar", json={"token": sesion}).status_code == 400


def test_el_token_de_verificacion_no_sirve_como_sesion(api):
    cliente, motor, _ = api
    _registrar(cliente)
    token = crear_token_verificacion(_usuario(motor))
    r = cliente.get("/api/auth/yo", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401


def test_reenviar_responde_igual_exista_o_no(api):
    cliente, motor, enviados = api
    _registrar(cliente)
    enviados.clear()
    a = cliente.post("/api/auth/reenviar-verificacion", json={"correo": "ana@ejemplo.com"})
    b = cliente.post("/api/auth/reenviar-verificacion", json={"correo": "nadie@ejemplo.com"})
    assert a.status_code == b.status_code == 202
    assert a.json() == b.json()
    assert enviados == [("ana@ejemplo.com", "Confirma tu correo en Escala")]


def test_sin_servidor_de_correo_la_cuenta_queda_verificada(api, monkeypatch):
    cliente, *_ = api
    monkeypatch.setattr(auth, "smtp_configurado", lambda: False)
    assert _registrar(cliente).json()["verificado"] is True
    login = cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": CLAVE})
    assert login.status_code == 200
