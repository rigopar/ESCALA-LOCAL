"""Exportación del historial a Excel (.xlsx) con tabla con formato y gráficas.

El frontend envía las filas que el usuario tiene filtradas en pantalla y recibe el
archivo. El libro tiene dos hojas:

- "Análisis": la tabla de datos con formato de tabla de Excel, números como números
  (se pueden promediar y filtrar) y una barra de datos en el porcentaje de daño.
- "Resumen": daño promedio por tratamiento y por grado, con n, desviación estándar,
  mínimo y máximo, y una gráfica de columnas para cada uno con barras de error de
  ± una desviación estándar.

La desviación estándar es la muestral (n − 1); con un solo análisis queda vacía.
"""
import io
import statistics
from datetime import datetime, timedelta, timezone
from typing import Literal

import xlsxwriter
from xlsxwriter.utility import xl_range_abs
from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field

from clasificacion import clasificar_grado
from models import Usuario
from seguridad import get_usuario_actual

router = APIRouter(prefix="/api/analisis", tags=["Análisis"])

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Hora del centro de México (UTC−6 todo el año desde 2022). Se fija aquí porque en Windows
# ZoneInfo necesita el paquete tzdata.
ZONA = timezone(timedelta(hours=-6), "CST")
SIN_TRATAMIENTO = "Sin tratamiento"
TEJIDOS = {"pulpa": "Pulpa", "cascara": "Cáscara", "exterior": "Exterior"}

VERDE = "#2E7D32"
VERDE_OSCURO = "#1B5E20"
VERDE_CLARO = "#E8F5E9"


class FilaExportacion(BaseModel):
    id: str = Field(max_length=60, description="Identificador interno; no se muestra en el Excel")
    etiqueta: str | None = Field(default=None, max_length=60)
    fruto: Literal["jitomate", "aguacate"]
    tipo_tejido: str | None = Field(default=None, max_length=20)
    tratamiento: str | None = Field(default=None, max_length=200)
    comentario_tratamiento: str | None = Field(default=None, max_length=1000)
    resultados: str | None = Field(default=None, max_length=5000)
    temperatura_c: float | None = Field(default=None, ge=-273.15, le=9999.99)
    dias_almacenamiento: int | None = Field(default=None, ge=0)
    porcentaje: float = Field(ge=0, le=100)
    grado: int | None = Field(default=None, ge=0, le=5)
    fecha_ms: int | None = Field(default=None, ge=0, description="Fecha del análisis en milisegundos (UTC)")
    fecha: str | None = Field(default=None, max_length=60, description="Fecha en texto si no hay fecha_ms")


class ExportacionEntrada(BaseModel):
    filas: list[FilaExportacion] = Field(max_length=10_000)


def _estadisticas(valores: list[float]) -> dict:
    return {
        "n": len(valores),
        "promedio": statistics.fmean(valores),
        "desviacion": statistics.stdev(valores) if len(valores) > 1 else None,
        "minimo": min(valores),
        "maximo": max(valores),
    }


def resumen_por_tratamiento(filas: list[FilaExportacion]) -> list[tuple[str, dict]]:
    grupos: dict[str, list[float]] = {}
    for fila in filas:
        nombre = (fila.tratamiento or "").strip() or SIN_TRATAMIENTO
        grupos.setdefault(nombre, []).append(fila.porcentaje)
    # Orden alfabético; "Sin tratamiento" al final
    orden = sorted(grupos, key=lambda nombre: (nombre == SIN_TRATAMIENTO, nombre.casefold()))
    return [(nombre, _estadisticas(grupos[nombre])) for nombre in orden]


def resumen_por_grado(filas: list[FilaExportacion]) -> list[tuple[str, dict]]:
    # Cada fruto tiene su propia escala de grados, así que se agrupa por fruto y grado
    grupos: dict[tuple[str, int], list[float]] = {}
    for fila in filas:
        grupos.setdefault((fila.fruto, _grado(fila)), []).append(fila.porcentaje)
    return [
        (f"{fruto.capitalize()} · grado {grado}", _estadisticas(grupos[(fruto, grado)]))
        for fruto, grado in sorted(grupos)
    ]


def _grado(fila: FilaExportacion) -> int:
    # Siempre desde el porcentaje (fuente de verdad): ignora un grado guardado con una escala anterior
    return clasificar_grado(fila.porcentaje, fila.fruto)


def _fecha(fila: FilaExportacion) -> datetime | str | None:
    if fila.fecha_ms is not None:
        return datetime.fromtimestamp(fila.fecha_ms / 1000, timezone.utc).astimezone(ZONA).replace(tzinfo=None)
    return fila.fecha


