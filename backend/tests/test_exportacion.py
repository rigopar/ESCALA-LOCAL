"""Exportación a Excel: tabla de datos, resumen con desviación estándar y gráficas."""
import io
import re
import statistics
import zipfile

import pytest
from fastapi.testclient import TestClient

import main
from database import get_db
from exportacion import FilaExportacion, generar_libro, resumen_por_grado, resumen_por_tratamiento
from models import Usuario
from seguridad import get_usuario_actual

FILAS = [
    {"id": "DB-1", "fruto": "jitomate", "tratamiento": "Frío", "temperatura_c": 4, "dias_almacenamiento": 7,
     "porcentaje": 10.0, "grado": 1, "fecha_ms": 1_762_000_000_000},
    {"id": "DB-2", "fruto": "jitomate", "tratamiento": "Frío", "temperatura_c": 4, "dias_almacenamiento": 14,
     "porcentaje": 20.0, "grado": 2, "fecha_ms": 1_762_100_000_000},
    {"id": "DB-3", "fruto": "jitomate", "tratamiento": "Cera", "temperatura_c": 22.5, "dias_almacenamiento": 3,
     "porcentaje": 40.0, "grado": 3, "fecha_ms": 1_762_200_000_000},
    {"id": "DB-4", "fruto": "aguacate", "tratamiento": None, "porcentaje": 30.0, "fecha": "10 nov 2026"},
]


def _filas():
    return [FilaExportacion(**fila) for fila in FILAS]


@pytest.fixture()
def cliente():
    main.app.dependency_overrides[get_usuario_actual] = lambda: Usuario(id=1, nombre="Ana", correo="a@b.c")
    yield TestClient(main.app)
    main.app.dependency_overrides.pop(get_usuario_actual, None)


def test_resumen_por_tratamiento_promedio_y_desviacion_muestral():
    resumen = dict(resumen_por_tratamiento(_filas()))
    assert list(resumen) == ["Cera", "Frío", "Sin tratamiento"]
    frio = resumen["Frío"]
    assert frio["n"] == 2
    assert frio["promedio"] == 15.0
    assert frio["desviacion"] == pytest.approx(statistics.stdev([10.0, 20.0]))
    # Con un solo análisis no hay desviación estándar
    assert resumen["Cera"]["desviacion"] is None


def test_resumen_por_grado_separa_frutos_y_calcula_grado_faltante():
    grupos = [nombre for nombre, _ in resumen_por_grado(_filas())]
    # El aguacate sin grado se clasifica con su propia escala: 30 % = grado 2
    assert grupos == ["Aguacate · grado 2", "Jitomate · grado 1", "Jitomate · grado 2", "Jitomate · grado 3"]


def test_libro_tiene_dos_hojas_y_dos_graficas_con_barras_de_error():
    contenido = generar_libro(_filas())
    with zipfile.ZipFile(io.BytesIO(contenido)) as xlsx:
        nombres = xlsx.namelist()
        libro = xlsx.read("xl/workbook.xml").decode()
        graficas = sorted(n for n in nombres if re.fullmatch(r"xl/charts/chart\d+\.xml", n))
        assert 'name="Análisis"' in libro and 'name="Resumen"' in libro
        assert len(graficas) == 2
        for nombre in graficas:
            xml = xlsx.read(nombre).decode()
            barras = xml[xml.index("<c:errBars>"):xml.index("</c:errBars>")]
            assert "<c:errValType val=\"cust\"/>" in barras
            # Apuntan a la columna D (desviación estándar) de la hoja Resumen, no a valores literales
            assert re.search(r"<c:f>Resumen!\$D\$\d+:\$D\$\d+</c:f>", barras)
            assert "<c:numLit>" not in barras
        barras_tratamiento = xlsx.read(graficas[0]).decode()
        # Orden: Cera (sin desviación, 0), Frío (7.07), Sin tratamiento (sin desviación, 0)
        assert re.findall(r"<c:v>([\d.]+)</c:v>", barras_tratamiento[barras_tratamiento.index("<c:plus>"):
                                                                     barras_tratamiento.index("</c:plus>")]) == ["0", "7.07", "0"]
        textos = xlsx.read("xl/sharedStrings.xml").decode()
        assert "Daño promedio por tratamiento (± desviación estándar)" in "".join(
            xlsx.read(n).decode() for n in graficas)
        assert "Sin tratamiento" in textos and "Jitomate · grado 3" in textos
        # El id interno no se muestra: en su lugar va la etiqueta del fruto
        assert "Etiqueta del fruto" in textos and "Sin etiqueta" in textos
        assert "<t>ID</t>" not in textos and "DB-1" not in textos
        # Los números se guardan como números (no como texto): 22.5 °C y 7.07 de desviación
        hoja_datos = xlsx.read("xl/worksheets/sheet1.xml").decode()
        assert "<v>22.5</v>" in hoja_datos
        hoja_resumen = xlsx.read("xl/worksheets/sheet2.xml").decode()
        assert "<v>7.07</v>" in hoja_resumen


def test_libro_vacio_no_falla():
    contenido = generar_libro([])
    assert contenido[:2] == b"PK"


def test_endpoint_devuelve_xlsx(cliente):
    r = cliente.post("/api/analisis/exportar", json={"filas": FILAS})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml")
    assert 'filename="escala_' in r.headers["content-disposition"]
    assert r.content[:2] == b"PK"


def test_endpoint_rechaza_datos_invalidos(cliente):
    r = cliente.post("/api/analisis/exportar", json={"filas": [{**FILAS[0], "porcentaje": 150}]})
    assert r.status_code == 422


def test_endpoint_pide_sesion(monkeypatch):
    monkeypatch.setenv("JWT_SECRETO", "x" * 40)
    main.app.dependency_overrides[get_db] = lambda: iter([None])   # sin token no se llega a usar
    try:
        r = TestClient(main.app).post("/api/analisis/exportar", json={"filas": FILAS})
    finally:
        main.app.dependency_overrides.pop(get_db, None)
    assert r.status_code == 401


def test_un_texto_que_empieza_con_igual_no_se_guarda_como_formula():
    import io
    import zipfile

    from exportacion import FilaExportacion, generar_libro

    fila = FilaExportacion(
        id="a", fruto="aguacate", tipo_tejido="pulpa", tratamiento="=1+1",
        porcentaje=5.0, fecha_ms=1762900000000,
    )
    libro = generar_libro([fila])
    datos = libro if isinstance(libro, (bytes, bytearray)) else libro.getvalue()
    hoja = zipfile.ZipFile(io.BytesIO(datos)).read("xl/worksheets/sheet1.xml").decode()
    assert "<f>" not in hoja
