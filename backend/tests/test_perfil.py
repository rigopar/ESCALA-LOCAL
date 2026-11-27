"""Perfil: nombre, correo, contraseña, foto y eliminación de la cuenta."""
import time
from datetime import datetime, timezone

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import main
import perfil
from database import Base, get_db
from models import Analisis, AnalisisVista, Usuario
from seguridad import cifrar_contrasena, crear_token, verificar_contrasena

CONTRASENA = "Jitomate2026"


@pytest.fixture()
def api(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    monkeypatch.setenv("SMTP_HOST", "")
    motor = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(motor)
    with Session(motor) as s:
        ana = Usuario(nombre="Ana", correo="ana@ejemplo.com", contrasena_hash=cifrar_contrasena(CONTRASENA),
                      correo_verificado_en=datetime.now(timezone.utc))
        beto = Usuario(nombre="Beto", correo="beto@ejemplo.com", contrasena_hash=cifrar_contrasena(CONTRASENA),
                       correo_verificado_en=datetime.now(timezone.utc))
        s.add_all([ana, beto])
        s.commit()
        registro = Analisis(usuario_id=ana.id, tipo_fruto="jitomate", porcentaje_danio=10, nivel="leve")
        s.add(registro)
        s.flush()
        s.add(AnalisisVista(analisis_id=registro.id, orden=0, contada=True, original_path="1/op/vista-1/original.jpg",
                            resaltada_path="1/op/vista-1/resaltada.png", mascara_fruto_path="1/op/vista-1/fruto.png",
                            mascara_danio_path="1/op/vista-1/danio.png", area_total_px=10, area_danio_px=1,
                            ancho_px=10, alto_px=10, ancho_fruto_px=5, alto_fruto_px=5, escala_imagen=1))
        s.commit()
        tokens = {"ana": crear_token(ana), "beto": crear_token(beto)}

    almacen: dict[str, bytes] = {}
    borrados: list[str] = []

    def subir(ruta, contenido, tipo, *, reemplazar=False):
        assert reemplazar
        almacen[ruta] = contenido

    def firmar(rutas, segundos=600):
        return {r: (f"https://firmado/{r}" if r in almacen else None) for r in rutas}

    def eliminar(rutas):
        borrados.extend(rutas)
        for r in rutas:
            almacen.pop(r, None)

    monkeypatch.setattr(perfil, "subir_objeto", subir)
    monkeypatch.setattr(perfil, "crear_urls_firmadas", firmar)
    monkeypatch.setattr(perfil, "eliminar_objetos", eliminar)

    def _db():
        with Session(motor) as sesion:
            yield sesion

    main.app.dependency_overrides[get_db] = _db
    cliente = TestClient(main.app)
    yield cliente, motor, {k: {"Authorization": f"Bearer {v}"} for k, v in tokens.items()}, almacen, borrados
    main.app.dependency_overrides.pop(get_db, None)


def _imagen(ancho=400, alto=300, formato=".png"):
    img = np.zeros((alto, ancho, 3), np.uint8)
    img[:, : ancho // 2] = (0, 0, 255)
    return cv2.imencode(formato, img)[1].tobytes()


def test_cambiar_nombre(api):
    cliente, _, h, *_ = api
    r = cliente.patch("/api/perfil", json={"nombre": "  Ana López  "}, headers=h["ana"])
    assert r.status_code == 200 and r.json()["nombre"] == "Ana López"
    assert cliente.get("/api/auth/yo", headers=h["ana"]).json()["nombre"] == "Ana López"
    assert cliente.patch("/api/perfil", json={"nombre": "   "}, headers=h["ana"]).status_code == 422
    assert cliente.patch("/api/perfil", json={"nombre": "a" * 101}, headers=h["ana"]).status_code == 422
    assert cliente.patch("/api/perfil", json={"nombre": "X"}).status_code == 401


def test_cambiar_correo(api):
    cliente, motor, h, *_ = api
    r = cliente.post("/api/perfil/correo", json={"correo": "Ana.Nueva@Ejemplo.com", "contrasena": CONTRASENA}, headers=h["ana"])
    assert r.status_code == 200, r.text
    assert r.json()["usuario"]["correo"] == "ana.nueva@ejemplo.com"
    assert r.json()["requiere_verificacion"] is False   # sin SMTP queda verificado
    login = cliente.post("/api/auth/login", json={"correo": "ana.nueva@ejemplo.com", "contrasena": CONTRASENA})
    assert login.status_code == 200
    assert cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": CONTRASENA}).status_code == 401


def test_cambiar_correo_validaciones(api):
    cliente, _, h, *_ = api
    url = "/api/perfil/correo"
    assert cliente.post(url, json={"correo": "beto@ejemplo.com", "contrasena": CONTRASENA}, headers=h["ana"]).status_code == 409
    assert cliente.post(url, json={"correo": "ANA@ejemplo.com", "contrasena": CONTRASENA}, headers=h["ana"]).status_code == 400
    assert cliente.post(url, json={"correo": "no-es-correo", "contrasena": CONTRASENA}, headers=h["ana"]).status_code == 422
    r = cliente.post(url, json={"correo": "otra@ejemplo.com", "contrasena": "Mala1234"}, headers=h["ana"])
    assert r.status_code == 400 and r.json()["detail"] == perfil.CONTRASENA_INCORRECTA


def test_cambiar_celular_requiere_codigo_otp(api, monkeypatch):
    cliente, motor, h, *_ = api
    with Session(motor) as s:
        s.get(Usuario, 1).telegram_chat_id = "123456789"
        s.commit()
    monkeypatch.setattr(perfil.otp, "validar_configuracion", lambda canal: None)
    monkeypatch.setattr(perfil.otp, "generar_codigo", lambda: "123456")
    monkeypatch.setattr(perfil.telegram_bot, "enviar_codigo", lambda *_: None)
    inicio = cliente.post(
        "/api/perfil/celular/verificaciones",
        json={
            "celular": " +52 (311) 123-4567 ",
            "canal": "telegram",
        },
        headers=h["ana"],
    )
    assert inicio.status_code == 202
    reto = inicio.json()["challenge_id"]
    assert "Telegram vinculado" in inicio.json()["detail"]
    with Session(motor) as s:
        assert s.get(Usuario, 1).celular is None

    url = "/api/perfil/celular/verificaciones/confirmar"
    assert cliente.post(url, json={"challenge_id": reto, "codigo": "000000"}, headers=h["ana"]).status_code == 400
    r = cliente.post(url, json={"challenge_id": reto, "codigo": "123456"}, headers=h["ana"])
    assert r.status_code == 200
    assert r.json()["celular"] == "+523111234567"
    assert r.json()["celular_verificado"] is False
    assert cliente.get("/api/auth/yo", headers=h["ana"]).json()["celular_verificado"] is False
    with Session(motor) as s:
        assert s.get(Usuario, 1).celular == "+523111234567"
        assert not s.get(Usuario, 1).celular_verificado
    assert cliente.post(url, json={"challenge_id": reto, "codigo": "123456"}, headers=h["ana"]).status_code == 400


def test_codigo_celular_se_bloquea_despues_de_cinco_intentos(api, monkeypatch):
    cliente, motor, h, *_ = api
    with Session(motor) as s:
        s.get(Usuario, 1).telegram_chat_id = "123456789"
        s.commit()
    monkeypatch.setattr(perfil.otp, "validar_configuracion", lambda canal: None)
    monkeypatch.setattr(perfil.otp, "generar_codigo", lambda: "123456")
    monkeypatch.setattr(perfil.telegram_bot, "enviar_codigo", lambda *_: None)
    inicio = cliente.post(
        "/api/perfil/celular/verificaciones",
        json={
            "celular": "+523111234567",
            "canal": "telegram",
        },
        headers=h["ana"],
    )
    challenge_id = inicio.json()["challenge_id"]
    url = "/api/perfil/celular/verificaciones/confirmar"

    for _ in range(5):
        assert cliente.post(
            url,
            json={"challenge_id": challenge_id, "codigo": "000000"},
            headers=h["ana"],
        ).status_code == 400
    assert cliente.post(
        url,
        json={"challenge_id": challenge_id, "codigo": "123456"},
        headers=h["ana"],
    ).status_code == 400
    with Session(motor) as s:
        verificacion = s.get(perfil.VerificacionCelular, challenge_id)
        assert verificacion is not None
        assert verificacion.intentos == 5
        assert verificacion.usado_en is not None


def test_verificacion_celular_requiere_autenticacion(api):
    cliente, *_ = api
    assert cliente.post(
        "/api/perfil/celular/verificaciones",
        json={"celular": "+523111234567", "canal": "sms"},
    ).status_code == 401


def test_codigo_al_celular_de_la_cuenta_usa_el_destino_del_servidor(api, monkeypatch):
    cliente, motor, h, *_ = api
    with Session(motor) as s:
        s.get(Usuario, 1).celular = "+52 311 123 4567"
        s.get(Usuario, 1).telegram_chat_id = "123456789"
        s.commit()
    enviados = []
    monkeypatch.setattr(perfil.otp, "validar_configuracion", lambda canal: None)
    monkeypatch.setattr(perfil.otp, "generar_codigo", lambda: "654321")
    monkeypatch.setattr(
        perfil.telegram_bot, "enviar_codigo",
        lambda chat_id, codigo, nombre, proposito: enviados.append((chat_id, codigo, nombre, proposito)),
    )

    r = cliente.post(
        "/api/perfil/celular/verificaciones/actual",
        json={"canal": "telegram"},
        headers=h["ana"],
    )
    assert r.status_code == 202
    assert enviados == [("123456789", "654321", "Ana", perfil.otp.PROPOSITO_PERFIL)]
    with Session(motor) as s:
        assert s.get(Usuario, 1).celular == "+52 311 123 4567"
        assert s.get(Usuario, 1).celular_verificado is False


def test_cambiar_correo_con_smtp_pide_verificar(api, monkeypatch):
    cliente, motor, h, *_ = api
    monkeypatch.setenv("SMTP_HOST", "smtp.ejemplo.com")
    enviados = []
    monkeypatch.setattr(perfil, "enviar_correo", lambda destino, *a: enviados.append(destino))
    import auth
    monkeypatch.setattr(auth, "enviar_correo", lambda destino, *a: enviados.append(destino))
    r = cliente.post("/api/perfil/correo", json={"correo": "nueva@ejemplo.com", "contrasena": CONTRASENA}, headers=h["ana"])
    assert r.status_code == 200 and r.json()["requiere_verificacion"] is True
    assert set(enviados) == {"ana@ejemplo.com", "nueva@ejemplo.com"}   # aviso al anterior y enlace al nuevo
    assert cliente.get("/api/auth/yo", headers=h["ana"]).status_code == 200   # la sesión sigue abierta
    assert cliente.post("/api/auth/login", json={"correo": "nueva@ejemplo.com", "contrasena": CONTRASENA}).status_code == 403


def test_cambiar_contrasena(api):
    cliente, motor, h, *_ = api
    time.sleep(1.1)   # el token viejo debe ser de un segundo anterior al cambio
    r = cliente.post("/api/perfil/contrasena", json={"actual": CONTRASENA, "nueva": "Aguacate2027"}, headers=h["ana"])
    assert r.status_code == 200, r.text
    nuevo = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert cliente.get("/api/auth/yo", headers=nuevo).status_code == 200
    assert cliente.get("/api/auth/yo", headers=h["ana"]).status_code == 401   # otras sesiones cerradas
    with Session(motor) as s:
        assert verificar_contrasena("Aguacate2027", s.get(Usuario, 1).contrasena_hash)


def test_cambiar_contrasena_validaciones(api):
    cliente, _, h, *_ = api
    url = "/api/perfil/contrasena"
    assert cliente.post(url, json={"actual": CONTRASENA, "nueva": "corta"}, headers=h["ana"]).status_code == 422
    assert cliente.post(url, json={"actual": CONTRASENA, "nueva": "sinnumeros"}, headers=h["ana"]).status_code == 422
    assert cliente.post(url, json={"actual": CONTRASENA, "nueva": CONTRASENA}, headers=h["ana"]).status_code == 400
    assert cliente.post(url, json={"actual": "Mala1234", "nueva": "Aguacate2027"}, headers=h["ana"]).status_code == 400


def test_contrasena_incorrecta_bloquea_tras_cinco_intentos(api):
    cliente, _, h, *_ = api
    url = "/api/perfil/contrasena"
    codigos = [cliente.post(url, json={"actual": "Mala1234", "nueva": "Aguacate2027"}, headers=h["ana"]).status_code
               for _ in range(5)]
    assert codigos == [400, 400, 400, 400, 429]
    # Bloqueada también para la contraseña correcta y para el login
    assert cliente.post(url, json={"actual": CONTRASENA, "nueva": "Aguacate2027"}, headers=h["ana"]).status_code == 429
    with Session(api[1]) as s:   # el mismo bloqueo aplica al inicio de sesión
        assert s.get(Usuario, 1).bloqueado_hasta is not None


def test_foto_subir_obtener_quitar(api):
    cliente, _, h, almacen, _ = api
    assert cliente.get("/api/perfil/foto", headers=h["ana"]).json() == {"url": None}
    r = cliente.post("/api/perfil/foto", files={"foto": ("yo.png", _imagen(), "image/png")}, headers=h["ana"])
    assert r.status_code == 200 and r.json()["url"] == "https://firmado/perfiles/1/foto.jpg"
    guardada = cv2.imdecode(np.frombuffer(almacen["perfiles/1/foto.jpg"], np.uint8), cv2.IMREAD_COLOR)
    assert guardada.shape[:2] == (320, 320)   # recortada en cuadrado
    assert cliente.get("/api/perfil/foto", headers=h["beto"]).json() == {"url": None}   # cada quien la suya
    assert cliente.delete("/api/perfil/foto", headers=h["ana"]).status_code == 204
    assert cliente.get("/api/perfil/foto", headers=h["ana"]).json() == {"url": None}


def test_foto_validaciones(api):
    cliente, _, h, *_ = api
    url = "/api/perfil/foto"
    assert cliente.post(url, files={"foto": ("yo.gif", _imagen(), "image/gif")}, headers=h["ana"]).status_code == 400
    assert cliente.post(url, files={"foto": ("yo.jpg", b"no es imagen", "image/jpeg")}, headers=h["ana"]).status_code == 400
    assert cliente.post(url, files={"foto": ("yo.png", _imagen(40, 40), "image/png")}, headers=h["ana"]).status_code == 400
    grande = b"\xff" * (perfil.MAX_BYTES_FOTO + 1)
    assert cliente.post(url, files={"foto": ("yo.jpg", grande, "image/jpeg")}, headers=h["ana"]).status_code == 413
    assert cliente.post(url, files={"foto": ("yo.png", _imagen(), "image/png")}).status_code == 401


def test_eliminar_cuenta_es_baja_logica(api):
    cliente, motor, h, _, borrados = api
    assert cliente.post("/api/perfil/eliminar", json={"contrasena": "Mala1234"}, headers=h["ana"]).status_code == 400
    r = cliente.post("/api/perfil/eliminar", json={"contrasena": CONTRASENA}, headers=h["ana"])
    assert r.status_code == 204
    with Session(motor) as s:
        ana = s.get(Usuario, 1)
        assert ana is not None and ana.activo is False and ana.eliminado_en is not None   # el registro se conserva
        assert s.scalar(select(func.count()).select_from(Analisis)) == 1                  # y sus análisis
        assert s.scalar(select(func.count()).select_from(AnalisisVista)) == 1
        assert s.get(Usuario, 2).activo is True   # las demás cuentas no se tocan
    assert borrados == []   # no se borra ninguna foto
    # El token que ya tenía deja de valer y el login se rechaza con un mensaje claro
    yo = cliente.get("/api/auth/yo", headers=h["ana"])
    assert yo.status_code == 401 and "eliminada" in yo.json()["detail"]
    login = cliente.post("/api/auth/login", json={"correo": "ana@ejemplo.com", "contrasena": CONTRASENA})
    assert login.status_code == 403 and "eliminada" in login.json()["detail"]
    # El correo no se puede volver a registrar y se explica por qué
    registro = cliente.post("/api/auth/registro", json={"nombre": "Ana", "correo": "ana@ejemplo.com", "contrasena": "Aguacate2027"})
    assert registro.status_code == 409 and "eliminada" in registro.json()["detail"]