def generar_libro(filas: list[FilaExportacion], generado: datetime | None = None) -> bytes:
    generado = generado or datetime.now(ZONA)
    salida = io.BytesIO()
    libro = xlsxwriter.Workbook(salida, {"in_memory": True, "strings_to_formulas": False, "strings_to_urls": False})
    libro.set_properties({"title": "Escala · Historial de análisis", "author": "Escala"})

    titulo = libro.add_format({"bold": True, "font_size": 16, "font_color": VERDE_OSCURO})
    subtitulo = libro.add_format({"italic": True, "font_color": "#5F6B66"})
    seccion = libro.add_format({"bold": True, "font_size": 12, "font_color": VERDE_OSCURO})
    texto = libro.add_format({"valign": "vcenter"})
    texto_largo = libro.add_format({"valign": "top", "text_wrap": True})
    entero = libro.add_format({"num_format": "0", "align": "center"})
    decimal1 = libro.add_format({"num_format": "0.0", "align": "center"})
    decimal2 = libro.add_format({"num_format": "0.00", "align": "center"})
    fecha_fmt = libro.add_format({"num_format": "dd/mm/yyyy hh:mm", "align": "center"})
    # Encabezado verde fijo: los estilos de tabla de Excel cambian de color según el tema de Office
    encabezado = libro.add_format({"bold": True, "font_color": "#FFFFFF", "bg_color": VERDE, "align": "center",
                                   "valign": "vcenter", "text_wrap": True, "border": 1, "border_color": VERDE_OSCURO})

    def contorno(hoja_x, fila1: int, col1: int, fila2: int, col2: int) -> None:
        """Contorno negro alrededor de una tabla. Va como formato condicional para no
        reemplazar el formato de número de cada celda."""
        negro = "#000000"
        lados = [
            (fila1, col1, fila1, col2, {"top": 2, "top_color": negro}),
            (fila2, col1, fila2, col2, {"bottom": 2, "bottom_color": negro}),
            (fila1, col1, fila2, col1, {"left": 2, "left_color": negro}),
            (fila1, col2, fila2, col2, {"right": 2, "right_color": negro}),
        ]
        for f1, c1, f2, c2, borde in lados:
            hoja_x.conditional_format(f1, c1, f2, c2, {"type": "no_errors", "format": libro.add_format(borde)})

    # --- Hoja 1: datos ---------------------------------------------------------
    hoja = libro.add_worksheet("Análisis")
    hoja.write(0, 0, "Escala · Historial de análisis", titulo)
    hoja.write(1, 0, f"Generado el {generado:%d/%m/%Y %H:%M} · {len(filas)} análisis", subtitulo)

    columnas = [
        ("Etiqueta del fruto", 20, texto), ("Fruto", 11, texto), ("Tipo de tejido", 17, texto),
        ("Tratamiento", 24, texto), ("Comentarios del tratamiento", 34, texto_largo),
        ("Temperatura del fruto (°C)", 25, decimal1), ("Días de almacenamiento", 26, entero),
        ("Daño (%)", 13, decimal2), ("Grado", 10, entero), ("Fecha", 18, fecha_fmt),
        ("Resultados obtenidos", 44, texto_largo),
    ]
    col_danio = 7   # columna "Daño (%)", lleva la barra de color
    fila0 = 3
    datos = []
    for fila in filas:
        datos.append([
            (fila.etiqueta or "").strip() or "Sin etiqueta",
            fila.fruto.capitalize(),
            TEJIDOS.get(fila.tipo_tejido or "", "Exterior"),
            (fila.tratamiento or "").strip() or SIN_TRATAMIENTO,
            (fila.comentario_tratamiento or "").strip() or None,
            fila.temperatura_c,
            fila.dias_almacenamiento,
            round(fila.porcentaje, 2),
            _grado(fila),
            _fecha(fila),
            (fila.resultados or "").strip() or None,
        ])
    ultima = fila0 + max(len(datos), 1)
    hoja.add_table(fila0, 0, ultima, len(columnas) - 1, {
        "name": "Analisis",
        "style": "Table Style Light 1",
        "data": datos or [[None] * len(columnas)],
        "columns": [{"header": nombre, "format": formato, "header_format": encabezado}
                    for nombre, _, formato in columnas],
    })
    for indice, (_, ancho, _) in enumerate(columnas):
        hoja.set_column(indice, indice, ancho)
    hoja.freeze_panes(fila0 + 1, 0)
    contorno(hoja, fila0, 0, ultima, len(columnas) - 1)
    if datos:
        hoja.conditional_format(fila0 + 1, col_danio, ultima, col_danio, {
            "type": "data_bar", "bar_color": "#F4A8A8", "bar_solid": True,
            "min_type": "num", "min_value": 0, "max_type": "num", "max_value": 100,
        })

    # --- Hoja 2: resumen y gráficas -------------------------------------------
    resumen = libro.add_worksheet("Resumen")
    resumen.write(0, 0, "Resumen del daño", titulo)
    resumen.write(1, 0, f"{len(filas)} análisis · mismos filtros que la hoja Análisis", subtitulo)
    resumen.set_column(0, 0, 26)
    resumen.set_column(1, 1, 8)
    resumen.set_column(2, 5, 21)

    encabezados = ["n", "Promedio (%)", "Desv. estándar (%)", "Mínimo (%)", "Máximo (%)"]

    def tabla_resumen(inicio: int, titulo_tabla: str, nombre: str, primera: str, grupos: list) -> tuple[int, int]:
        resumen.write(inicio, 0, titulo_tabla, seccion)
        cabecera = inicio + 1
        filas_tabla = [
            [grupo, e["n"], round(e["promedio"], 2),
             round(e["desviacion"], 2) if e["desviacion"] is not None else None,
             round(e["minimo"], 2), round(e["maximo"], 2)]
            for grupo, e in grupos
        ]
        fin = cabecera + max(len(filas_tabla), 1)
        resumen.add_table(cabecera, 0, fin, 5, {
            "name": nombre,
            "style": "Table Style Light 1",
            "data": filas_tabla or [[None] * 6],
            "columns": [{"header": primera, "format": texto, "header_format": encabezado},
                        {"header": encabezados[0], "format": entero, "header_format": encabezado}]
            + [{"header": e, "format": decimal2, "header_format": encabezado} for e in encabezados[1:]],
        })
        contorno(resumen, cabecera, 0, fin, 5)
        return cabecera, fin

    def grafica(cabecera: int, fin: int, grupos: list, titulo_grafica: str, eje_x: str, celda: str) -> None:
        if fin <= cabecera:
            return
        primera_fila, ultima_fila = cabecera + 1, fin
        rango = lambda col: ["Resumen", primera_fila, col, ultima_fila, col]  # noqa: E731
        # Las barras de error necesitan la referencia como fórmula de Excel: la notación de lista
        # [hoja, fila, col, ...] que aceptan "values" y "categories" aquí se toma como valores literales.
        # Los valores se pasan también para la copia que guarda la gráfica (0 donde no hay desviación).
        columna_de = "=Resumen!" + xl_range_abs(primera_fila, 3, ultima_fila, 3)
        desviaciones = [round(e["desviacion"], 2) if e["desviacion"] is not None else 0 for _, e in grupos]
        chart = libro.add_chart({"type": "column"})
        chart.add_series({
            "name": "Daño promedio (%)",
            "categories": rango(0),
            "values": rango(2),
            "fill": {"color": VERDE},
            "border": {"none": True},
            "gap": 80,
            "y_error_bars": {
                "type": "custom",
                "plus_values": columna_de,
                "minus_values": columna_de,
                "plus_data": desviaciones,
                "minus_data": desviaciones,
                "end_style": 1,
                "line": {"color": "#37474F", "width": 1.25},
            },
        })
        chart.set_title({"name": titulo_grafica, "name_font": {"size": 12, "bold": True, "color": VERDE_OSCURO}})
        chart.set_x_axis({"name": eje_x, "num_font": {"rotation": -30 if fin - cabecera > 4 else 0}})
        chart.set_y_axis({"name": "Daño (%)", "min": 0, "max": 100, "major_unit": 20, "num_format": "0",
                          "major_gridlines": {"visible": True, "line": {"color": "#E0E0E0"}}})
        chart.set_legend({"none": True})
        chart.set_chartarea({"border": {"color": "#C8D3CC"}})
        chart.set_size({"width": 620, "height": 340})
        resumen.insert_chart(celda, chart)

    por_tratamiento = resumen_por_tratamiento(filas)
    por_grado = resumen_por_grado(filas)
    cab_t, fin_t = tabla_resumen(3, "Daño por tratamiento", "PorTratamiento", "Tratamiento", por_tratamiento)
    inicio_g = max(fin_t + 3, 22)
    cab_g, fin_g = tabla_resumen(inicio_g, "Daño por grado", "PorGrado", "Fruto y grado", por_grado)
    grafica(cab_t, fin_t, por_tratamiento, "Daño promedio por tratamiento (± desviación estándar)",
            "Tratamiento", "H4")
    grafica(cab_g, fin_g, por_grado, "Daño promedio por grado (± desviación estándar)", "Fruto y grado",
            f"H{inicio_g + 1}")
    libro.close()
    return salida.getvalue()


@router.post(
    "/exportar",
    summary="Exportar análisis a Excel con resumen y gráficas",
    response_class=Response,
    responses={200: {"content": {MIME_XLSX: {}}, "description": "Archivo .xlsx"}},
)
def exportar(datos: ExportacionEntrada, _: Usuario = Depends(get_usuario_actual)):
    """Recibe las filas filtradas del historial y devuelve un .xlsx con la tabla de datos,
    el daño promedio por tratamiento y por grado, y sus gráficas con desviación estándar."""
    contenido = generar_libro(datos.filas)
    nombre = f"escala_{datetime.now(ZONA):%Y-%m-%d}.xlsx"
    return Response(
        content=contenido,
        media_type=MIME_XLSX,
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )
