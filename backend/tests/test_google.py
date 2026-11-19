"""Inicio de sesión con Google: se firman tokens reales (RS256) con una llave de prueba."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import google_login
import main
from database import Base, get_db
from models import Usuario

CLIENT_ID = "123-abc.apps.googleusercontent.com"
LLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTRA_LLAVE = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class _LlavesFalsas:
    def get_signing_key_from_jwt(self, token):
        class Llave:
            key = LLAVE.public_key()
        return Llave()


def _token(llave=LLAVE, **cambios):
    datos = {
        "iss": "https://accounts.google.com", "aud": CLIENT_ID, "exp": int(time.time()) + 600,
        "email": "Ana@Ejemplo.com", "email_verified": True, "name": "Ana Pérez",
    }
    datos.update(cambios)
    return jwt.encode({k: v for k, v in datos.items() if v is not None}, llave, algorithm="RS256")


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(google_login, "_llaves", lambda: _LlavesFalsas())
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    yield TestClient(main.app), motor
    main.app.dependency_overrides.pop(get_db, None)


def _entrar(cliente, token):
    return cliente.post("/api/auth/google", json={"credencial": token})


def test_config_devuelve_el_client_id_o_null(api, monkeypatch):
    cliente, _ = api
    assert cliente.get("/api/auth/google/config").json() == {"client_id": CLIENT_ID}
    monkeypatch.delenv("GOOGLE_CLIENT_ID")
    assert cliente.get("/api/auth/google/config").json() == {"client_id": None}


def test_cuenta_nueva_se_crea_verificada_y_entrega_sesion(api):
    cliente, motor = api
    r = _entrar(cliente, _token())
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["usuario"]["correo"] == "ana@ejemplo.com" and cuerpo["usuario"]["verificado"] is True
    assert cuerpo["usuario"]["nombre"] == "Ana Pérez"
    sesion = cliente.get("/api/auth/yo", headers={"Authorization": f"Bearer {cuerpo['access_token']}"})
    assert sesion.status_code == 200


def test_cuenta_existente_se_une_y_se_marca_verificada(api):
    cliente, motor = api
    with Session(motor) as s:
        s.add(Usuario(nombre="Ana", correo="ana@ejemplo.com", contrasena_hash="x"))
        s.commit()
    assert _entrar(cliente, _token()).status_code == 200
    with Session(motor) as s:
        usuarios = s.scalars(select(Usuario)).all()
        assert len(usuarios) == 1 and usuarios[0].verificado


def test_cuenta_desactivada_no_entra(api):
    cliente, motor = api
    with Session(motor) as s:
        s.add(Usuario(nombre="Ana", correo="ana@ejemplo.com", contrasena_hash="x", activo=False))
        s.commit()
    assert _entrar(cliente, _token()).status_code == 403


@pytest.mark.parametrize("cambios,llave", [
    ({"aud": "otra-app.apps.googleusercontent.com"}, LLAVE),   # emitido para otra aplicación
    ({"exp": int(time.time()) - 3600}, LLAVE),                   # vencido
    ({"iss": "https://falso.example.com"}, LLAVE),               # no lo emitió Google
    ({}, OTRA_LLAVE),                                            # firma que no es de Google
    ({"email": None}, LLAVE),                                    # sin correo
])
def test_tokens_invalidos_se_rechazan(api, cambios, llave):
    cliente, motor = api
    assert _entrar(cliente, _token(llave, **cambios)).status_code == 401
    with Session(motor) as s:
        assert s.scalars(select(Usuario)).all() == []


def test_correo_sin_verificar_en_google_no_entra(api):
    cliente, _ = api
    assert _entrar(cliente, _token(email_verified=False)).status_code == 403


def test_sin_client_id_responde_503(api, monkeypatch):
    cliente, _ = api
    monkeypatch.delenv("GOOGLE_CLIENT_ID")
    assert _entrar(cliente, _token()).status_code == 503


def test_credencial_muy_corta_es_422(api):
    cliente, _ = api
    assert _entrar(cliente, "abc").status_code == 422


def test_cuenta_de_google_no_puede_cambiar_nada_sensible_sin_contrasena(api):
    cliente, _ = api
    token = _entrar(cliente, _token()).json()["access_token"]
    cabecera = {"Authorization": f"Bearer {token}"}
    # nadie conoce la contraseña aleatoria: adivinar o enviar vacío no sirve
    r = cliente.post("/api/perfil/contrasena", headers=cabecera,
                     json={"actual": "Jitomate2026", "nueva": "Aguacate2027"})
    assert r.status_code == 400
    r = cliente.post("/api/perfil/eliminar", headers=cabecera, json={"contrasena": "Jitomate2026", "confirmacion": "ELIMINAR"})
    assert r.status_code in (400, 422)
    assert cliente.get("/api/auth/yo", headers=cabecera).status_code == 200   # la cuenta sigue ahí
