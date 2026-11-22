"""Vinculación del bot de Telegram y protección del webhook."""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import main
import perfil
import telegram_webhook
from database import Base, get_db
from models import Usuario
from seguridad import cifrar_contrasena, crear_token


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as sesion:
        usuario = Usuario(
            nombre="Ana",
            correo="ana@ejemplo.com",
            contrasena_hash=cifrar_contrasena("Jitomate2026"),
        )
        sesion.add(usuario)
        sesion.commit()
        token = crear_token(usuario)

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), motor, {"Authorization": f"Bearer {token}"}
    main.app.dependency_overrides.pop(get_db, None)


def test_vinculo_telegram_guarda_solo_hash_y_estado(api, monkeypatch):
    cliente, motor, headers = api
    monkeypatch.setattr(perfil.telegram_bot, "obtener_nombre_bot", lambda: "escala_test_bot")

    estado = cliente.get("/api/perfil/telegram", headers=headers)
    assert estado.status_code == 200 and estado.json() == {"vinculado": False, "verificado": False}
    respuesta = cliente.post("/api/perfil/telegram/vinculo", headers=headers)
    assert respuesta.status_code == 200
    assert respuesta.json()["url"].startswith("https://t.me/escala_test_bot?start=")
    token = respuesta.json()["url"].split("start=", 1)[1]
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        assert usuario.telegram_link_hash == hashlib.sha256(token.encode("ascii")).hexdigest()
        assert usuario.telegram_link_hash != token
        assert usuario.telegram_link_expires_at is not None


def test_codigo_verifica_cuenta_y_se_puede_usar_una_vez(api, monkeypatch):
    cliente, motor, headers = api
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        usuario.telegram_chat_id = "123456789"
        sesion.commit()

    monkeypatch.setattr(perfil.otp_telegram, "validar_configuracion", lambda: None)
    monkeypatch.setattr(perfil.otp_telegram, "generar_codigo", lambda: "123456")
    enviados = []
    monkeypatch.setattr(
        perfil.telegram_bot,
        "enviar_codigo",
        lambda chat_id, codigo, nombre, proposito: enviados.append((chat_id, codigo, nombre, proposito)),
    )
    inicio = cliente.post("/api/perfil/telegram/verificaciones", headers=headers)
    assert inicio.status_code == 202
    assert enviados == [("123456789", "123456", "Ana", "verificar_telegram")]

    challenge_id = inicio.json()["challenge_id"]
    url = "/api/perfil/telegram/verificaciones/confirmar"
    assert cliente.post(
        url,
        json={"challenge_id": challenge_id, "codigo": "000000"},
        headers=headers,
    ).status_code == 400
    respuesta = cliente.post(
        url,
        json={"challenge_id": challenge_id, "codigo": "123456"},
        headers=headers,
    )
    assert respuesta.status_code == 200
    assert respuesta.json() == {"vinculado": True, "verificado": True}
    assert cliente.get("/api/perfil/telegram", headers=headers).json()["verificado"] is True
    assert cliente.post(
        url,
        json={"challenge_id": challenge_id, "codigo": "123456"},
        headers=headers,
    ).status_code == 400


def test_webhook_exige_secreto_y_vincula_token_de_un_solo_uso(api, monkeypatch):
    cliente, motor, _ = api
    token = secrets.token_urlsafe(32)
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        usuario.telegram_link_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        usuario.telegram_link_expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)
        sesion.commit()

    monkeypatch.setattr(telegram_webhook.telegram_bot, "obtener_secreto_webhook", lambda: "secreto-webhook")
    monkeypatch.setattr(telegram_webhook.telegram_bot, "validar_configuracion", lambda: None)
    mensajes = []
    monkeypatch.setattr(telegram_webhook.telegram_bot, "enviar_mensaje", lambda chat_id, texto: mensajes.append((chat_id, texto)))
    actualizacion = {
        "message": {
            "text": f"/start {token}",
            "chat": {"id": 123456789, "type": "private"},
            "from": {"id": 123456789},
        },
    }

    assert cliente.post("/api/telegram/webhook", json=actualizacion).status_code == 403
    respuesta = cliente.post(
        "/api/telegram/webhook",
        json=actualizacion,
        headers={"X-Telegram-Bot-Api-Secret-Token": "secreto-webhook"},
    )
    assert respuesta.status_code == 200
    with Session(motor) as sesion:
        usuario = sesion.scalar(select(Usuario))
        assert usuario is not None
        assert usuario.telegram_chat_id == "123456789"
        assert usuario.telegram_link_hash is None
        assert usuario.telegram_link_expires_at is None
    assert mensajes and mensajes[0][0] == "123456789"
