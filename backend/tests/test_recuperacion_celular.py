from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import auth
import main
from database import Base, get_db
from models import Usuario, VerificacionCelular
from seguridad import cifrar_contrasena

CONTRASENA = "Jitomate2026"
CELULAR = "+523111234567"


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as sesion:
        usuario = Usuario(
            nombre="Ana",
            correo="ana@ejemplo.com",
            celular=CELULAR,
            celular_verificado_en=datetime.now(timezone.utc),
            telegram_chat_id="123456789",
            correo_verificado_en=datetime.now(timezone.utc),
            contrasena_hash=cifrar_contrasena(CONTRASENA),
        )
        sesion.add(usuario)
        sesion.commit()

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    cliente = TestClient(main.app)
    yield cliente, motor
    main.app.dependency_overrides.pop(get_db, None)


def test_recuperar_celular_es_generico_y_restablece_con_codigo(api, monkeypatch):
    cliente, motor = api
    enviados = []
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        assert usuario.celular == CELULAR and usuario.celular_verificado

    monkeypatch.setattr(auth.otp, "validar_configuracion", lambda canal: None)
    monkeypatch.setattr(auth.otp, "generar_codigo", lambda: "123456")
    monkeypatch.setattr(
        auth.telegram_bot, "enviar_codigo",
        lambda chat_id, codigo, nombre, proposito: enviados.append((chat_id, codigo, nombre, proposito)),
    )

    datos = {"celular": CELULAR, "canal": "telegram"}
    existente = cliente.post("/api/auth/recuperar-celular", json=datos)
    inexistente = cliente.post(
        "/api/auth/recuperar-celular",
        json={"celular": "+523111234568", "canal": "telegram"},
    )
    assert existente.status_code == inexistente.status_code == 202
    assert existente.json() == inexistente.json()
    assert enviados == [("123456789", "123456", "Ana", auth.otp.PROPOSITO_RECUPERACION)]

    with Session(motor) as sesion:
        reto = sesion.scalar(select(VerificacionCelular))
        assert reto is not None and reto.proposito == "recuperar_contrasena"
        assert reto.codigo_hash is not None

    url = "/api/auth/restablecer-celular"
    cuerpo = {"celular": CELULAR, "codigo": "123456", "contrasena": "Aguacate2027"}
    assert cliente.post(url, json={**cuerpo, "codigo": "000000"}).status_code == 400
    respuesta = cliente.post(url, json=cuerpo)
    assert respuesta.status_code == 200
    assert cliente.post(
        "/api/auth/login",
        json={"correo": "ana@ejemplo.com", "contrasena": "Aguacate2027"},
    ).status_code == 200
    assert cliente.post(url, json=cuerpo).status_code == 400


def test_recuperar_celular_requiere_numero_e164(api, monkeypatch):
    cliente, _ = api
    monkeypatch.setattr(auth.otp, "validar_configuracion", lambda canal: None)
    respuesta = cliente.post(
        "/api/auth/recuperar-celular",
        json={"celular": "3111234567", "canal": "telegram"},
    )
    assert respuesta.status_code == 422
