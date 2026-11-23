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


# --- Archivo del laboratorio ----------------------------------------------------

def _crear_usuario_con_analisis(motor, correo="doc@ej.com", cantidad=2):
    import datetime as dt
    from models import Analisis
    with Session(motor) as s:
        u = Usuario(nombre="Doctor", correo=correo, contrasena_hash=cifrar_contrasena(CLAVE), activo=True,
                    correo_verificado_en=dt.datetime.now())
        s.add(u)
        s.flush()
        for i in range(cantidad):
            s.add(Analisis(usuario_id=u.id, tipo_fruto="aguacate", porcentaje_danio=10 + i, nivel="leve", etiqueta=f"M{i}"))
        s.commit()
        return u.id


def _eliminar(c, correo, conservar, monkeypatch):
    import perfil
    monkeypatch.setattr(perfil, "eliminar_objetos", lambda rutas: None)
    monkeypatch.setattr(perfil, "verificar_configuracion", lambda: None)
    t = c.post("/api/auth/login", json={"correo": correo, "contrasena": CLAVE}).json()["access_token"]
    return c.post("/api/perfil/eliminar", json={"contrasena": CLAVE, "conservar_analisis": conservar},
                  headers={"Authorization": f"Bearer {t}"})


def _contar(motor, filtro=None):
    from models import Analisis
    with Session(motor) as s:
        consulta = select(Analisis.id)
        if filtro is not None:
            consulta = consulta.where(filtro)
        return len(s.scalars(consulta).all())


def test_eliminar_cuenta_conservando_analisis_los_pasa_al_archivo(api, monkeypatch):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    r = _eliminar(c, "doc@ej.com", True, monkeypatch)
    assert r.status_code == 204, r.text
    assert _estado(motor, "doc@ej.com") is None
    assert _contar(motor) == 2
    h = _login_admin(c)
    archivo = c.get("/api/admin/archivo", headers=h).json()
    assert archivo["total"] == 2
    assert "usuario" not in str(archivo).lower() and "doc@ej.com" not in str(archivo)
    # nadie puede iniciar sesión con la cuenta del archivo
    r = c.post("/api/auth/login", json={"correo": administracion.CORREO_ARCHIVO, "contrasena": CLAVE})
    assert r.status_code in (401, 403)
    # y no aparece entre las solicitudes aprobadas
    assert all(x["correo"] != administracion.CORREO_ARCHIVO for x in c.get("/api/admin/solicitudes?estado=aprobada", headers=h).json())


def test_eliminar_cuenta_sin_conservar_borra_todo(api, monkeypatch):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    assert _eliminar(c, "doc@ej.com", False, monkeypatch).status_code == 204
    assert _contar(motor) == 0
    assert c.get("/api/admin/archivo", headers=_login_admin(c)).json()["total"] == 0


def test_excel_del_archivo_y_permisos(api, monkeypatch):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    _eliminar(c, "doc@ej.com", True, monkeypatch)
    h = _login_admin(c)
    r = c.get("/api/admin/archivo/excel", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert c.get("/api/admin/archivo").status_code == 401
    _crear_usuario_con_analisis(motor, "otro@ej.com", 0)
    t = c.post("/api/auth/login", json={"correo": "otro@ej.com", "contrasena": CLAVE}).json()["access_token"]
    assert c.get("/api/admin/archivo", headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_resumen_cuenta_las_pendientes(api):
    c, motor, _ = api
    h = _login_admin(c)
    assert c.get("/api/admin/resumen", headers=h).json() == {"pendientes": 0}
    c.post("/api/auth/google", json={"credencial": _token()})
    assert c.get("/api/admin/resumen", headers=h).json() == {"pendientes": 1}
    assert c.get("/api/admin/resumen").status_code == 401
