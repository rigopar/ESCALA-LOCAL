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


def _eliminar(c, correo):
    t = c.post("/api/auth/login", json={"correo": correo, "contrasena": CLAVE}).json()["access_token"]
    return c.post("/api/perfil/eliminar", json={"contrasena": CLAVE}, headers={"Authorization": f"Bearer {t}"})


def _contar(motor, filtro=None):
    from models import Analisis
    with Session(motor) as s:
        consulta = select(Analisis.id)
        if filtro is not None:
            consulta = consulta.where(filtro)
        return len(s.scalars(consulta).all())


def test_eliminar_cuenta_es_baja_logica_y_sus_analisis_llegan_al_archivo(api):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    r = _eliminar(c, "doc@ej.com")
    assert r.status_code == 204, r.text
    assert _estado(motor, "doc@ej.com") == "aprobada"   # el registro sigue en la base
    assert _contar(motor) == 2                          # y sus análisis también
    h = _login_admin(c)
    archivo = c.get("/api/admin/archivo", headers=h).json()
    assert archivo["total"] == 2
    assert all(e["cuenta_eliminada"] for e in archivo["elementos"])
    assert "doc@ej.com" not in str(archivo)   # el archivo no muestra el correo
    # la cuenta dada de baja no aparece entre las solicitudes
    assert all(x["correo"] != "doc@ej.com" for x in c.get("/api/admin/solicitudes?estado=aprobada", headers=h).json())
    # nadie puede iniciar sesión con la cuenta del archivo
    r = c.post("/api/auth/login", json={"correo": administracion.CORREO_ARCHIVO, "contrasena": CLAVE})
    assert r.status_code in (401, 403)


def test_un_campo_conservar_analisis_antiguo_se_ignora(api):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    t = c.post("/api/auth/login", json={"correo": "doc@ej.com", "contrasena": CLAVE}).json()["access_token"]
    r = c.post("/api/perfil/eliminar", json={"contrasena": CLAVE, "conservar_analisis": False},
               headers={"Authorization": f"Bearer {t}"})
    assert r.status_code == 204 and _contar(motor) == 2


def test_excel_del_archivo_y_permisos(api):
    c, motor, _ = api
    _crear_usuario_con_analisis(motor)
    _eliminar(c, "doc@ej.com")
    h = _login_admin(c)
    r = c.get("/api/admin/archivo/excel", headers=h)
    assert r.status_code == 200 and r.content[:2] == b"PK"
    assert c.get("/api/admin/archivo").status_code == 401
    _crear_usuario_con_analisis(motor, "otro@ej.com", 0)
    t = c.post("/api/auth/login", json={"correo": "otro@ej.com", "contrasena": CLAVE}).json()["access_token"]
    assert c.get("/api/admin/archivo", headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_fecha_de_decision_de_la_solicitud(api, monkeypatch):
    c, motor, _ = api
    monkeypatch.setenv("ESCALA_REQUIERE_APROBACION", "true")
    c.post("/api/auth/google", json={"credencial": _token()})
    h = _login_admin(c)
    pendiente = c.get("/api/admin/solicitudes?estado=pendiente", headers=h).json()[0]
    assert pendiente["estado_actualizado_en"] is None
    aprobada = c.post(f"/api/admin/usuarios/{pendiente['id']}/aprobar", headers=h).json()
    assert aprobada["estado_actualizado_en"] is not None
    # aprobar otra vez no cambia la fecha
    otra_vez = c.post(f"/api/admin/usuarios/{pendiente['id']}/aprobar", headers=h).json()
    assert otra_vez["estado_actualizado_en"] == aprobada["estado_actualizado_en"]
    rechazada = c.post(f"/api/admin/usuarios/{pendiente['id']}/rechazar", headers=h).json()
    assert rechazada["estado_actualizado_en"] != aprobada["estado_actualizado_en"] or rechazada["estado"] == "rechazada"


def test_resumen_cuenta_las_pendientes(api):
    c, motor, _ = api
    h = _login_admin(c)
    assert c.get("/api/admin/resumen", headers=h).json() == {"pendientes": 0}
    c.post("/api/auth/google", json={"credencial": _token()})
    assert c.get("/api/admin/resumen", headers=h).json() == {"pendientes": 1}
    assert c.get("/api/admin/resumen").status_code == 401
