"""Inicio de sesión y recuperación de contraseña mediante códigos Telegram."""
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import auth
import main
from database import Base, get_db
from models import Usuario
from seguridad import cifrar_contrasena

CORREO = "ana@ejemplo.com"
CONTRASENA = "Jitomate2026"


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as sesion:
        usuario = Usuario(
            nombre="Ana",
            correo=CORREO,
            contrasena_hash=cifrar_contrasena(CONTRASENA),
            correo_verificado_en=datetime.now(timezone.utc),
            telegram_chat_id="123456789",
            telegram_verificado_en=datetime.now(timezone.utc),
        )
        sesion.add(usuario)
        sesion.commit()

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), motor
    main.app.dependency_overrides.pop(get_db, None)


def _preparar_telegram(monkeypatch, modulo=auth):
    enviados = []
    monkeypatch.setattr(modulo.otp_telegram, "validar_configuracion", lambda: None)
    monkeypatch.setattr(modulo.otp_telegram, "generar_codigo", lambda: "123456")
    monkeypatch.setattr(
        modulo.telegram_bot,
        "enviar_codigo",
        lambda chat_id, codigo, nombre, proposito: enviados.append((chat_id, codigo, nombre, proposito)),
    )
    return enviados


def test_login_telegram_entrega_sesion_y_consume_codigo(api, monkeypatch):
    cliente, _ = api
    enviados = _preparar_telegram(monkeypatch)
    solicitado = cliente.post("/api/auth/login-telegram/codigo", json={"correo": CORREO})
    assert solicitado.status_code == 202
    assert enviados == [("123456789", "123456", "Ana", "login_telegram")]

    respuesta = cliente.post("/api/auth/login-telegram", json={"correo": CORREO, "codigo": "123456"})
    assert respuesta.status_code == 200
    assert respuesta.json()["usuario"]["correo"] == CORREO
    headers = {"Authorization": f"Bearer {respuesta.json()['access_token']}"}
    assert cliente.get("/api/auth/yo", headers=headers).status_code == 200
    assert cliente.post(
        "/api/auth/login-telegram",
        json={"correo": CORREO, "codigo": "123456"},
    ).status_code == 401


def test_recuperar_contrasena_telegram_no_depende_de_celular(api, monkeypatch):
    cliente, motor = api
    enviados = _preparar_telegram(monkeypatch)
    solicitado = cliente.post("/api/auth/recuperar-telegram/codigo", json={"correo": CORREO})
    assert solicitado.status_code == 202
    assert enviados == [("123456789", "123456", "Ana", "recuperar_contrasena_telegram")]

    cuerpo = {
        "correo": CORREO,
        "codigo": "123456",
        "contrasena": "Aguacate2027",
    }
    assert cliente.post("/api/auth/restablecer-telegram", json={**cuerpo, "codigo": "000000"}).status_code == 400
    respuesta = cliente.post("/api/auth/restablecer-telegram", json=cuerpo)
    assert respuesta.status_code == 200
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        assert usuario.telegram_verificado_en is not None
        assert usuario.contrasena_actualizada is not None
    assert cliente.post(
        "/api/auth/login",
        json={"correo": CORREO, "contrasena": "Aguacate2027"},
    ).status_code == 200
    assert cliente.post(
        "/api/auth/restablecer-telegram",
        json=cuerpo,
    ).status_code == 400


def test_solicitud_telegram_no_revela_si_existe_cuenta(api, monkeypatch):
    cliente, _ = api
    enviados = _preparar_telegram(monkeypatch)
    existente = cliente.post("/api/auth/login-telegram/codigo", json={"correo": CORREO})
    inexistente = cliente.post(
        "/api/auth/login-telegram/codigo",
        json={"correo": "nadie@ejemplo.com"},
    )
    assert existente.status_code == inexistente.status_code == 202
    assert existente.json() == inexistente.json()
    assert len(enviados) == 1


def test_login_telegram_bloqueado_si_la_cuenta_fue_rechazada(api, monkeypatch):
    cliente, motor = api
    _preparar_telegram(monkeypatch)
    cliente.post("/api/auth/login-telegram/codigo", json={"correo": CORREO})
    with Session(motor) as sesion:
        sesion.execute(__import__("sqlalchemy").update(Usuario).values(estado="rechazada"))
        sesion.commit()
    r = cliente.post("/api/auth/login-telegram", json={"correo": CORREO, "codigo": "123456"})
    assert r.status_code == 403 and "no fue aprobada" in r.json()["detail"]


def test_config_de_telegram_refleja_si_esta_configurado(api, monkeypatch):
    cliente, _ = api
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    assert cliente.get("/api/auth/telegram/config").json() == {"habilitado": False}
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s" * 40)
    assert cliente.get("/api/auth/telegram/config").json() == {"habilitado": True}
