"""Errores de validación (422) en español y con `detail` como texto.

FastAPI responde por defecto con una lista de errores en inglés. El frontend
muestra `detail` tal cual, así que aquí se convierte en una frase legible, por
ejemplo: "Datos inválidos: contrasena: debe tener al menos 8 caracteres."
La lista por campo se conserva en `errores` para quien la necesite.
"""
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

MENSAJES = {
    "missing": "es obligatorio",
    "string_type": "debe ser texto",
    "string_too_short": "debe tener al menos {min_length} caracteres",
    "string_too_long": "debe tener como máximo {max_length} caracteres",
    "json_invalid": "el cuerpo no es un JSON válido",
    "model_attributes_type": "se esperaba un objeto JSON",
    "dict_type": "se esperaba un objeto JSON",
}


def _mensaje(error: dict) -> str:
    tipo = error.get("type", "")
    if tipo == "value_error":   # lo lanzan los validadores propios con su texto en español
        return str(error.get("ctx", {}).get("error", error["msg"])).rstrip(".").lower()
    plantilla = MENSAJES.get(tipo)
    if plantilla is None:
        return error["msg"]
    return plantilla.format(**error.get("ctx", {}))


def _campo(error: dict) -> str:
    if error.get("type") == "json_invalid":   # el error es del cuerpo completo, no de un campo
        return ""
    partes = [str(p) for p in error.get("loc", ()) if p not in ("body", "query", "path", "form")]
    return ".".join(partes)


async def manejar_validacion(_: Request, exc: RequestValidationError) -> JSONResponse:
    errores = [{"campo": _campo(e), "mensaje": _mensaje(e)} for e in exc.errors()]
    resumen = "; ".join(f"{e['campo']}: {e['mensaje']}" if e["campo"] else e["mensaje"]
                        for e in errores)
    return JSONResponse(
        status_code=422,
        content={"detail": f"Datos inválidos: {resumen}.", "errores": errores},
    )
