import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app
from models import Usuario
from seguridad import get_usuario_actual


@pytest.fixture
def catalogo_client(client: TestClient):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        usuario = Usuario(
            nombre="Prueba",
            correo="tratamientos@ejemplo.com",
            contrasena_hash="hash-de-prueba",
        )
        db.add(usuario)
        db.commit()
        db.refresh(usuario)
        app.dependency_overrides[get_usuario_actual] = lambda: usuario

    def sesion_prueba():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = sesion_prueba
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_usuario_actual, None)
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_agregar_y_listar_tratamientos(catalogo_client):
    respuesta = catalogo_client.post("/api/tratamientos", json={"nombre": "  Refrigeración  "})

    assert respuesta.status_code == 201
    tratamiento = respuesta.json()
    assert tratamiento["id"] > 0
    assert tratamiento["nombre"] == "Refrigeración"
    assert catalogo_client.get("/api/tratamientos").json() == [tratamiento]


def test_no_permite_tratamientos_duplicados_sin_distinguir_mayusculas(catalogo_client):
    assert catalogo_client.post("/api/tratamientos", json={"nombre": "Control"}).status_code == 201

    respuesta = catalogo_client.post("/api/tratamientos", json={"nombre": " control "})

    assert respuesta.status_code == 409


@pytest.mark.parametrize("nombre", ["", "   ", "x" * 101])
def test_nombre_de_tratamiento_invalido(catalogo_client, nombre):
    assert catalogo_client.post("/api/tratamientos", json={"nombre": nombre}).status_code == 422
